# -*- coding: utf-8 -*-
"""타임라인에 붙인 이미지를 한 장으로 이어 붙인다.

목적은 같은 이미지를 두 번 붙이지 않는 것이다. Director 에 레퍼런스를 넣고, 로컬 LLM
노드에 또 넣는 대신, Director 가 이미 로드해 둔 것을 그대로 내보낸다.

`build_guide` 가 반환하는 guide 안에 로드된 텐서가 들어 있으므로 파일을 다시 읽지
않는다. 파일명을 다시 해석하면 원본의 슬롯 순서·트림·모드별 규칙을 전부 베껴야 하고,
그러면 업스트림이 바뀔 때 조용히 어긋난다.

이미지가 없을 때도 IMAGE 출력은 무언가를 내보내야 한다(ComfyUI 는 출력을 비울 수
없다). 그래서 작은 검은 이미지를 돌려주고 이유를 로그에 남긴다.
"""
import math
import os

import torch

LOG = "[H3 stitch]"
EMPTY_SIZE = 64

# 장과 장 사이에 넣는 구분선.
#
# 값 0.5 는 정확한 중간회색이다. 이 설치본의 캐릭터 시트가 ImagePadForOutpaint 로
# 같은 값을 쓰고 있어서 눈에 익고, 밝은 배경과 어두운 옷 양쪽에서 다 보인다.
# ImageStitch 의 spacing_color 에는 회색이 없어서 그 노드로는 못 내는 색이다.
#
# 두께는 높이에 비례시킨다. 고정 px 로 두면 큰 이미지에서는 안 보이고 작은
# 이미지에서는 화면을 잡아먹는다. 비전 모델이 이미지를 축소해서 보기 때문에
# 축소 후에도 몇 픽셀은 남아야 한다.
GAP_COLOR = 0.5
GAP_RATIO = 0.008          # 1024px 기준 약 8px
GAP_MIN, GAP_MAX = 4, 16


def gap_size(extent):
    """구분선 두께. extent 는 가로 결합이면 높이, 세로 결합이면 너비."""
    return int(min(GAP_MAX, max(GAP_MIN, round(extent * GAP_RATIO))))


def _say(message):
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("ascii", "backslashreplace").decode("ascii"))


def collect(guide):
    """guide 에서 이미지를 화면에 놓인 순서대로 모은다.

    base 모드는 first/last 프레임, REF2VA 는 ref_image_1..N. 두 경우가 동시에 차는
    일은 없지만, 있으면 있는 대로 모두 내보낸다.
    """
    if not isinstance(guide, dict):
        return []
    images = []
    for key in ("first_frame", "last_frame"):
        value = guide.get(key)
        if isinstance(value, torch.Tensor):
            images.append(value)

    refs = guide.get("ref_images")
    if isinstance(refs, dict):
        def order(item):
            name = item[0]
            tail = name.rsplit("_", 1)[-1]
            return (0, int(tail)) if tail.isdigit() else (1, 0)

        for _, value in sorted(refs.items(), key=order):
            if isinstance(value, torch.Tensor):
                images.append(value)
    return images


def _as_batch(image):
    """[H,W,C] 도 [1,H,W,C] 로 맞춘다."""
    return image.unsqueeze(0) if image.dim() == 3 else image


def _resize_to_height(image, height):
    batch = _as_batch(image)
    current = batch.shape[1]
    if current == height:
        return batch
    width = max(1, int(round(batch.shape[2] * height / current)))
    moved = batch.permute(0, 3, 1, 2)                       # [B,H,W,C] -> [B,C,H,W]
    resized = torch.nn.functional.interpolate(
        moved, size=(height, width), mode="bilinear", align_corners=False)
    return resized.permute(0, 2, 3, 1).clamp(0.0, 1.0)


def choose_columns(count, layout="auto", columns=0):
    """한 줄에 몇 장을 놓을지.

    가로 한 줄은 장수가 늘수록 각 장이 납작해진다. 비전 모델은 이미지를 정사각형에
    가깝게 축소해서 보므로, 9장을 가로로 늘어놓으면 한 장당 세로 해상도가 1/9 로
    줄어든 것과 같아진다. 그래서 4장부터는 정사각형에 가까운 격자로 접는다.
    """
    if count <= 1:
        return 1
    if columns and columns > 0:
        return min(int(columns), count)
    if layout == "row":
        return count
    if layout == "grid":
        return max(1, math.ceil(math.sqrt(count)))
    return count if count <= 3 else max(1, math.ceil(math.sqrt(count)))


def _pad_right(image, width, value):
    """행 너비를 맞춘다. 늘이지 않고 오른쪽을 채운다 — 비율이 틀어지면 안 되므로."""
    missing = width - image.shape[2]
    if missing <= 0:
        return image
    filler = torch.full((1, image.shape[1], missing, 3), value, dtype=image.dtype)
    return torch.cat([image, filler], dim=2)


def _interleave(pieces, band):
    """장 사이에만 구분선을 넣는다. 바깥 테두리에는 넣지 않는다."""
    out = []
    for index, piece in enumerate(pieces):
        if index:
            out.append(band)
        out.append(piece)
    return out


def stitch(images, direction="right", layout="auto", columns=0):
    """가로로 이어 붙인다. 높이는 가장 큰 것에 맞춘다(축소로 잃지 않도록)."""
    if not images:
        return torch.zeros((1, EMPTY_SIZE, EMPTY_SIZE, 3), dtype=torch.float32)

    frames = []
    for image in images:
        batch = _as_batch(image)
        # 배치로 들어온 것은 장마다 따로 세운다.
        for index in range(batch.shape[0]):
            frames.append(batch[index:index + 1])
    if len(frames) == 1:
        return frames[0].clamp(0.0, 1.0)

    if direction in ("down", "up"):
        width = max(f.shape[2] for f in frames)
        pieces = []
        for frame in frames:
            height = max(1, int(round(frame.shape[1] * width / frame.shape[2])))
            moved = frame.permute(0, 3, 1, 2)
            resized = torch.nn.functional.interpolate(
                moved, size=(height, width), mode="bilinear", align_corners=False)
            pieces.append(resized.permute(0, 2, 3, 1).clamp(0.0, 1.0))
        if direction == "up":
            pieces.reverse()
        band = torch.full((1, gap_size(width), width, 3), GAP_COLOR, dtype=pieces[0].dtype)
        return torch.cat(_interleave(pieces, band), dim=1)

    height = max(f.shape[1] for f in frames)
    pieces = [_resize_to_height(f, height) for f in frames]
    if direction == "left":
        pieces.reverse()

    per_row = choose_columns(len(pieces), layout, columns)
    gap = gap_size(height)
    band = torch.full((1, height, gap, 3), GAP_COLOR, dtype=pieces[0].dtype)
    rows = [torch.cat(_interleave(pieces[i:i + per_row], band), dim=2)
            for i in range(0, len(pieces), per_row)]
    if len(rows) == 1:
        return rows[0]

    # 마지막 줄이 짧으면 오른쪽을 같은 회색으로 채워 폭을 맞춘다.
    width = max(row.shape[2] for row in rows)
    rows = [_pad_right(row, width, GAP_COLOR) for row in rows]
    row_band = torch.full((1, gap, width, 3), GAP_COLOR, dtype=rows[0].dtype)
    return torch.cat(_interleave(rows, row_band), dim=1)


def layout_from_config():
    """config.json 과 환경변수에서 배치 설정을 읽는다. 위젯을 늘리지 않는 이유는
    이 노드의 widgets_values 에 이미 여분 항목이 하나 있어서, 위젯을 추가하면
    위치 기반 복원이 어긋날 수 있기 때문이다."""
    layout, columns = "auto", 0
    try:
        from . import ko2en
        config = ko2en.config()
        layout = str(config.get("stitch_layout", "auto")).strip().lower() or "auto"
        columns = int(config.get("stitch_columns", 0) or 0)
    except Exception:
        pass
    env_layout = os.environ.get("H3_STITCH_LAYOUT", "").strip().lower()
    if env_layout:
        layout = env_layout
    env_columns = os.environ.get("H3_STITCH_COLUMNS", "").strip()
    if env_columns.isdigit():
        columns = int(env_columns)
    if layout not in ("auto", "row", "grid"):
        layout = "auto"
    return layout, max(0, columns)


def from_guide(guide, direction="right"):
    """guide -> 한 장으로 이어 붙인 IMAGE. 실패해도 예외를 내지 않는다."""
    try:
        images = collect(guide)
    except Exception as exc:
        _say(f"{LOG} 이미지 수집 실패 ({type(exc).__name__}: {exc}).")
        images = []
    if not images:
        _say(f"{LOG} 타임라인에 이미지가 없어 {EMPTY_SIZE}x{EMPTY_SIZE} 빈 이미지를 내보냅니다.")
        return torch.zeros((1, EMPTY_SIZE, EMPTY_SIZE, 3), dtype=torch.float32)
    try:
        layout, columns = layout_from_config()
        result = stitch(images, direction, layout, columns)
    except Exception as exc:
        _say(f"{LOG} 이어 붙이기 실패, 첫 장만 내보냅니다 ({type(exc).__name__}: {exc}).")
        return _as_batch(images[0]).clamp(0.0, 1.0)
    per_row = choose_columns(len(images), *layout_from_config())
    shape = f"{result.shape[2]}x{result.shape[1]}"
    _say(f"{LOG} 이미지 {len(images)}장 -> {shape} (한 줄 {per_row}장)")
    return result
