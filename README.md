# ComfyUI H3 Director Modified — ko2en

Write MiniMax H3 prompts in Korean. Paste an LLM's answer in one go. Reuse the
reference images you already attached.

This adds **one extra node**, `MiniMax H3 Director Modified`, next to the original from
[ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes). The
original node is left exactly as it is.

| | |
|---|---|
| **Korean in, English out** | Only the fields you wrote are translated, at queue time. Text inside `"double quotes"` is never translated, so dialogue and on-screen text survive verbatim. |
| **Paste a whole prompt** | JSON *or* MiniMax's plain `field: value` layout. Base modes fill 3 fields, Ref2VA fills 6. |
| **`stitched_images` output** | Timeline images joined into one picture with a mid-grey separator, ready for a vision LLM. No attaching them twice. |

## Requirements

- [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) —
  **required.** This pack subclasses its node at runtime and borrows its UI. It
  contains none of that project's code and does nothing on its own.
- `deep-translator` — optional. Without it translation is skipped and everything
  else still works.
  ```
  python_embeded\python.exe -m pip install deep-translator
  ```

## Install

```
cd ComfyUI/custom_nodes
git clone https://github.com/ssain3d-lgtm/comfyui-h3-director-modified-ko2en
```

Restart ComfyUI, then hard-refresh the browser (Ctrl+F5).

The folder must sort **after** `ComfyUI-DaSiWa-Nodes`, since that pack registers the
base class first. The default lowercase name already does. If the console reports the
target node was not found, rename the folder with a `zz-` prefix.

To remove it, delete the folder and restart — the original node is untouched. One
cache file, `user/default/h3_ko2en_cache.json`, is left behind and can be deleted too.
To disable temporarily, set `"enabled": false` in `config.json`; no restart needed.

## Buttons

Two buttons sit at the top of the prompt panel.

```
┌──────────────────────────────────────────────┐
│  📥 Paste JSON         │  📋 Copy JSON       │
├──────────────────────────────────────────────┤
│  integrated_multimodal_description           │
```

- **Paste** — a window opens; paste and the fields fill. Edit them in place afterwards.
- **Copy** — turns the current fields into JSON on the clipboard. Useful for feeding
  a hand-edited prompt back to an LLM or moving it to another workflow. If clipboard
  permission is refused, the text is shown in a window instead.

The same actions are on the right-click menu, plus:

| Menu | |
|---|---|
| 📥 Paste JSON + translate | fill and translate in one step |
| 🌐 Translate fields to English | check the English before you Run |
| ↩ Undo last change | shown only when there is something to undo |

You do not have to use any of them. **Writing Korean and pressing Run** translates,
and **pasting JSON into the first field and pressing Run** distributes it. An LLM
node wired into the hidden `prompt` input reaches the same parser.

The buttons are **DOM elements, not litegraph widgets** — see "Why a DOM button"
below.

## Both paste formats

```json
{"integrated_multimodal_description": "...", "overall_soundscape": "...", ...}
```
```
integrated_multimodal_description: ...
overall_soundscape: ...
non_diegetic_music: ...
```

The second is MiniMax's official plain layout. It matters because an LLM told to read
a skill document reproduces **that document's format**, not JSON. Supporting both
means the skill document never has to be rewritten for this pipeline.

Ref2VA is recognised too, with its six sections — `subject_definitions`, `summary`,
`retention_analysis`, `detailed_description`, `overall_soundscape`,
`non_diegetic_music` — which land under `builder_state.ref`. The panel on screen
decides which set is used, so nothing has to be selected by hand.

**Alignment sentences are stripped automatically.**

```
For the target video, at 0.00 seconds into the target video, <Picture 1> ...
How the reference pictures align with the target video — Picture 1 ...
```

The node generates these itself from mode and duration
(`helper_minimax_h3_prompt_builder.py`). An LLM that writes them too would have them
appear twice, so they are removed whether they arrive inside a JSON value or at the
top of plain text.

Prose that is not either format is left alone — that is an ordinary prompt, and
silently splitting it would be worse than doing nothing.

## How the built-in English is left alone

**A line without a single Hangul character is never sent to the translator.** That is
what keeps the node's generated English byte-identical.

| Translated (what you wrote) | Never touched (what the node writes) |
|---|---|
| `imd`, `soundscape`, `music` | field labels such as `integrated_multimodal_description:` |
| `subject_definitions`, `summary_text` | FL2VA/I2VA/L2VA alignment sentences |
| `retention_analysis`, `style_line`, `detail` | TASK_TYPES such as `reference generation` |
| `retention[]` label · context · note | markers such as `fully_preserved` |
| the `prompt` widget, `prompt_blocks[].text` | `[Shot N]`, `<Picture N>`, `00:04.500`, `N/A` |

**Text in double quotes is never translated.** Dialogue and on-screen text live there.
Translating `says: "여기서 기다려."` produces a video speaking English. Quoted spans are
swapped for an `@@N@@` sentinel, translated around, and restored; if a sentinel goes
missing the line keeps its original. When every Hangul character sits inside quotes,
the translator is not called at all.

Three more details matter:

- **Translation is line-wise.** `subject_definitions` and `retention_analysis` are
  parsed by splitting on newlines, so line count and blank lines have to survive.
- **The `summary` field's `[...]` prefix is split off.** In
  `[reference generation + video editing] a woman walks down an alley`, the bracketed
  part is a closed enum and is not trusted to a round trip.
- **Structural tokens are counted before and after.** In practice Google preserves
  `[Shot 1]`, `<Subject 1>`, `fully_preserved` and `00:04.500`, but "in practice" is
  not a guarantee — if one disappears the line reverts to the original and warns.

## Stitched images

The timeline images, joined into one picture on the `stitched_images` output.

- Order is `first → last` for base modes, `ref_image_1 → 2 → … → 10` for Ref2VA.
- Heights are matched to the **tallest** image, so nothing is lost to downscaling.
- A **mid-grey (0.5) separator** goes between panels, never around the outside. That
  exact value is what `ImagePadForOutpaint` fills with, and it reads against both
  bright backgrounds and dark clothing. `ImageStitch`'s `spacing_color` has no grey.
- Separator thickness scales with height — 8px at 1024, floor 4, ceiling 16. A fixed
  pixel count vanishes on large images, and vision models downscale before looking.
- **Four or more images fold into a near-square grid** (4 → 2×2, 6 → 3×2, 9 → 3×3). A
  single row of nine leaves each panel one-ninth as tall once the model downscales it.
  A short last row is padded with the same grey.
- With no images, a 64×64 black frame is returned and the reason logged — a ComfyUI
  output cannot be left empty.

Override in `config.json`: `"stitch_layout"` is `auto` | `row` | `grid`, and
`"stitch_columns"` forces a column count. `H3_STITCH_LAYOUT` and `H3_STITCH_COLUMNS`
do the same from the environment.

No widget was added for this. The node's `widgets_values` already carries a spare
entry, and ComfyUI restores widgets by position — an extra widget would shift
everything after it.

## Surviving upstream updates

Nothing inside ComfyUI-DaSiWa-Nodes is created or edited, so `git pull` there cannot
undo any of this. The node is a **runtime subclass**:

```
ComfyUI-DaSiWa-Nodes registers the original class
    → this pack registers the subclass MiniMaxH3DirectorModified
    → the original is untouched; preprocessing applies only to Modified
```

Arguments are bound with `inspect.signature` rather than a copied parameter list, so
an upstream change that adds or reorders arguments still works. The four names
actually read — `mode`, `prompt`, `timeline_data`, `builder_state` — are checked at
install time, and if one is missing **the patch declines to install and says so**. The
node then behaves exactly as shipped.

On boot:

```
[H3 ko2en] node registered=OK · routes=OK · engine=deep-translator · enabled=on
[H3 ko2en] output 'stitched_images' added (after the original 8).
```

### Borrowing the upstream UI

DaSiWa's extension only builds its panel for `node.comfyClass === "MiniMaxH3Director"`,
so a subclass would otherwise render as raw widgets. Rather than copying or editing
their source, this pack **calls their registered extension's `nodeCreated` /
`loadedGraphNode`**, presenting the original class name for the duration of the call
and restoring it immediately. That name check happens only at the entry point; the
installer never reads `comfyClass` again.

The original node is deliberately **not** borrowed this way — DaSiWa already builds
its UI, and running the installer twice would stack a second panel on it.

If DaSiWa renames those entry points, the Modified node loses its UI, a warning is
printed, and **the original node plus the manual menu keeps working.**

### Known fragility

`stitched_images` is currently output index 8. If the upstream node gains an output,
it moves to 9 and a saved link to it may break. Reconnect it if that happens.

### Finding the three (or six) fields

| | Method | Breaks when |
|---|---|---|
| 1st | label text in front of each textarea | the format keys change (i.e. MiniMax changes) |
| 2nd | textarea order inside the prompt panel | the field order changes |
| 3rd | **backend parser** — paste into the field and Run | never |

Labels such as `integrated_multimodal_description` are MiniMax H3 format keys and
cannot be renamed without changing the format, which is why they are the anchor
rather than a CSS class.

Values are written by dispatching a `change` event so DaSiWa's own `onchange` runs and
its `builderState` bookkeeping happens normally. Afterwards the `builder_state` widget
is checked to confirm the value actually landed; if it did not, the write is rolled
back and reported.

## One parser, in Python

A second parser in JavaScript would drift from the first. The browser asks the server.

```
web/js/h3_ko2en.js ──POST /h3_ko2en/parse─────▶ h3_json.py
                   ──POST /h3_ko2en/parse_ref─▶ h3_json.py  (Ref2VA)
                   ──POST /h3_ko2en/translate─▶ ko2en.py
                                                    ▲
                        patch.py at queue time ─────┘   same functions, same cache
```

This also removes the CORS problem of calling a translation service from the browser.

## Why a DOM button — a widget corrupted a workflow

The first version used `node.addWidget("button", ...)`. It damaged a real workflow, and
the reason is worth recording.

```
configure (load)   → 8 widgets   ← the button is added later, from nodeCreated
serialize (save)   → 9 widgets   ← the button writes one extra leading value
```

`widgets_values` is restored **by position**, so every save shifted everything by one.
A single tab switch produced:

| Widget | Value it received | Symptom |
|---|---|---|
| `duration` | `'I2VA'` (the mode string) | **NaN** |
| `ref_image_size` | `10` (the duration) | **10** |
| `timeline_data` | `'match'` | not JSON → DaSiWa reset the timeline → **attached images lost** |
| `builder_state` | an unrelated string | **prompt lost** |

`widget.serialize = false` did not prevent it. **A DOM element cannot participate in
serialization at all**, which is the whole point. Three regression tests guard this:
`node.widgets untouched`, `widget name order unchanged`, `addWidget never called`.

DaSiWa rebuilds the panel on mode changes, which drops the buttons, so a
`MutationObserver` puts them back. If the panel is not found the code stays quiet and
the right-click menu still works.

## Failure is always open

A network error, a timeout, a missing `deep-translator`, a parse failure — all of them
pass the original text through and warn. A dead translator must never cost a queued
job.

## Cache

`user/default/h3_ko2en_cache.json` holds `sha1(korean) → english`. Re-rolling the same
prompt with a different seed costs no calls, and from the second time it works offline.

> ComfyUI skips execution when a node's inputs are unchanged. The inputs are the
> **original Korean**, so editing only `config.json` and pressing Run can return the
> cached result. Change a character in any field and change it back to force a re-run.

## Verification

```
python_embeded\python.exe custom_nodes\<this folder>\.tests\test_h3_ko2en.py   # 115 pass
node custom_nodes\<this folder>\.tests\test_h3_ko2en.mjs                       # 110 pass
```

No network required.

**Backend** — plain text, code fences, surrounding chatter, aliases, lists, nesting,
braces inside strings, broken JSON, unknown keys · English passes through byte-for-byte
without calling the translator · line count and blank lines preserved · cache hits ·
rollback on token loss · engine exceptions and empty replies · `summary` prefix kept ·
retention markers unchanged · quoted dialogue kept verbatim, sentinel loss falls back ·
Ref2VA six sections in both formats, base text not mistaken for Ref2VA, guide-less
prose rejected · JSON entry through both `imd` and `prompt` · `enabled=false` does
nothing · install, reinstall, restore · refuses to install when arguments change or
the target node is absent · **fed through DaSiWa's real `build_prompt` to confirm the
built-in English is unchanged**.

**Frontend** — imports at the served depth · label match · order fallback · backend
hint when both fail · `builder_state` really updates via `onchange` · **rolls back if
the wiring is dead** · undo · an `N/A` default does not overwrite an existing value ·
fill + translate · non-JSON handling · Ref2VA six-field panel · no server call when
there is no Korean · original kept on translation failure · menu attaches to both node
types and not to the Guide node · **buttons never touch `node.widgets`** · buttons
restored after a panel rebuild · copy → paste round trip · clipboard failure falls
back to a window.

**Stitching** — empty, single, batch · order · height matching · grey separator value
and thickness · none on the outside · grid folding and last-row padding · config and
environment overrides · values stay in 0–1.

## Browser cache

After updating, a restart may not be enough — **hard-refresh with Ctrl+F5**.

## Limits

- Three-field distribution is for base modes (T2VA/I2VA/FL2VA/L2VA); Ref2VA uses its
  own six.
- A `prompt` input driven by a link is invisible to the browser, so it is not a target
  for the menu. The backend handles it at queue time.
- Translations are never saved into the workflow. What is saved is always what you
  wrote.

## Attribution

MiniMax H3 Director and its prompt builder are by
[darksidewalker](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) (GPL-3.0).
This pack is an overlay that requires it, not a fork or a copy.

## License

GPL-3.0, matching ComfyUI-DaSiWa-Nodes. This pack subclasses that project's node class
and calls its JS extension at runtime, so it is licensed the same way rather than
leaving the question open.
