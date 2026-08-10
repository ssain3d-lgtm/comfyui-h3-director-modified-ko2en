"""Builds a modified MiniMaxH3Director subclass. Touches no DaSiWa file.

Binding is done through `inspect.signature`, not a copied parameter list, so an upstream
change that adds or reorders arguments does not break the wrapper. The four names we
actually read are checked at install time; if any of them is gone the patch declines to
install, says so loudly, and the original node keeps working exactly as shipped.
"""
import functools
import inspect
import json

from . import fields, h3_json, ko2en

ORIGINAL_TARGET = "MiniMaxH3Director"
MODIFIED_TARGET = "MiniMaxH3DirectorModified"
STITCHED_OUTPUT = "stitched_images"
REQUIRED_ARGS = ("mode", "prompt", "timeline_data", "builder_state")
BASE_MODES = {"T2VA", "I2VA", "FL2VA", "L2VA"}

LOG = "[H3 ko2en]"
_modified_node_class = None


def _say(message):
    """The ComfyUI console is cp949 here; box drawing and dashes raise UnicodeEncodeError."""
    try:
        print(message)
    except UnicodeEncodeError:
        print(message.encode("ascii", "backslashreplace").decode("ascii"))


def _clip(text, limit=48):
    flat = " ".join(str(text).split())
    return flat if len(flat) <= limit else flat[:limit] + "..."


def _loads(raw):
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _inject_json(arguments, builder, cfg):
    """Fill imd / soundscape / music from a JSON blob in `prompt` or in `imd` itself."""
    del cfg
    candidates = (("prompt", arguments.get("prompt")), ("imd", builder.get("imd")))
    for origin, raw in candidates:
        if not isinstance(raw, str) or "{" not in raw:
            continue
        parsed = h3_json.parse(raw)
        for warning in parsed["warnings"]:
            _say(f"{LOG} {warning}")
        if not parsed["ok"]:
            continue
        for field, value in parsed["fields"].items():
            builder[field] = value
        if origin == "prompt":
            arguments["prompt"] = ""
        summary = ", ".join(
            f"{field}<-{len(parsed['fields'][field])}자" for field in parsed["found"]
        )
        defaulted = f" (기본값: {', '.join(parsed['defaulted'])})" if parsed["defaulted"] else ""
        _say(f"[H3 json] {origin} 에서 JSON 인식 - {summary}{defaulted}")
        return True
    return False


def _inject_ref_json(arguments, builder):
    """Ref2VA 여섯 섹션을 builder_state.ref 에 넣는다.

    base 모드의 세 칸과 자리가 다르다. LLM 이 ref-en.txt 를 따라 쓰면 이 형태로
    나오므로, 그대로 붙여넣어도 손으로 여섯 칸에 나눠 넣지 않아도 되게 한다.
    """
    for origin, raw in (("prompt", arguments.get("prompt")),
                        ("detailed_description", (builder.get("ref") or {}).get("detailed_description")),
                        ("imd", builder.get("imd"))):
        if not isinstance(raw, str) or not raw.strip():
            continue
        parsed = h3_json.parse_ref(raw)
        if not parsed["ok"]:
            continue
        for warning in parsed["warnings"]:
            _say(f"[H3 json] {warning}")
        ref = builder.setdefault("ref", {})
        if not isinstance(ref, dict):
            ref = builder["ref"] = {}
        for field, value in parsed["fields"].items():
            ref[field] = value
        if origin == "prompt":
            arguments["prompt"] = ""
        elif origin == "imd":
            builder["imd"] = ""
        summary = ", ".join(f"{f}<-{len(parsed['fields'][f])}자" for f in parsed["found"])
        _say(f"[H3 json] {origin} 에서 Ref2VA 6섹션 인식 - {summary}")
        return True
    return False


def _transform(arguments):
    cfg = ko2en.config()
    if not cfg.get("enabled", True):
        return

    mode = arguments.get("mode")
    raw_builder = arguments.get("builder_state")
    state = _loads(arguments.get("timeline_data")) or {}

    # Mirror the node's own precedence: an explicit builder_state wins over the copy
    # carried inside timeline_data.
    builder = _loads(raw_builder) if isinstance(raw_builder, str) else None
    if builder is None:
        nested = state.get("builder_state")
        builder = dict(nested) if isinstance(nested, dict) else {}
    else:
        builder = dict(builder)
    if isinstance(builder.get("ref"), dict):
        builder["ref"] = dict(builder["ref"])

    changed = False
    if mode in BASE_MODES:
        changed = _inject_json(arguments, builder, cfg)
    elif mode == "REF2VA":
        changed = _inject_ref_json(arguments, builder)

    if cfg.get("auto_translate_on_run", True):
        translate = ko2en.translate_text
        entries = fields.translate_builder(builder, mode, translate)

        prompt = arguments.get("prompt")
        if isinstance(prompt, str) and prompt.strip():
            result = translate(prompt)
            if result != prompt:
                arguments["prompt"] = result
                entries.append(("prompt", prompt, result))

        blocks = state.get("prompt_blocks")
        if isinstance(blocks, list):
            block_entries = fields.translate_blocks(blocks, translate)
            if block_entries:
                entries.extend(block_entries)
                state["prompt_blocks"] = blocks

        if entries:
            changed = True
            if cfg.get("log_translations", True):
                for field, before, after in entries:
                    _say(f"{LOG} {field}: {_clip(before)} -> {_clip(after)}")
        ko2en.flush_cache()

    if not changed:
        return

    arguments["builder_state"] = json.dumps(builder, ensure_ascii=False)
    if state:
        state["builder_state"] = builder
        arguments["timeline_data"] = json.dumps(state, ensure_ascii=False)


def _append_stitched(result):
    """원본 반환값 뒤에 이어 붙인 이미지를 하나 더 붙인다.

    guide 는 원본 반환값의 첫 번째다. 거기 이미 로드된 텐서가 들어 있으므로 파일을
    다시 읽지 않는다. 실패하면 빈 이미지를 붙여서라도 튜플 길이를 맞춘다 —
    길이가 어긋나면 ComfyUI 가 출력 슬롯을 못 채워 잡 전체가 죽는다.
    """
    from . import stitch as stitch_module

    if not isinstance(result, tuple):
        result = (result,)
    guide = result[0] if result else None
    try:
        image = stitch_module.from_guide(guide)
    except Exception as exc:
        _say(f"{LOG} 이미지 출력 생성 실패, 빈 이미지를 내보냅니다 "
             f"({type(exc).__name__}: {exc}).")
        import torch
        image = torch.zeros((1, 64, 64, 3), dtype=torch.float32)
    return result + (image,)


def install():
    """Create the modified subclass while leaving the DaSiWa class untouched."""
    global _modified_node_class
    try:
        import nodes
    except ImportError:
        _say(f"{LOG} ComfyUI 'nodes' module not importable; patch skipped.")
        return False

    original_class = nodes.NODE_CLASS_MAPPINGS.get(ORIGINAL_TARGET)
    if original_class is None:
        _say(f"{LOG} '{ORIGINAL_TARGET}' 를 찾지 못했습니다. ComfyUI-DaSiWa-Nodes 가 설치/활성화되어 "
             f"있는지 확인하세요. 번역·JSON 기능은 꺼진 상태로 둡니다.")
        return False

    if (_modified_node_class is not None
            and issubclass(_modified_node_class, original_class)):
        return True

    name = getattr(original_class, "FUNCTION", "build_guide")
    original = getattr(original_class, name, None)
    if original is None or not callable(original):
        _say(f"{LOG} '{ORIGINAL_TARGET}.{name}' 이 없습니다. 수정 노드를 만들지 않습니다.")
        return False

    try:
        signature = inspect.signature(original)
    except (TypeError, ValueError) as exc:
        _say(f"{LOG} 시그니처를 읽지 못했습니다 ({exc}). 패치하지 않습니다.")
        return False

    missing = [arg for arg in REQUIRED_ARGS if arg not in signature.parameters]
    if missing:
        _say(f"{LOG} 업스트림이 바뀌었습니다 - 인자 {missing} 가 없습니다. "
             f"패치하지 않습니다. 노드는 원래대로 동작합니다.")
        return False

    @functools.wraps(original)
    def wrapped(*args, **kwargs):
        try:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            _transform(bound.arguments)
            args, kwargs = bound.args, bound.kwargs
        except Exception as exc:                                    # never break a queued job
            _say(f"{LOG} 전처리 실패, 원본 그대로 실행합니다 ({type(exc).__name__}: {exc}).")
        result = original(*args, **kwargs)
        return _append_stitched(result)

    wrapped._h3_ko2en = True
    wrapped._h3_ko2en_original = original

    # 타임라인 이미지를 한 장으로 이어 붙여 내보내는 출력을 하나 더 단다.
    # 같은 이미지를 로컬 LLM 노드에 또 붙이지 않아도 되게 하는 것이 목적이다.
    base_types = tuple(getattr(original_class, "RETURN_TYPES", ()) or ())
    base_names = tuple(getattr(original_class, "RETURN_NAMES", ()) or ())
    if len(base_names) != len(base_types):                 # 이름이 없으면 만들지 않는다
        base_names = tuple(f"out{i}" for i in range(len(base_types)))

    _modified_node_class = type(
        MODIFIED_TARGET,
        (original_class,),
        {
            "__module__": __name__,
            "__doc__": "DaSiWa MiniMax H3 Director with Korean/JSON preprocessing.",
            "RETURN_TYPES": base_types + ("IMAGE",),
            "RETURN_NAMES": base_names + (STITCHED_OUTPUT,),
        },
    )
    setattr(_modified_node_class, name, wrapped)
    _say(f"{LOG} 출력 '{STITCHED_OUTPUT}' 추가 (원본 {len(base_types)}개 뒤에).")
    return True


def get_modified_node_class():
    """Return the generated class after a successful install."""
    return _modified_node_class


def uninstall():
    """Only used by tests; the original class never needs restoring."""
    global _modified_node_class
    existed = _modified_node_class is not None
    _modified_node_class = None
    return existed
