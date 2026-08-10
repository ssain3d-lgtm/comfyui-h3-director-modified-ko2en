# ComfyUI H3 Director Modified — ko2en

Write MiniMax H3 prompts in Korean. Paste an LLM's answer in one go. Reuse the
reference images you already attached.

This adds **one extra node**, `MiniMax H3 Director Modified`, next to the original
from [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes).
The original node is left exactly as it is.

| | |
|---|---|
| **Korean in, English out** | Only the fields you wrote are translated, at queue time. Text inside `"double quotes"` is never translated, so spoken dialogue and on-screen text survive verbatim. |
| **Paste a whole prompt** | JSON *or* MiniMax's plain `field: value` layout. Base modes fill 3 fields, Ref2VA fills 6. The auto-generated alignment sentence is stripped so it is not duplicated. |
| **`stitched_images` output** | The timeline images, joined into one picture with a mid-grey separator, ready to hand to a vision LLM. No need to attach them twice. |

## Requirements

- [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) — **required.**
  This pack subclasses its node at runtime and borrows its UI. It contains none of
  that project's code and does nothing on its own.
- `deep-translator` (`pip install deep-translator`) — optional. Without it the
  translation is skipped and everything else still works.

## Install

```
cd ComfyUI/custom_nodes
git clone https://github.com/ssain3d-lgtm/comfyui-h3-director-modified-ko2en
```

Restart ComfyUI, then hard-refresh the browser (Ctrl+F5).

The folder must sort **after** `ComfyUI-DaSiWa-Nodes`, because that pack has to
register its class first. The default lowercase name already does. If the console
says the target node was not found, rename the folder with a `zz-` prefix.

## Attribution

MiniMax H3 Director and its prompt builder are by
[darksidewalker](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) (GPL-3.0).
This pack is an overlay that requires it, not a fork or a copy.

## License

GPL-3.0, matching ComfyUI-DaSiWa-Nodes. This pack subclasses that project's node
class and calls its JS extension at runtime, so it is licensed the same way rather
than leaving the question open.

---

아래는 한국어 설명입니다.

DaSiWa 원본은 그대로 두고 `MiniMax H3 Director Modified` 노드를 하나 더 등록합니다.
수정 노드에는 다음 두 가지가 추가됩니다.

1. **한글로 써도 됩니다.** Run 할 때 내가 쓴 칸만 영어로 번역해서 모델에 넘깁니다.
2. **JSON 한 덩어리로 3칸을 채웁니다.** LLM 출력을 붙여넣으면
   `integrated_multimodal_description` / `overall_soundscape` / `non_diegetic_music`
   로 나뉘고, 그다음 칸에서 직접 고치면 됩니다.

DaSiWa 팩의 파일은 만들거나 고치지 않습니다.

## 두 노드 중 뭘 쓰나

| | 버튼 · 우클릭 메뉴 | Run 할 때 자동 번역 · JSON 분배 |
|---|---|---|
| `MiniMax H3 Director` (원본) | ✅ | ❌ |
| `MiniMax H3 Director Modified` | ✅ | ✅ |

버튼과 메뉴는 3칸을 다루는 순수 UI 라서 **두 노드 모두**에 붙습니다. 원본에서도
JSON 붙여넣기·복사·번역을 수동으로 쓸 수 있습니다. 차이는 백엔드뿐입니다 — 한글을
그대로 두고 Run 했을 때 알아서 영어로 바꿔주는 건 Modified 만 합니다.

### Modified 노드는 DaSiWa 의 UI 를 빌려 씁니다

DaSiWa 의 확장은 `node.comfyClass === "MiniMaxH3Director"` 하나만 봅니다
(`js/minimax_h3_director.js:662`). 그래서 하위 클래스인 Modified 는 타임라인도 3칸도
없는 맨몸 노드가 됩니다. 그쪽 소스를 복사하거나 고치는 대신, **등록된 확장 객체의
`nodeCreated` / `loadedGraphNode` 를 그대로 호출**하되 그 순간만 원본 클래스 이름을
내보이고 곧바로 되돌립니다. 그 이름 검사는 진입점에서 한 번뿐이고 내부 설치 코드는
`comfyClass` 를 다시 읽지 않습니다.

원본 노드에는 이 빌려오기를 **하지 않습니다.** DaSiWa 가 이미 UI 를 만들어 놨는데
설치기를 또 부르면 패널이 두 겹으로 쌓입니다.

DaSiWa 가 진입점 이름이나 검사 방식을 바꾸면 Modified 노드의 UI 가 안 붙을 수 있습니다.
그때는 콘솔에 경고가 찍히고, **원본 노드 + 수동 메뉴 조합은 그대로 동작합니다.**

## 지우는 법

이 폴더를 지우고 ComfyUI를 재시작하면 Modified 노드만 사라집니다. 원본 노드는 그대로입니다.
캐시 파일 `user/default/h3_ko2en_cache.json` 하나가 남는데 그것도 지우면 됩니다.

잠깐만 끄려면 `config.json` 의 `"enabled": false` — 재시작 불필요.

## 쓰는 법

프롬프트 패널 맨 위에 버튼 두 개가 붙습니다.

```
┌──────────────────────────────────────────────┐
│  📥 JSON 붙여넣기      │  📋 JSON 복사        │
├──────────────────────────────────────────────┤
│  integrated_multimodal_description           │
```

- **붙여넣기** — 창에 JSON 을 붙이면 3칸이 채워집니다. 그다음 칸에서 직접 고치세요.
- **복사** — 지금 3칸에 있는 내용을 그대로 JSON 으로 만들어 클립보드에 넣습니다.
  손으로 고친 걸 LLM 에 다시 물리거나 다른 워크플로우로 옮길 때 씁니다.
  클립보드 권한이 막히면 창으로 띄워서 직접 복사할 수 있게 합니다.

버튼은 **litegraph 위젯이 아니라 DOM 요소**입니다. 이유는 아래 "왜 DOM 버튼인가" 참고.

같은 기능이 **우클릭**에도 있습니다:

| 메뉴 | 하는 일 |
|---|---|
| 📥 JSON → 3칸 채우기 | 창에 JSON 붙여넣기 → 3칸이 채워짐 |
| 📥 JSON → 3칸 채우기 + 영어 번역 | 위 + 채우면서 영어로 |
| 📋 현재 3칸 → JSON 복사 | 지금 내용을 JSON 으로 클립보드에 |
| 🌐 3칸 한글 → 영어 번역 | 손으로 쓴 한글을 Run 전에 영어로 바꿔서 확인 |
| ↩ 방금 … 되돌리기 | 직전 변경 취소 (변경했을 때만 보임) |

복사본은 붙여넣기가 그대로 받아들이는 형식입니다 (왕복 테스트 있음).

### 붙여넣기는 두 가지 형식을 다 받습니다

```json
{"integrated_multimodal_description": "...", "overall_soundscape": "...", ...}
```
```
integrated_multimodal_description: ...
overall_soundscape: ...
non_diegetic_music: ...
```

두 번째는 MiniMax 공식 평문 형식입니다. LLM 에게 스킬 문서(`SKILL.md`)를 읽고
답하게 하면 JSON 이 아니라 **그 문서의 형식을 그대로 따라** 나오기 때문에 필요합니다.
덕분에 스킬 문서를 이 파이프라인용으로 고쳐 쓸 필요가 없습니다.

**정렬 문장은 자동으로 걷어냅니다.**

```
For the target video, at 0.00 seconds into the target video, <Picture 1> ...
How the reference pictures align with the target video — Picture 1 ...
```

이 두 문장은 노드가 모드와 duration 을 보고 직접 생성합니다
(`helper_minimax_h3_prompt_builder.py:121`). LLM 이 같이 써 보내면 최종 프롬프트에
두 번 들어가므로, JSON 값 안에 있든 평문 맨 앞에 있든 제거합니다.

우클릭을 안 써도 됩니다. **한글로 그냥 쓰고 Run** 하면 번역되고, **JSON 을
`integrated_multimodal_description` 칸에 붙여넣고 Run** 하면 분배됩니다.
LLM 노드를 숨은 `prompt` 입력에 링크로 꽂아도 같은 파서가 받습니다.

LLM 시스템 프롬프트는 [LLM_FORMAT.md](LLM_FORMAT.md) 에 있습니다.

## 내장 영어를 안 건드리는 방법

**한글이 한 글자도 없는 줄은 번역기에 보내지도 않습니다.** 그래서 노드가 만들어내는
영어는 바이트 단위로 그대로 나옵니다.

| 번역함 (내가 쓴 것) | 절대 안 건드림 (노드가 만든 것) |
|---|---|
| `imd`, `soundscape`, `music` | `integrated_multimodal_description:` 등 라벨 |
| `subject_definitions`, `summary_text` | FL2VA/I2VA/L2VA 정렬 문장 |
| `retention_analysis`, `style_line`, `detail` | `reference generation` 등 TASK_TYPES |
| `retention[]` 의 label · context · note | `fully_preserved` 등 마커 enum |
| `prompt` 위젯, `prompt_blocks[].text` | `[Shot N]`, `<Picture N>`, `00:04.500`, `N/A` |

**큰따옴표 안은 번역하지 않습니다.** 대사와 화면 텍스트가 거기 들어가기 때문입니다.
`말한다: "여기서 기다려."` 를 번역하면 MiniMax 가 영어로 말하는 영상을 만들어 버립니다.
따옴표 스팬은 `@@N@@` 로 치환한 뒤 번역하고 되돌리며, 센티넬이 하나라도 사라지면 그 줄은
한글 원본을 씁니다. 한글이 전부 따옴표 안에만 있으면 번역기를 부르지도 않습니다.

지켜야 할 세부는 세 가지입니다.

- **줄 단위로 번역합니다.** `subject_definitions` 와 `retention_analysis` 는 백엔드가
  `\n` 으로 쪼개서 파싱하므로 줄 수와 빈 줄이 그대로 살아야 합니다.
- **`summary` 의 `[...]` 접두사는 떼고 뒤만 보냅니다.**
  `[reference generation + video editing] 여자가 골목을 걷는다` 에서 대괄호 안은
  닫힌 enum 이라 번역기 손에 맡기지 않습니다.
- **번역 후 구조 토큰을 세어 봅니다.** 실측으로는 구글이 `[Shot 1]`·`<Subject 1>`·
  `fully_preserved`·`00:04.500` 를 잘 보존하지만 보장은 아니라서, 하나라도 사라지면
  그 줄은 한글 원본으로 되돌리고 경고를 남깁니다.

## 업데이트에 견디는 구조

DaSiWa 를 `git pull` 해도 이 폴더는 영향을 받지 않습니다. 본체를 수정하지 않고
**원본 클래스의 하위 클래스를 런타임에 별도 등록**하기 때문입니다.

```
ComfyUI-DaSiWa-Nodes 가 원본 클래스 등록
    → zz-h3-ko2en 이 하위 클래스 MiniMaxH3DirectorModified 등록
    → 원본은 그대로, 번역·JSON 전처리는 Modified 에만 적용
```

인자는 이름을 베껴 쓰지 않고 `inspect.signature` 로 바인딩합니다. 업스트림이 인자를
추가하거나 순서를 바꿔도 그대로 동작합니다. 실제로 읽는 네 개
(`mode`, `prompt`, `timeline_data`, `builder_state`) 는 설치 시점에 확인하고,
하나라도 없으면 **패치를 포기하고 콘솔에 남깁니다.** 노드는 원래대로 동작합니다.

부팅하면 이 줄이 찍힙니다.

```
[H3 ko2en] 수정 노드 등록=OK · 라우트=OK · 번역엔진=deep-translator · 사용=켜짐
```

### 프론트가 깨져도 기능은 남습니다

우클릭 메뉴가 3칸을 찾는 방법은 3단입니다.

| | 방법 | 깨지는 조건 |
|---|---|---|
| 1차 | textarea 앞 라벨 글자 매칭 | 포맷 키가 바뀔 때 (= MiniMax 포맷이 바뀔 때) |
| 2차 | 프롬프트 패널 안 textarea 순서 | 칸 순서가 바뀔 때 |
| 3차 | **백엔드 파서** — 칸에 JSON 붙여넣고 Run | 안 깨짐 |

라벨(`integrated_multimodal_description` 등)은 MiniMax H3 포맷 키 그 자체라서
이름을 바꿀 수가 없습니다. 그래서 클래스 이름이 아니라 이 글자를 앵커로 씁니다.

값은 직접 쑤셔넣지 않고 **DaSiWa 의 `onchange` 를 태워서** 넣습니다. 그러면
`builderState` 갱신과 `emit()` 이 그쪽 로직대로 돕니다. 쓴 뒤에 `builder_state`
위젯이 실제로 바뀌었는지 확인하고, 안 바뀌었으면 되돌리고 알려줍니다.

## 왜 DOM 버튼인가 — 위젯으로 만들었다가 워크플로우를 망가뜨렸습니다

처음에 `node.addWidget("button", ...)` 로 만들었고, 실제 워크플로우를 손상시켰습니다.
같은 실수를 반복하지 않으려고 남깁니다.

```
불러오기(configure) → 위젯 8개   ← 버튼은 nodeCreated 뒤 setTimeout 으로 추가되므로 아직 없음
저장(serialize)     → 위젯 9개   ← 버튼이 맨 앞에 값을 하나 더 씀
```

`widgets_values` 는 **위치로** 복원되므로, 저장할 때마다 앞이 한 칸씩 밀립니다.
탭 전환 한 번에 이렇게 됐습니다.

| 위젯 | 실제로 받은 값 | 증상 |
|---|---|---|
| `duration` | `'I2VA'` (mode 문자열) | **NaN** |
| `ref_image_size` | `10` (duration 숫자) | **10** |
| `timeline_data` | `'match'` | JSON 파싱 실패 → DaSiWa 가 초기화 → **첨부 이미지 소실** |
| `builder_state` | 엉뚱한 문자열 | **프롬프트 소실** |

`widget.serialize = false` 는 막아주지 못했습니다. **DOM 요소는 직렬화에 참여할 방법
자체가 없으므로** 이 문제가 원천적으로 생기지 않습니다. 회귀 테스트 세 개
(`node.widgets 를 건드리지 않음`, `위젯 이름 순서 불변`, `addWidget 을 쓰지 않음`)가
지키고 있습니다.

DaSiWa 가 모드 변경 시 패널을 다시 그리면 버튼이 사라지므로 `MutationObserver` 로
되살립니다. 패널을 못 찾으면 조용히 넘어가고 우클릭 메뉴는 그대로 동작합니다.

## 파서와 번역기는 파이썬에 한 벌만

프론트에 JS 파서를 또 두면 두 구현이 어긋납니다. 브라우저는 서버에 물어봅니다.

```
web/js/h3_ko2en.js ──POST /h3_ko2en/parse────▶ h3_json.py
                   ──POST /h3_ko2en/translate▶ ko2en.py
                                                   ▲
                        Run 때 patch.py 도 ─────────┘   같은 함수, 같은 캐시
```

브라우저에서 구글을 직접 못 부르는 CORS 문제도 이걸로 같이 해결됩니다.

## 실패해도 큐가 안 죽습니다

네트워크 오류, 타임아웃, `deep-translator` 미설치, 파싱 실패 — 전부 **원본을 그대로
통과**시키고 경고만 남깁니다. 번역이 안 되는 것보다 잡이 죽는 게 훨씬 나쁩니다.

## 캐시

`user/default/h3_ko2en_cache.json` 에 `sha1(한글) → 영어` 로 쌓입니다. 같은 프롬프트로
seed 만 바꿔 여러 번 돌릴 때 재호출이 없고, 두 번째부터는 오프라인에서도 돕니다.

> ComfyUI 는 노드 입력이 같으면 실행을 건너뜁니다. 입력은 **한글 원문** 기준이라,
> `config.json` 만 바꾸고 Run 하면 캐시된 결과가 그대로 나올 수 있습니다.
> 칸을 아무거나 한 글자 고쳤다 되돌리면 다시 실행됩니다.

## 의존성

`deep-translator` (이미 설치됨). 없으면 번역만 꺼지고 나머지는 정상 동작합니다.

```
python_embeded\python.exe -m pip install deep-translator
```

## 검증

```
python_embeded\python.exe ComfyUI\custom_nodes\zz-h3-ko2en\.tests\test_h3_ko2en.py   # 115 pass
node ComfyUI\custom_nodes\zz-h3-ko2en\.tests\test_h3_ko2en.mjs                       # 98 pass
```

네트워크 없이 돕니다.

백엔드: 평문/코드펜스/앞뒤 잡담/별칭/리스트/중첩/문자열 안 중괄호/깨진 JSON/모르는 키 ·
영어는 바이트 그대로이고 번역기를 호출조차 안 함 · 줄 수와 빈 줄 보존 · 캐시 적중 ·
토큰 유실 시 롤백 · 엔진 예외와 빈 응답 · `summary` 접두사 보존 · retention 마커 미변경 ·
`imd`/`prompt` 양쪽 JSON 입구 · REF2VA 는 분배 제외 · `enabled=false` 무동작 ·
설치/재설치/복원 · 인자가 바뀌면 설치 거부 · 대상 노드가 없으면 설치 거부 ·
**DaSiWa 의 실제 `build_prompt` 에 넣어 내장 영어가 그대로인지 확인**.

프론트: 서빙 깊이대로 import · 라벨 매칭 · 순서 폴백 · 둘 다 실패 시 백엔드 안내 ·
`onchange` 를 태워 `builder_state` 가 실제로 갱신되는지 · **배선이 죽었으면 되돌림** ·
되돌리기 · 기본값 `N/A` 가 기존 값을 안 덮음 · 채우기+번역 · JSON 아님 처리 ·
REF2VA 거부 · 한글 없으면 서버 호출 안 함 · 번역 실패 시 원본 유지 ·
메뉴 추가와 기존 핸들러 승계 · **두 노드 타입 모두 부착, Guide 노드는 제외** ·
원본에는 DaSiWa 훅 재호출 안 함(UI 중복 방지) · Modified 는 nodeCreated·loadedGraphNode 양쪽에서 빌려오고 comfyClass 복원 ·
DaSiWa 훅이 없어도 안 죽음 · **버튼이 node.widgets 를 안 건드림(회귀 3종)** ·
패널 재생성 시 버튼 복구 · 현재 3칸 → JSON 생성과 `music` 빈 값의 `N/A` 대체 ·
클립보드 실패 시 창 대체 · **복사 → 붙여넣기 왕복**.

## 브라우저 캐시

JS 를 고친 뒤에는 재시작만으로 부족할 수 있습니다. **Ctrl+F5** 하세요.
콘솔에 `[H3 ko2en] 준비됨 — MiniMaxH3Director + MiniMaxH3DirectorModified` 가 찍히면 최신본입니다.

## 한계

- 3칸 자동 분배는 **base 모드(T2VA/I2VA/FL2VA/L2VA)** 전용입니다. REF2VA 는 번역만 됩니다.
  REF2VA 6칸도 필요하면 `h3_json.py` 의 `ALIASES` 에 줄만 추가하면 됩니다.
- 링크로 꽂은 `prompt` 는 브라우저가 값을 모르므로 **우클릭 메뉴 대상이 아닙니다.**
  Run 할 때 백엔드가 처리합니다.
- 번역 결과는 워크플로우에 저장되지 않습니다. 저장되는 건 항상 내가 쓴 원문입니다.
