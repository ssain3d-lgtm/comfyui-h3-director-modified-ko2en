"""One JSON parser, used by both the run-time wrapper and the browser.

An LLM told to emit JSON will, sooner or later, wrap it in a code fence, prepend
"Sure, here you go!", or shorten the keys. Each of those is cheap to absorb here and
expensive to debug in a video that took four minutes to render, so they are all absorbed.

Text that is not JSON is not an error. It is a normal prompt and passes straight through.
"""
import json
import re

LOG = "[H3 json]"

# Canonical field -> accepted key spellings. Compared after normalising to lowercase
# with non-alphanumerics collapsed to "_".
ALIASES = {
    "imd": (
        "integrated_multimodal_description", "integratedmultimodaldescription",
        "imd", "description", "visual", "visual_description", "integrated_description",
    ),
    "soundscape": (
        "overall_soundscape", "overallsoundscape", "soundscape", "sound", "audio",
        "audio_description", "ambient",
    ),
    "music": (
        "non_diegetic_music", "nondiegeticmusic", "music", "bgm", "score",
        "background_music",
    ),
}

# Ref2VA is a different shape: six sections instead of three. They land in
# `builder_state.ref` rather than at the top level, so they are kept in their own
# table — mixing them into ALIASES would let a Ref2VA field overwrite a base one.
REF_ALIASES = {
    "subject_definitions": ("subject_definitions", "subjectdefinitions", "subjects",
                            "subject_defs"),
    "summary": ("summary", "task_summary", "intent"),
    "retention_analysis": ("retention_analysis", "retentionanalysis", "retention"),
    "detailed_description": ("detailed_description", "detaileddescription", "detail",
                             "shot_description"),
    "soundscape": ("overall_soundscape", "overallsoundscape", "soundscape", "sound",
                   "audio"),
    "music": ("non_diegetic_music", "nondiegeticmusic", "music", "bgm", "score"),
}

# Fields that exist only in Ref2VA. Seeing one of these means the text is a
# Ref2VA rewrite, not a base-mode prompt.
REF_ONLY = ("subject_definitions", "summary", "retention_analysis",
            "detailed_description")

_FENCE = re.compile(r"^\s*```[a-zA-Z0-9_+-]*\s*\n?|\n?\s*```\s*$")

# 노드가 모드와 duration 을 보고 자동으로 붙이는 정렬 문장. LLM 이 같이 써 보내면
# 최종 프롬프트에 두 번 들어가므로 여기서 걷어낸다. 글자가 완전히 같지 않을 수 있어
# 앞부분만 느슨하게 잡는다.
_HEAD_PATTERNS = (
    re.compile(r"^\s*For the target video,.*?is fully referenced\.\s*", re.IGNORECASE | re.DOTALL),
    re.compile(r"^\s*How the reference pictures align with the target video[^\n]*\n?",
               re.IGNORECASE),
)

# 평문(MiniMax 공식) 형식: 줄 앞에 라벨이 오고 그 뒤가 내용.
_LABEL_ALIASES = {alias: field for field, aliases in ALIASES.items() for alias in aliases}
_LABEL_RE = re.compile(
    r"^[ \t>#*_-]*(" + "|".join(sorted((re.escape(a) for a in _LABEL_ALIASES), key=len, reverse=True))
    + r")[ \t]*:[ \t]*",
    re.IGNORECASE | re.MULTILINE,
)


def strip_alignment_head(text):
    """자동 생성되는 정렬 문장을 앞에서 제거한다."""
    out = str(text or "")
    for _ in range(3):                      # 두 문장이 겹쳐 오는 경우가 있다
        before = out
        for pattern in _HEAD_PATTERNS:
            out = pattern.sub("", out, count=1)
        if out == before:
            break
    return out.strip()


_REF_LABEL_ALIASES = {alias: field for field, aliases in REF_ALIASES.items()
                      for alias in aliases}
_REF_LABEL_RE = re.compile(
    r"^[ \t>#*_-]*(" + "|".join(sorted((re.escape(a) for a in _REF_LABEL_ALIASES),
                                       key=len, reverse=True))
    + r")[ \t]*:[ \t]*",
    re.IGNORECASE | re.MULTILINE,
)


def parse_ref(text):
    """Ref2VA 여섯 섹션을 뽑는다. base 모드 세 칸과는 다른 자리로 들어간다.

    반환은 {"ok", "fields", "found", "warnings"}. Ref2VA 전용 필드가 하나도 없으면
    base 모드 텍스트로 보고 ok=False 를 돌려준다 — overall_soundscape 처럼 두 모드가
    공유하는 라벨만 보고 Ref2VA 라고 단정하면 안 되기 때문이다.
    """
    result = {"ok": False, "fields": {}, "found": [], "warnings": []}
    if not isinstance(text, str) or not text.strip():
        return result

    source = strip_fence(text)
    data = None
    if "{" in source:
        blob = extract_json_object(source)
        if blob is not None:
            try:
                loaded = json.loads(blob)
            except ValueError:
                loaded = None
            if isinstance(loaded, dict):
                data = loaded

    if data is not None:
        for key, value in data.items():
            field = _REF_LABEL_ALIASES.get(_norm_key(key))
            if field and field not in result["fields"]:
                result["fields"][field] = strip_alignment_head(_flatten(value).strip())
                result["found"].append(field)
    else:
        matches = list(_REF_LABEL_RE.finditer(source))
        for index, match in enumerate(matches):
            field = _REF_LABEL_ALIASES[match.group(1).lower()]
            if field in result["fields"]:
                continue
            end = matches[index + 1].start() if index + 1 < len(matches) else len(source)
            result["fields"][field] = strip_alignment_head(source[match.end():end].strip())
            result["found"].append(field)

    if not any(field in result["fields"] for field in REF_ONLY):
        return {"ok": False, "fields": {}, "found": [], "warnings": []}

    missing = [f for f in REF_ALIASES if f not in result["fields"]]
    if "music" in missing:
        result["fields"]["music"] = "N/A"
        missing.remove("music")
    if missing:
        result["warnings"].append("Ref2VA 섹션이 빠졌습니다: " + ", ".join(missing))
    result["ok"] = True
    return result


def parse_flat(text):
    """`integrated_multimodal_description: ...` 형태의 평문에서 세 칸을 뽑는다.

    LLM 이 JSON 대신 MiniMax 공식 평문 형식을 뱉는 일이 흔하다. SKILL.md 를 읽고
    답하게 하면 문서의 형식을 그대로 따르기 때문이다. 그 출력을 그대로 쓸 수 있어야
    SKILL.md 를 JSON 용으로 고쳐 쓰지 않아도 된다.
    """
    source = strip_fence(str(text or ""))
    matches = list(_LABEL_RE.finditer(source))
    if not matches:
        return None

    fields = {}
    order = []
    for index, match in enumerate(matches):
        field = _LABEL_ALIASES[match.group(1).lower()]
        end = matches[index + 1].start() if index + 1 < len(matches) else len(source)
        value = source[match.end():end].strip()
        if field in fields:
            continue
        fields[field] = strip_alignment_head(value)
        order.append(field)
    return fields, order


def _norm_key(key):
    return re.sub(r"[^a-z0-9]+", "_", str(key).strip().lower()).strip("_")


def _canonical(key):
    normalised = _norm_key(key)
    for field, spellings in ALIASES.items():
        if normalised in spellings or normalised.replace("_", "") in spellings:
            return field
    return None


def strip_fence(text):
    """Remove a leading ```json / trailing ``` pair if present."""
    out = _FENCE.sub("", text or "")
    return _FENCE.sub("", out)


def extract_json_object(text):
    """Return the first balanced {...} in `text`, or None.

    Brace counting is string- and escape-aware so a `}` inside a description does not
    truncate the object.
    """
    if not isinstance(text, str):
        return None
    source = strip_fence(text)
    start = source.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    return None


def _flatten(value):
    """LLMs answer with a list of shots about as often as with one string."""
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return "\n".join(_flatten(item) for item in value if item not in (None, ""))
    if isinstance(value, dict):
        return "\n".join(f"{key}: {_flatten(val)}" for key, val in value.items())
    if value is None:
        return ""
    return str(value)


def _finalise(result):
    """세 칸이 하나라도 잡혔으면 music 기본값을 채우고 ok 로 만든다."""
    if not result["found"]:
        return result
    if "music" not in result["fields"]:
        result["fields"]["music"] = "N/A"
        result["defaulted"].append("music")
    result["ok"] = True
    return result


def _finish_flat(text, result):
    """JSON 이 아닐 때 평문 형식으로 한 번 더 시도한다."""
    parsed = parse_flat(text)
    if parsed is None:
        return result
    fields, order = parsed
    result["fields"] = fields
    result["found"] = order
    return _finalise(result)


def parse(text):
    """Pull the three base-mode fields out of `text`.

    Two shapes are accepted. A JSON object is the primary form. Failing that, the plain
    MiniMax layout — `integrated_multimodal_description: ...` on its own line — is tried,
    because an LLM told to follow SKILL.md reproduces the format from that document rather
    than emitting JSON. Supporting both means SKILL.md never has to be rewritten for this
    pipeline's convenience.

    Returns {"ok", "fields", "found", "defaulted", "warnings"}. `ok` is False for text that
    carries no recognised field — that is an ordinary prompt and the caller must leave it
    alone.
    """
    result = {"ok": False, "fields": {}, "found": [], "defaulted": [], "warnings": []}
    if not isinstance(text, str) or not text.strip():
        return result

    if "{" not in text:
        return _finish_flat(text, result)

    blob = extract_json_object(text)
    if blob is None:
        return result
    try:
        data = json.loads(blob)
    except ValueError as exc:
        if text.strip().startswith(("{", "```")):
            result["warnings"].append(f"JSON 처럼 보이지만 파싱에 실패했습니다: {exc}")
        return result
    if not isinstance(data, dict):
        return result

    # A nested wrapper such as {"prompt": {...}} is common enough to be worth one hop.
    if not any(_canonical(key) for key in data):
        for value in data.values():
            if isinstance(value, dict) and any(_canonical(key) for key in value):
                data = value
                break

    unknown = []
    for key, value in data.items():
        field = _canonical(key)
        if field is None:
            unknown.append(str(key))
            continue
        if field in result["fields"]:
            continue
        result["fields"][field] = strip_alignment_head(_flatten(value).strip())
        result["found"].append(field)

    if not result["found"]:
        # 중괄호가 있었지만 아는 키가 없었다. 평문 형식일 수 있으니 한 번 더 본다.
        return _finish_flat(text, result)

    if unknown:
        result["warnings"].append("알 수 없는 키는 무시했습니다: " + ", ".join(unknown[:8]))
    return _finalise(result)
