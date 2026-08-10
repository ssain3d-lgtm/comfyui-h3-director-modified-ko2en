"""Offline test suite. No network, no ComfyUI import.

    python_embeded\\python.exe custom_nodes\\zz-h3-ko2en\\.tests\\test_h3_ko2en.py

Results go to _result.txt in UTF-8 because the Windows console here is cp949 and dies on
the arrows and box characters in the report.
"""
import importlib.util
import io
import json
import os
import sys
import types

PACK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASIWA = os.path.join(os.path.dirname(PACK), "ComfyUI-DaSiWa-Nodes", "nodes")

_pkg = types.ModuleType("h3pkg")
_pkg.__path__ = [PACK]
sys.modules["h3pkg"] = _pkg


def _load(name, path=None, package="h3pkg"):
    full = f"{package}.{name}" if package else name
    spec = importlib.util.spec_from_file_location(full, path or os.path.join(PACK, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[full] = module
    spec.loader.exec_module(module)
    return module


ko2en = _load("ko2en")
h3_json = _load("h3_json")
fields = _load("fields")
patch = _load("patch")

RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append((bool(condition), name, "" if condition else detail))


def eq(name, actual, expected):
    check(name, actual == expected, f"기대={expected!r} 실제={actual!r}")


# --------------------------------------------------------------------------- fake engine

class FakeEngine:
    """Deterministic stand-in. Only touches the Korean words the tests use."""

    WORDS = {
        "붉은 드레스의 여자가 천천히 고개를 돌린다": "A woman in a red dress slowly turns her head",
        "빗소리와 먼 천둥": "Rain and distant thunder",
        "여자가 골목을 걷는다": "A woman walks down an alley",
        "의상과 얼굴이 동일하게 유지됨": "Outfit and face remain the same",
        "첫 번째 인물": "the first character",
        "골목": "alley",
        "차분한 피아노": "Calm piano",
        "두 번째 샷": "the second shot",
    }

    def __init__(self):
        self.calls = []

    def __call__(self, text):
        self.calls.append(text)
        out = text
        for korean, english in self.WORDS.items():
            out = out.replace(korean, english)
        return out


def fake_tr(engine):
    cfg = {"target_lang": "en"}
    return lambda text: ko2en.translate_text(text, cfg, engine)


# Tests must never read or write the real cache file.
ko2en._cache = {}
ko2en.flush_cache = lambda: None


def reset_cache():
    ko2en._cache = {}


# --------------------------------------------------------------------------- h3_json

def test_json():
    eq("평문은 JSON 이 아님", h3_json.parse("붉은 드레스의 여자가 걷는다")["ok"], False)
    eq("빈 문자열", h3_json.parse("")["ok"], False)

    plain = h3_json.parse('{"integrated_multimodal_description":"a","overall_soundscape":"b",'
                          '"non_diegetic_music":"c"}')
    check("정상 JSON 인식", plain["ok"])
    eq("3칸 값", [plain["fields"][k] for k in ("imd", "soundscape", "music")], ["a", "b", "c"])
    eq("defaulted 없음", plain["defaulted"], [])

    fenced = h3_json.parse('```json\n{"imd":"a","soundscape":"b"}\n```')
    check("코드펜스 제거", fenced["ok"])
    eq("펜스 안 값", fenced["fields"]["imd"], "a")

    preamble = h3_json.parse('물론이죠! 아래와 같습니다.\n{"imd":"a"}\n도움이 되었길 바랍니다.')
    check("앞뒤 잡담 제거", preamble["ok"])
    eq("잡담 속 값", preamble["fields"]["imd"], "a")

    eq("music 기본값", h3_json.parse('{"imd":"a"}')["fields"]["music"], "N/A")
    eq("music 기본값 표시", h3_json.parse('{"imd":"a"}')["defaulted"], ["music"])

    aliases = h3_json.parse('{"description":"a","audio":"b","bgm":"c"}')
    check("별칭 흡수", aliases["ok"])
    eq("별칭 값", [aliases["fields"][k] for k in ("imd", "soundscape", "music")], ["a", "b", "c"])

    listed = h3_json.parse('{"imd":["[Shot 1] one","[Shot 2] two"]}')
    eq("리스트는 줄바꿈으로", listed["fields"]["imd"], "[Shot 1] one\n[Shot 2] two")

    nested = h3_json.parse('{"prompt":{"imd":"a","soundscape":"b"}}')
    check("한 겹 감싼 것도 인식", nested["ok"])
    eq("감싼 값", nested["fields"]["imd"], "a")

    brace = h3_json.parse('{"imd":"he said {stop} and left","soundscape":"b"}')
    eq("문자열 안의 중괄호", brace["fields"]["imd"], "he said {stop} and left")

    broken = h3_json.parse('{"imd": "a",,}')
    eq("깨진 JSON 은 실패", broken["ok"], False)
    check("깨진 JSON 은 경고", broken["warnings"])

    unknown = h3_json.parse('{"imd":"a","camera":"dolly"}')
    check("모르는 키는 경고만", unknown["ok"] and unknown["warnings"])
    check("모르는 키는 버림", "camera" not in unknown["fields"])

    eq("아무 키도 없으면 실패", h3_json.parse('{"camera":"dolly"}')["ok"], False)


def test_flat_format():
    """LLM 이 SKILL.md 를 읽으면 JSON 이 아니라 MiniMax 공식 평문으로 답한다."""
    flat = (
        "For the target video, at 0.00 seconds into the target video, "
        "<Picture 1> (from [Shot 1]) is fully referenced.\n\n"
        "integrated_multimodal_description: [Shot 1] A woman stands near crates.\n\n"
        "overall_soundscape: Industrial machinery hums steadily.\n\n"
        "non_diegetic_music: A rhythmic industrial beat."
    )
    parsed = h3_json.parse(flat)
    check("평문 형식 인식", parsed["ok"])
    eq("평문 3칸 전부", sorted(parsed["found"]), ["imd", "music", "soundscape"])
    eq("imd 값", parsed["fields"]["imd"], "[Shot 1] A woman stands near crates.")
    eq("soundscape 값", parsed["fields"]["soundscape"], "Industrial machinery hums steadily.")
    eq("music 값", parsed["fields"]["music"], "A rhythmic industrial beat.")
    check("I2VA 정렬 문장 제거됨", "fully referenced" not in parsed["fields"]["imd"])
    check("라벨이 값에 안 섞임", "overall_soundscape" not in parsed["fields"]["imd"])

    fl2va = (
        "How the reference pictures align with the target video — Picture 1 (from Shot 1) "
        "aligns with the 0.00-second mark; Picture 2 aligns with the 5.10-second mark.\n"
        "integrated_multimodal_description: [Shot 1] Motion between the two frames.\n"
        "overall_soundscape: Wind.\n"
        "non_diegetic_music: N/A"
    )
    parsed = h3_json.parse(fl2va)
    check("FL2VA 정렬 문장도 제거", "align with the target video" not in parsed["fields"]["imd"])
    eq("FL2VA imd", parsed["fields"]["imd"], "[Shot 1] Motion between the two frames.")

    partial = "integrated_multimodal_description: only this one"
    parsed = h3_json.parse(partial)
    check("한 칸만 있어도 인식", parsed["ok"])
    eq("빠진 music 은 기본값", parsed["fields"]["music"], "N/A")
    eq("found 는 실제 있던 것만", parsed["found"], ["imd"])

    fenced = ("```\nintegrated_multimodal_description: x\novershoot: y\n"
              "overall_soundscape: z\n```")
    check("평문도 코드펜스 제거", h3_json.parse(fenced)["ok"])

    multiline = (
        "integrated_multimodal_description: [Shot 1] first line\n"
        "still the same field, second line\n"
        "and a third with a 00:04.500 timestamp\n\n"
        "overall_soundscape: rain"
    )
    parsed = h3_json.parse(multiline)
    check("여러 줄 값이 이어짐", parsed["fields"]["imd"].count("\n") == 2)
    check("콜론 있는 타임스탬프가 라벨로 오인되지 않음",
          "00:04.500" in parsed["fields"]["imd"])
    eq("다음 라벨에서 정확히 끊김", parsed["fields"]["soundscape"], "rain")

    eq("평범한 프롬프트는 여전히 통과", h3_json.parse("붉은 드레스의 여자가 걷는다")["ok"], False)
    eq("라벨 비슷한 산문은 무시", h3_json.parse("the overall soundscape was quiet")["ok"], False)

    # JSON 안에 정렬 문장이 들어간 경우도 걷어내야 한다.
    dirty = json.dumps({
        "integrated_multimodal_description":
            "For the target video, at 0.00 seconds into the target video, <Picture 1> "
            "(from [Shot 1]) is fully referenced.\n\n[Shot 1] Real content here.",
        "overall_soundscape": "hum",
    }, ensure_ascii=False)
    parsed = h3_json.parse(dirty)
    check("JSON 값 안의 정렬 문장도 제거", "fully referenced" not in parsed["fields"]["imd"])
    eq("본문은 남음", parsed["fields"]["imd"], "[Shot 1] Real content here.")

    eq("정렬 문장만 있으면 빈 문자열",
       h3_json.strip_alignment_head(
           "For the target video, at 0.00 seconds into the target video, "
           "<Picture 1> (from [Shot 1]) is fully referenced."), "")


# --------------------------------------------------------------------------- ko2en

def test_engine():
    reset_cache()
    engine = FakeEngine()
    tr = fake_tr(engine)

    english = ("How the reference pictures align with the target video - Picture 1 "
               "(from Shot 1) aligns with the 0.00-second mark.")
    eq("영어는 바이트 그대로", tr(english), english)
    eq("영어는 번역기 호출 안 함", engine.calls, [])

    eq("한글 감지", ko2en.has_hangul("붉은"), True)
    eq("영어는 한글 아님", ko2en.has_hangul("red dress"), False)

    multi = "[Shot 1] 붉은 드레스의 여자가 천천히 고개를 돌린다\n\n[Shot 2] The camera pushes in."
    result = tr(multi)
    eq("줄 수 보존", result.count("\n"), multi.count("\n"))
    check("빈 줄 보존", "\n\n" in result)
    check("Shot 토큰 보존", "[Shot 1]" in result and "[Shot 2]" in result)
    check("한글만 바뀜", "A woman in a red dress" in result)
    check("영어 줄은 그대로", "[Shot 2] The camera pushes in." in result)

    reset_cache()
    engine2 = FakeEngine()
    same = "붉은 드레스의 여자가 천천히 고개를 돌린다"
    tr2 = fake_tr(engine2)
    tr2(same)
    tr2(same)
    eq("캐시가 재호출을 막음", len(engine2.calls), 1)

    reset_cache()
    thief = lambda text: "A woman turns her head"          # noqa: E731 - drops [Shot 1]
    kept = ko2en.translate_text("[Shot 1] 붉은 드레스의 여자가 천천히 고개를 돌린다",
                                {"target_lang": "en"}, thief)
    eq("토큰 유실 시 한글 유지", kept, "[Shot 1] 붉은 드레스의 여자가 천천히 고개를 돌린다")

    reset_cache()
    marker_line = "<Subject 1> (appears in [Shot 1]): fully_preserved - 의상과 얼굴이 동일하게 유지됨"
    marker_out = fake_tr(FakeEngine())(marker_line)
    check("마커 enum 보존", "fully_preserved" in marker_out)
    check("Subject 토큰 보존", "<Subject 1>" in marker_out)
    check("마커 줄의 한글만 번역", "Outfit and face remain the same" in marker_out)

    reset_cache()

    def explode(_):
        raise RuntimeError("network down")

    eq("엔진 예외 시 원본", ko2en.translate_text("붉은 드레스의 여자가 천천히 고개를 돌린다",
                                              {"target_lang": "en"}, explode),
       "붉은 드레스의 여자가 천천히 고개를 돌린다")

    reset_cache()
    eq("빈 응답이면 원본", ko2en.translate_text("골목", {"target_lang": "en"}, lambda t: "  "), "골목")


def test_quoted():
    """Dialogue and on-screen text live in double quotes and must reach the model verbatim."""
    reset_cache()
    engine = FakeEngine()
    tr = fake_tr(engine)

    line = '<Subject 1> says in natural conversational Korean, softly: "여기서 기다려."'
    eq("따옴표뿐인 한글은 번역 안 함", tr(line), line)
    eq("그 경우 번역기를 부르지도 않음", engine.calls, [])

    reset_cache()
    engine = FakeEngine()
    engine.WORDS = dict(FakeEngine.WORDS)
    engine.WORDS["여자가 골목을 걷는다"] = "A woman walks down an alley"
    mixed = '여자가 골목을 걷는다. 그리고 말한다: "여기서 기다려."'
    out = fake_tr(engine)(mixed)
    check("대사 원문 보존", '"여기서 기다려."' in out)
    check("서술부는 번역", "A woman walks down an alley" in out)
    check("센티넬이 남지 않음", "@@" not in out)

    reset_cache()
    sign = '여자가 골목을 걷는다. 팻말에 "STOP" 이라고 쓰여 있다.'
    out = fake_tr(FakeEngine())(sign)
    check("화면 텍스트 보존", '"STOP"' in out)

    reset_cache()
    two = '"첫째" 그리고 여자가 골목을 걷는다 그리고 "둘째"'
    out = fake_tr(FakeEngine())(two)
    check("따옴표 여러 개 모두 보존", '"첫째"' in out and '"둘째"' in out)
    check("여러 개일 때도 센티넬 없음", "@@" not in out)

    reset_cache()
    curly = '여자가 골목을 걷는다. 그리고 말한다: “여기서 기다려.”'
    check("둥근 따옴표도 보호", "“여기서 기다려.”" in fake_tr(FakeEngine())(curly))

    reset_cache()
    masked, spans = ko2en.mask_quoted('말한다: "여기서 기다려."')
    eq("마스킹 결과", masked, "말한다: @@0@@")
    eq("추출된 스팬", spans, ['"여기서 기다려."'])
    eq("센티넬 유실 시 None", ko2en.unmask_quoted("says something", spans), None)

    reset_cache()
    eater = lambda text: text.replace("@@0@@", "")             # noqa: E731
    kept = ko2en.translate_text('여자가 골목을 걷는다 "여기서 기다려."',
                                {"target_lang": "en"}, eater)
    eq("센티넬을 먹으면 한글 원본 유지", kept, '여자가 골목을 걷는다 "여기서 기다려."')


# --------------------------------------------------------------------------- fields

def test_fields():
    reset_cache()
    tr = fake_tr(FakeEngine())
    builder = {
        "mode": "FL2VA",
        "imd": "붉은 드레스의 여자가 천천히 고개를 돌린다",
        "soundscape": "빗소리와 먼 천둥",
        "music": "N/A",
        "ref": {"subject_defs": [], "summary_types": ["reference generation"], "summary_text": "",
                "retention": [], "style_line": "", "detail": "", "soundscape": "", "music": "N/A"},
    }
    fields.translate_builder(builder, "FL2VA", tr)
    eq("imd 번역", builder["imd"], "A woman in a red dress slowly turns her head")
    eq("soundscape 번역", builder["soundscape"], "Rain and distant thunder")
    eq("N/A 는 그대로", builder["music"], "N/A")

    reset_cache()
    tr = fake_tr(FakeEngine())
    ref_state = {
        "mode": "REF2VA",
        "ref": {
            "summary": "[reference generation + video editing] 여자가 골목을 걷는다",
            "subject_definitions": "<Subject 1> 첫 번째 인물",
            "retention_analysis": "<Subject 1> (in [Shot 1]): fully_preserved - "
                                  "의상과 얼굴이 동일하게 유지됨",
            "detailed_description": "차분한 피아노",
            "soundscape": "빗소리와 먼 천둥",
            "music": "N/A",
            "retention": [{"label": "<Subject 1>", "context": "골목", "marker": "fully_preserved",
                           "note": "의상과 얼굴이 동일하게 유지됨"}],
            "subject_defs": [{"text": "첫 번째 인물"}],
        },
    }
    fields.translate_builder(ref_state, "REF2VA", tr)
    ref = ref_state["ref"]
    check("summary 의 enum 접두사 보존",
          ref["summary"].startswith("[reference generation + video editing] "))
    check("summary 본문만 번역", ref["summary"].endswith("A woman walks down an alley"))
    check("retention_analysis 마커 보존", "fully_preserved" in ref["retention_analysis"])
    check("retention_analysis 번역", "Outfit and face remain the same" in ref["retention_analysis"])
    eq("retention row 마커 미변경", ref["retention"][0]["marker"], "fully_preserved")
    eq("retention row note 번역", ref["retention"][0]["note"], "Outfit and face remain the same")
    eq("retention row context 번역", ref["retention"][0]["context"], "alley")
    eq("subject_defs text 번역", ref["subject_defs"][0]["text"], "the first character")

    reset_cache()
    blocks = [{"text": "여자가 골목을 걷는다", "enabled": True}, {"text": "A quiet street."}]
    fields.translate_blocks(blocks, fake_tr(FakeEngine()))
    eq("prompt_blocks 번역", blocks[0]["text"], "A woman walks down an alley")
    eq("영어 블록 그대로", blocks[1]["text"], "A quiet street.")


# --------------------------------------------------------------------------- transform

def _args(mode="FL2VA", prompt="", builder=None, timeline=None):
    return {
        "self": object(),
        "mode": mode,
        "prompt": prompt,
        "width": 1344,
        "height": 768,
        "duration": 5,
        "ref_image_size": "match",
        "timeline_data": json.dumps(timeline or {"version": 1, "items": [], "prompt_blocks": []}),
        "builder_state": json.dumps(builder) if builder is not None else "",
    }


def test_transform():
    engine = FakeEngine()
    original_translate = ko2en.translate_text
    ko2en.translate_text = lambda text: original_translate(text, {"target_lang": "en"}, engine)
    original_config = ko2en.config
    ko2en.config = lambda: {"enabled": True, "auto_translate_on_run": True,
                            "target_lang": "en", "log_translations": False}
    try:
        reset_cache()
        blob = json.dumps({"integrated_multimodal_description":
                           "[Shot 1] 붉은 드레스의 여자가 천천히 고개를 돌린다",
                           "overall_soundscape": "빗소리와 먼 천둥",
                           "non_diegetic_music": "차분한 피아노"}, ensure_ascii=False)

        arguments = _args(builder={"mode": "FL2VA", "imd": blob, "soundscape": "", "music": "N/A"})
        patch._transform(arguments)
        builder = json.loads(arguments["builder_state"])
        check("imd 의 JSON 이 3칸으로 분배됨",
              "A woman in a red dress" in builder["imd"] and "{" not in builder["imd"])
        eq("분배된 soundscape", builder["soundscape"], "Rain and distant thunder")
        eq("분배된 music", builder["music"], "Calm piano")
        check("분배 후에도 Shot 토큰", "[Shot 1]" in builder["imd"])

        reset_cache()
        arguments = _args(prompt=blob, builder={"mode": "FL2VA", "imd": "", "soundscape": ""})
        patch._transform(arguments)
        eq("prompt 에서 온 JSON 은 prompt 를 비움", arguments["prompt"], "")
        check("prompt JSON 도 분배됨",
              "A woman in a red dress" in json.loads(arguments["builder_state"])["imd"])

        reset_cache()
        arguments = _args(builder={"mode": "FL2VA", "imd": "붉은 드레스의 여자가 천천히 고개를 돌린다"})
        patch._transform(arguments)
        eq("평문 한글도 번역", json.loads(arguments["builder_state"])["imd"],
           "A woman in a red dress slowly turns her head")

        reset_cache()
        untouched = _args(builder={"mode": "FL2VA", "imd": "[Shot 1] A woman in a red dress.",
                                   "soundscape": "Rain.", "music": "N/A"})
        before = dict(untouched)
        patch._transform(untouched)
        eq("순수 영어면 인자를 손대지 않음", untouched, before)

        reset_cache()
        timeline = {"version": 1, "items": [],
                    "prompt_blocks": [{"text": "여자가 골목을 걷는다", "enabled": True}]}
        arguments = _args(timeline=timeline, builder={"mode": "FL2VA"})
        patch._transform(arguments)
        eq("prompt_blocks 도 번역",
           json.loads(arguments["timeline_data"])["prompt_blocks"][0]["text"],
           "A woman walks down an alley")

        reset_cache()
        arguments = _args(mode="REF2VA", builder={"mode": "REF2VA", "imd": blob})
        patch._transform(arguments)
        check("REF2VA 에서는 JSON 분배를 하지 않음",
              json.loads(arguments["builder_state"])["imd"].strip().startswith("{"))

        reset_cache()
        ko2en.config = lambda: {"enabled": False}
        off = _args(builder={"mode": "FL2VA", "imd": "붉은 드레스의 여자가 천천히 고개를 돌린다"})
        snapshot = dict(off)
        patch._transform(off)
        eq("enabled=false 면 무동작", off, snapshot)
    finally:
        ko2en.translate_text = original_translate
        ko2en.config = original_config


# --------------------------------------------------------------------------- install

def test_install():
    class Director:
        FUNCTION = "build_guide"
        seen = {}

        def build_guide(self, mode, prompt, width, height, duration, ref_image_size,
                        timeline_data, builder_state="", fl2va_model=None, ref2va_model=None):
            Director.seen = {"mode": mode, "prompt": prompt, "builder_state": builder_state}
            return "guide"

    class Renamed:
        FUNCTION = "build_guide"

        def build_guide(self, mode, width, height):        # no prompt/timeline_data/builder_state
            return "guide"

    fake_nodes = types.ModuleType("nodes")
    fake_nodes.NODE_CLASS_MAPPINGS = {"MiniMaxH3Director": Director}
    sys.modules["nodes"] = fake_nodes

    original_config = ko2en.config
    original_translate = ko2en.translate_text
    ko2en.config = lambda: {"enabled": True, "auto_translate_on_run": True,
                            "target_lang": "en", "log_translations": False}
    engine = FakeEngine()
    ko2en.translate_text = lambda text: original_translate(text, {"target_lang": "en"}, engine)
    try:
        reset_cache()
        eq("수정 노드 설치됨", patch.install(), True)
        eq("두 번 설치해도 안전", patch.install(), True)
        modified = patch.get_modified_node_class()
        check("수정 노드는 원본의 하위 클래스", issubclass(modified, Director))
        check("원본 함수는 건드리지 않음", not getattr(Director.build_guide, "_h3_ko2en", False))
        check("수정 함수만 래퍼", getattr(modified.build_guide, "_h3_ko2en", False))

        modified().build_guide(
            mode="FL2VA", prompt="", width=1344, height=768, duration=5, ref_image_size="match",
            timeline_data='{"items":[],"prompt_blocks":[]}',
            builder_state=json.dumps({"mode": "FL2VA",
                                      "imd": "붉은 드레스의 여자가 천천히 고개를 돌린다"},
                                     ensure_ascii=False))
        eq("수정 노드가 번역된 값을 받음",
           json.loads(Director.seen["builder_state"])["imd"],
           "A woman in a red dress slowly turns her head")

        Director().build_guide(
            mode="FL2VA", prompt="원본 한글", width=1344, height=768, duration=5,
            ref_image_size="match", timeline_data='{"items":[]}', builder_state="")
        eq("원본 노드는 한글을 그대로 받음", Director.seen["prompt"], "원본 한글")

        eq("수정 클래스 해제됨", patch.uninstall(), True)
        eq("해제 후 수정 클래스 없음", patch.get_modified_node_class(), None)
        check("해제 뒤에도 원본은 그대로", not getattr(Director.build_guide, "_h3_ko2en", False))

        fake_nodes.NODE_CLASS_MAPPINGS = {"MiniMaxH3Director": Renamed}
        eq("인자가 바뀌면 설치 거부", patch.install(), False)

        fake_nodes.NODE_CLASS_MAPPINGS = {}
        eq("대상 노드가 없으면 설치 거부", patch.install(), False)
    finally:
        ko2en.config = original_config
        ko2en.translate_text = original_translate
        sys.modules.pop("nodes", None)


# --------------------------------------------------------------------------- integration

def test_against_real_builder():
    """Feed the translated state into DaSiWa's own build_prompt and check the scaffolding."""
    path = os.path.join(DASIWA, "helper_minimax_h3_prompt_builder.py")
    if not os.path.exists(path):
        check("DaSiWa 헬퍼 존재", False, path)
        return
    real = _load("dasiwa_builder", path, package=None)

    reset_cache()
    engine = FakeEngine()
    blob = json.dumps({"integrated_multimodal_description":
                       "[Shot 1] 붉은 드레스의 여자가 천천히 고개를 돌린다",
                       "overall_soundscape": "빗소리와 먼 천둥"}, ensure_ascii=False)
    parsed = h3_json.parse(blob)
    state = real.default_builder_state("FL2VA")
    state.update(parsed["fields"])
    state["mode"] = "FL2VA"
    fields.translate_builder(state, "FL2VA", fake_tr(engine))
    out = real.build_prompt(state)

    check("내장 정렬 문장 그대로",
          "How the reference pictures align with the target video" in out)
    check("라벨 그대로", "integrated_multimodal_description:" in out
          and "overall_soundscape:" in out and "non_diegetic_music:" in out)
    check("본문은 영어", "A woman in a red dress slowly turns her head" in out)
    check("사운드도 영어", "Rain and distant thunder" in out)
    check("한글이 남지 않음", not ko2en.has_hangul(out))
    check("Shot 토큰 살아있음", "[Shot 1]" in out)
    check("music 기본값 유지", out.rstrip().endswith("N/A"))


# --------------------------------------------------------------------------- run

for suite in (test_json, test_flat_format, test_engine, test_quoted, test_fields, test_transform, test_install,
              test_against_real_builder):
    try:
        suite()
    except Exception as error:                                    # a crash is a failure, not a stop
        RESULTS.append((False, f"{suite.__name__} 실행 중 예외", repr(error)))

passed = sum(1 for ok, _, _ in RESULTS if ok)
failed = len(RESULTS) - passed
report = [f"{passed} pass / {failed} fail", ""]
for ok, name, detail in RESULTS:
    report.append(("  ok   " if ok else "  FAIL ") + name + (f"   [{detail}]" if detail else ""))
io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_result.txt"),
        "w", encoding="utf-8").write("\n".join(report) + "\n")
print(f"{passed} pass / {failed} fail")
sys.exit(1 if failed else 0)
