"""Korean -> English for MiniMax H3 prompt fields.

Three rules make this safe to run over a prompt that is mostly English already:

1. A line without Hangul is never sent to the translator. That is what keeps the
   node's built-in English (labels, alignment sentences, task-type enums) byte-identical.
2. Translation is line-wise. `subject_definitions` and `retention_analysis` are parsed
   by splitting on newlines in the DaSiWa backend, so line count and blank lines must survive.
3. Structural tokens are counted before and after. Google preserves `[Shot 1]`, `<Subject 1>`,
   `fully_preserved` and `00:04.500` in practice, but "in practice" is not a guarantee —
   if one goes missing the line is reverted to the Korean original.

Everything fails open. A network error, a timeout, a missing dependency: the original text
is returned and the run continues. A dead translator must never cost a queued job.
"""
import hashlib
import json
import os
import re
import threading

LOG = "[H3 ko2en]"

_HANGUL = re.compile(r"[가-힣ᄀ-ᇿ㄰-㆏]")

# Tokens the MiniMax H3 format is parsed by. Losing one silently corrupts the prompt.
_PROTECTED = re.compile(
    r"\[[Ss]hot\s+\d+\]"                       # [Shot 1]
    r"|<[A-Za-z][A-Za-z ]{0,15}\d+>"           # <Picture 1>, <Subject 2>
    r"|\d{2}:\d{2}\.\d{3}"                     # 00:04.500
    r"|\b\d+\.\d{2}-second\b"                  # 5.10-second
    r"|\b(?:fully_preserved|partially_preserved|attribute_transfer|weak_reference"
    r"|fully_copy|partially_copy|reference)\b"
    r"|N/A"
)

# Spoken dialogue and on-screen text are written in double quotes, and both must reach the
# model verbatim: translating `says in Korean: "여기서 기다려."` produces a video speaking
# English. Quoted spans are swapped for a sentinel before the call and put back after.
# @@N@@ was picked because Google returns it untouched; if one goes missing anyway the
# line falls back to the original.
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
_SENTINEL = "@@{}@@"

_HERE = os.path.dirname(os.path.abspath(__file__))
_CONFIG_PATH = os.path.join(_HERE, "config.json")
_DEFAULT_CONFIG = {
    "enabled": True,
    "auto_translate_on_run": True,
    "timeout": 8,
    "target_lang": "en",
    "log_translations": True,
}

_CACHE_LIMIT = 5000
_lock = threading.Lock()
_cache = None
_cache_path = None
_cache_dirty = False
_engine_warned = False


# --------------------------------------------------------------------------- config

def config():
    """Read config.json on every call so `enabled` can be flipped without a restart."""
    merged = dict(_DEFAULT_CONFIG)
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            merged.update(loaded)
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as exc:
        print(f"{LOG} config.json is unreadable ({exc}); using defaults.")
    return merged


# --------------------------------------------------------------------------- cache

def _resolve_cache_path():
    global _cache_path
    if _cache_path:
        return _cache_path
    base = None
    try:
        import folder_paths
        base = folder_paths.get_user_directory()
    except Exception:
        base = None
    if not base:
        base = os.path.join(_HERE, "_cache")
    _cache_path = os.path.join(base, "default", "h3_ko2en_cache.json") \
        if os.path.isdir(os.path.join(base, "default")) else os.path.join(base, "h3_ko2en_cache.json")
    return _cache_path


def _load_cache():
    global _cache
    if _cache is not None:
        return _cache
    _cache = {}
    try:
        with open(_resolve_cache_path(), "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            _cache = {k: v for k, v in loaded.items() if isinstance(v, str)}
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as exc:
        print(f"{LOG} cache unreadable ({exc}); starting empty.")
    return _cache


def flush_cache():
    """Write the cache once per run instead of once per line."""
    global _cache_dirty
    with _lock:
        if not _cache_dirty or _cache is None:
            return
        path = _resolve_cache_path()
        payload = _cache
        if len(payload) > _CACHE_LIMIT:
            payload = dict(list(payload.items())[-_CACHE_LIMIT:])
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
            os.replace(tmp, path)
            _cache_dirty = False
        except OSError as exc:
            print(f"{LOG} could not write cache ({exc}).")


def _cache_key(text, lang):
    return hashlib.sha1(f"{lang}|{text}".encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- engine

def has_hangul(text):
    return bool(_HANGUL.search(text or ""))


def _token_counts(text):
    counts = {}
    for match in _PROTECTED.finditer(text or ""):
        counts[match.group(0)] = counts.get(match.group(0), 0) + 1
    return counts


def tokens_survived(source, result):
    """Every structural token in `source` must still appear in `result`, at least as often."""
    after = _token_counts(result)
    return all(after.get(token, 0) >= count for token, count in _token_counts(source).items())


def _engine(cfg):
    """Return a callable str -> str, or None when the dependency is unavailable."""
    global _engine_warned
    try:
        from deep_translator import GoogleTranslator
    except ImportError:
        if not _engine_warned:
            _engine_warned = True
            print(f"{LOG} deep-translator is not installed; translation is off. "
                  f"Install with: python_embeded\\python.exe -m pip install deep-translator")
        return None
    target = cfg.get("target_lang") or "en"
    translator = GoogleTranslator(source="auto", target=target)
    return translator.translate


def mask_quoted(line):
    """Replace every double-quoted span with @@N@@. Returns (masked, spans)."""
    spans = []

    def swap(match):
        spans.append(match.group(0))
        return _SENTINEL.format(len(spans) - 1)

    return _QUOTED.sub(swap, line), spans


def unmask_quoted(text, spans):
    """Put the quoted spans back. Returns None if the translator ate a sentinel."""
    for index, span in enumerate(spans):
        token = _SENTINEL.format(index)
        if token not in text:
            return None
        text = text.replace(token, span, 1)
    return text


def translate_line(line, cfg=None, engine=None):
    """Translate one line. Returns the original on skip, cache miss failure, or token loss."""
    global _cache_dirty
    cfg = cfg or config()
    if not line or not line.strip() or not has_hangul(line):
        return line

    lang = cfg.get("target_lang") or "en"
    key = _cache_key(line, lang)
    with _lock:
        cached = _load_cache().get(key)
    if cached is not None:
        return cached

    masked, spans = mask_quoted(line)
    if not has_hangul(masked):
        # Every Korean word was inside quotes: dialogue or on-screen text. Leave it alone.
        return line

    call = engine if engine is not None else _engine(cfg)
    if call is None:
        return line
    try:
        result = call(masked)
    except Exception as exc:                                   # network, quota, parse, anything
        print(f"{LOG} translation failed, keeping Korean ({type(exc).__name__}: {exc}).")
        return line
    if not isinstance(result, str) or not result.strip():
        return line
    if spans:
        result = unmask_quoted(result, spans)
        if result is None:
            print(f"{LOG} quoted span lost in translation, keeping Korean: {line[:60]!r}")
            return line
    if not tokens_survived(line, result):
        print(f"{LOG} structural token lost in translation, keeping Korean: {line[:60]!r}")
        return line

    with _lock:
        _load_cache()[key] = result
        _cache_dirty = True
    return result


def translate_text(text, cfg=None, engine=None):
    """Line-wise translation that preserves line count, blank lines and line endings."""
    if not isinstance(text, str) or not text.strip() or not has_hangul(text):
        return text
    cfg = cfg or config()
    call = engine if engine is not None else _engine(cfg)
    if call is None:
        return text
    lines = text.split("\n")
    return "\n".join(translate_line(line, cfg, call) for line in lines)


def translate_many(texts, cfg=None, engine=None):
    """Used by the HTTP route so the browser and the run-time wrapper share one cache."""
    cfg = cfg or config()
    call = engine if engine is not None else _engine(cfg)
    out = [translate_text(t if isinstance(t, str) else "", cfg, call) for t in (texts or [])]
    flush_cache()
    return out
