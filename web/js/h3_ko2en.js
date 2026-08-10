import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

/**
 * Right-click helpers for MiniMax H3 Director Modified.
 *
 * This file never imports from ComfyUI-DaSiWa-Nodes and never edits it. It reaches the
 * three prompt boxes through the DOM and writes them by dispatching a `change` event, so
 * the value lands via DaSiWa's own `onchange` handler and their builder_state bookkeeping
 * runs normally. We set a value; we do not maintain their state.
 *
 * Finding the boxes is the only fragile part, so it is a ladder:
 *   1. the label element in front of each textarea — the labels are the MiniMax format
 *      keys themselves, which cannot be renamed without changing the format;
 *   2. the position of the three textareas inside the prompt panel;
 *   3. give up loudly and point at the backend path, which needs no DOM at all.
 *
 * JSON parsing and translation both live in Python. Doing them here would mean a second
 * implementation to keep in sync and a CORS problem, for no gain.
 */

const ORIGINAL_NODE_TYPE = "MiniMaxH3Director";
const NODE_TYPE = "MiniMaxH3DirectorModified";
const NODE_TYPES = [ORIGINAL_NODE_TYPE, NODE_TYPE];
const DASIWA_EXTENSION = "DaSiWa.MiniMaxH3Director";
const LABELS = ["integrated_multimodal_description", "overall_soundscape", "non_diegetic_music"];
const FIELDS = ["imd", "soundscape", "music"];

// Ref2VA has its own panel: six sections instead of three, and they live under
// builder_state.ref rather than at the top level. DaSiWa renders these labels with a
// trailing colon; labelOf() strips it, so the same anchor works for both panels.
const REF_LABELS = ["subject_definitions", "summary", "retention_analysis",
    "detailed_description", "overall_soundscape", "non_diegetic_music"];
const REF_FIELDS = ["subject_definitions", "summary", "retention_analysis",
    "detailed_description", "soundscape", "music"];

/** Which panel is on screen, and where its values land in builder_state. */
function panelSpec(node) {
    if (modeOf(node) === "REF2VA") {
        return {
            ref: true, labels: REF_LABELS, fields: REF_FIELDS,
            route: "/h3_ko2en/parse_ref",
            read: (state) => (state && state.ref) || {},
            title: "Ref2VA 6섹션",
        };
    }
    return {
        ref: false, labels: LABELS, fields: FIELDS,
        route: "/h3_ko2en/parse",
        read: (state) => state || {},
        title: "3칸",
    };
}

// --------------------------------------------------------------------------- feedback

function toast(detail, severity = "info") {
    console.log("[H3 ko2en]", detail);
    if (app.extensionManager?.toast?.add) {
        app.extensionManager.toast.add({ severity, summary: "H3 ko2en", detail, life: 6000 });
        return;
    }
    const box = document.createElement("div");
    box.textContent = detail;
    const border = severity === "error" ? "#c0504d" : severity === "warn" ? "#c08a2e" : "#3d7ea6";
    box.style.cssText = `position:fixed;right:16px;bottom:16px;z-index:20000;max-width:420px;
        padding:10px 14px;background:#141a20;color:#e5eef4;border:1px solid ${border};
        border-radius:8px;font:13px/1.5 sans-serif;box-shadow:0 6px 24px #000a;white-space:pre-wrap`;
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 6000);
}

// --------------------------------------------------------------------------- locating

/**
 * Every element this node owns that could contain the prompt panel.
 *
 * Taking the first widget with an `.element` is wrong: `prompt` is a multiline STRING, so
 * ComfyUI gives it its own DOM widget, and it sits before DaSiWa's panel in `node.widgets`.
 * DaSiWa hides it, but hidden still means present, so the search must consider every
 * widget element rather than stopping at the first one.
 */
function candidateRoots(node) {
    const roots = [];
    const add = (element) => {
        if (element?.querySelectorAll && !roots.includes(element)) roots.push(element);
    };
    for (const widget of node.widgets ?? []) {
        add(widget.element ?? widget.inputEl ?? widget.domElement);
    }
    // DOM widgets share a per-node container. Only accepted when it actually holds the
    // panel, so this can never wander into a different node's fields.
    let parent = roots[0]?.parentElement;
    for (let depth = 0; depth < 3 && parent; depth += 1) {
        if (parent.querySelector?.(".ds-h3-prompt-panel")) {
            add(parent);
            break;
        }
        parent = parent.parentElement;
    }
    return roots;
}

function labelOf(textarea) {
    const previous = textarea.previousElementSibling;
    return (previous?.textContent ?? "").trim().replace(/:\s*$/, "").toLowerCase();
}

function findAreas(node, labels = LABELS) {
    const roots = candidateRoots(node);
    if (!roots.length) return { areas: null, reason: "노드의 DOM 패널을 찾지 못했습니다." };
    const scopeOf = (root) => root.querySelector(".ds-h3-prompt-panel") ?? root;

    // Ladder 1 across every root before falling back, so a root that only matches by
    // position never beats one that matches by label.
    for (const root of roots) {
        const byLabel = {};
        for (const textarea of scopeOf(root).querySelectorAll("textarea")) {
            const label = labelOf(textarea);
            if (labels.includes(label) && !byLabel[label]) byLabel[label] = textarea;
        }
        if (labels.every((label) => byLabel[label])) {
            return { areas: labels.map((label) => byLabel[label]), how: "라벨" };
        }
    }

    for (const root of roots) {
        const positional = [...scopeOf(root).querySelectorAll(".ds-h3-prompt")].filter(
            (element) => element.tagName === "TEXTAREA",
        );
        if (positional.length >= labels.length) {
            return { areas: positional.slice(0, labels.length), how: "순서" };
        }
    }

    return { areas: null, reason: `${labels.length}칸을 찾지 못했습니다.` };
}

function modeOf(node) {
    return node.widgets?.find((widget) => widget.name === "mode")?.value ?? "FL2VA";
}

function builderState(node) {
    const widget = node.widgets?.find((w) => w.name === "builder_state");
    try {
        return widget?.value ? JSON.parse(widget.value) : null;
    } catch {
        return null;
    }
}

// --------------------------------------------------------------------------- writing

function writeArea(textarea, value) {
    textarea.value = value ?? "";
    textarea.dispatchEvent(new Event("input", { bubbles: true }));
    textarea.dispatchEvent(new Event("change", { bubbles: true }));
}

/** Write `values` (index-aligned with `spec.fields`; undefined = leave alone) and verify. */
function applyValues(node, areas, values, label, spec = null) {
    const plan = spec ?? panelSpec(node);
    const fields = plan.fields;
    node.__h3Undo = areas.map((area) => area.value);
    node.__h3UndoLabel = label;

    const written = [];
    areas.forEach((area, index) => {
        if (values[index] === undefined) return;
        writeArea(area, values[index]);
        written.push(fields[index]);
    });
    if (!written.length) return { ok: true, written };

    const state = plan.read(builderState(node));
    if (state) {
        const mismatched = written.filter(
            (field) => (state[field] ?? "") !== (values[fields.indexOf(field)] ?? ""),
        );
        if (mismatched.length) {
            areas.forEach((area, index) => writeArea(area, node.__h3Undo[index]));
            node.__h3Undo = null;
            return {
                ok: false,
                reason: `칸에 썼지만 builder_state 에 반영되지 않았습니다 (${mismatched.join(", ")}). `
                    + "DaSiWa 쪽 배선이 바뀐 것 같아 되돌렸습니다.",
            };
        }
    }
    app.graph?.setDirtyCanvas?.(true, true);
    return { ok: true, written };
}

function undoFill(node) {
    const { areas } = findAreas(node, panelSpec(node).labels);
    // 스냅샷은 찍을 때의 칸 수를 따른다. 그 사이 모드가 바뀌었으면 되돌리지 않는다.
    if (!areas || !node.__h3Undo || areas.length !== node.__h3Undo.length) {
        toast("되돌릴 내용이 없습니다.", "warn");
        return;
    }
    areas.forEach((area, index) => writeArea(area, node.__h3Undo[index]));
    node.__h3Undo = null;
    app.graph?.setDirtyCanvas?.(true, true);
    toast("되돌렸습니다.");
}

const FALLBACK_HINT =
    "우클릭 채우기를 쓸 수 없습니다. integrated_multimodal_description 칸에 JSON 을 "
    + "그대로 붙여넣고 Run 하시면 서버가 3칸으로 나눠서 처리합니다.";

// --------------------------------------------------------------------------- server

async function callApi(path, body) {
    const response = await api.fetchApi(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
    if (!response.ok) throw new Error(`${path} -> HTTP ${response.status}`);
    return response.json();
}

async function translateTexts(texts) {
    const result = await callApi("/h3_ko2en/translate", { texts });
    if (!result.ok) throw new Error(result.error || "translate failed");
    return result.texts;
}

// --------------------------------------------------------------------------- dialog

/** Shared overlay. `actions` render left to right, so the primary one goes last. */
function openModal({ title, hint, placeholder = "", value = "", readOnly = false, actions = [] }) {
    const overlay = document.createElement("div");
    overlay.style.cssText = `position:fixed;inset:0;z-index:19000;display:flex;align-items:center;
        justify-content:center;background:rgba(8,10,14,.7)`;
    const panel = document.createElement("div");
    panel.style.cssText = `width:min(720px,92vw);display:flex;flex-direction:column;gap:10px;
        padding:14px;background:#111820;color:#dbe7f0;border:1px solid #40515e;border-radius:10px;
        font:13px/1.5 sans-serif;box-shadow:0 8px 32px #000`;
    panel.innerHTML = `<div style="font-weight:600">${title}</div>`
        + `<div style="color:#8fa3b0">${hint}</div>`;

    const input = document.createElement("textarea");
    input.placeholder = placeholder;
    input.value = value;
    input.readOnly = readOnly;
    input.style.cssText = `width:100%;min-height:260px;resize:vertical;background:#090d11;
        color:#e5eef4;border:1px solid #34424e;border-radius:6px;padding:8px;
        font:12px/1.5 ui-monospace,Consolas,monospace`;
    panel.appendChild(input);

    const row = document.createElement("div");
    row.style.cssText = "display:flex;justify-content:flex-end;gap:8px";
    const close = () => overlay.remove();
    const buttons = [];
    for (const action of actions) {
        const button = document.createElement("button");
        button.textContent = action.label;
        button.style.cssText = `padding:6px 14px;border-radius:6px;border:1px solid #40515e;
            background:${action.primary ? "#2b5d7d" : "#1b242c"};color:#dbe7f0;cursor:pointer`;
        button.onclick = () => action.onClick?.({ input, button, close });
        row.appendChild(button);
        buttons.push(button);
    }
    panel.appendChild(row);
    overlay.appendChild(panel);
    document.body.appendChild(overlay);
    input.focus();
    overlay.onclick = (event) => {
        if (event.target === overlay) close();
    };
    return { overlay, input, buttons, close };
}

// --------------------------------------------------------------------------- copy out

/** Rebuild the JSON from whatever the three boxes currently hold. */
function buildJson(node) {
    const spec = panelSpec(node);
    const located = findAreas(node, spec.labels);
    if (!located.areas) return { ok: false, reason: located.reason };
    const payload = {};
    spec.labels.forEach((label, index) => {
        let value = String(located.areas[index].value ?? "");
        if (label === "non_diegetic_music" && !value.trim()) value = "N/A";
        payload[label] = value;
    });
    return { ok: true, text: JSON.stringify(payload, null, 2) };
}

async function copyJson(node) {
    const built = buildJson(node);
    if (!built.ok) {
        toast(`${built.reason}\n복사할 3칸을 찾지 못했습니다.`, "error");
        return;
    }
    try {
        await navigator.clipboard.writeText(built.text);
        toast(`현재 3칸을 JSON 으로 복사했습니다 (${built.text.length}자).`);
    } catch (error) {
        // Clipboard needs a secure context and user permission; show it instead of failing.
        console.warn("[H3 ko2en] 클립보드 쓰기 실패, 창으로 대체합니다.", error);
        const modal = openModal({
            title: "JSON 복사",
            hint: "클립보드에 직접 쓰지 못했습니다. 아래 내용을 Ctrl+A → Ctrl+C 하세요.",
            value: built.text,
            readOnly: true,
            actions: [{ label: "닫기", primary: true, onClick: ({ close }) => close() }],
        });
        modal.input.select?.();
    }
}

// --------------------------------------------------------------------------- paste in

function openJsonDialog(node, translate) {
    const spec = panelSpec(node);
    const modal = openModal({
        title: `붙여넣기 — ${spec.title}${translate ? " + 영어 번역" : ""}`,
        hint: spec.labels.join(" / ")
            + " 칸을 채웁니다. 채운 뒤 칸에서 직접 수정하시면 됩니다.",
        placeholder: '{\n  "integrated_multimodal_description": "[Shot 1] ...",\n'
            + '  "overall_soundscape": "...",\n  "non_diegetic_music": "N/A"\n}',
        actions: [
            { label: "취소", onClick: ({ close }) => close() },
            { label: translate ? "채우고 번역" : "채우기", primary: true },
        ],
    });
    const { input, close } = modal;
    const confirm = modal.buttons[modal.buttons.length - 1];

    confirm.onclick = async () => {
        confirm.disabled = true;
        confirm.textContent = "처리 중...";
        try {
            const parsed = await callApi(spec.route, { text: input.value });
            for (const warning of parsed.warnings ?? []) toast(warning, "warn");
            if (!parsed.ok) {
                toast(`${spec.title} 에 해당하는 항목을 찾지 못했습니다.`
                    + "\n가이드 문서를 읽지 않고 만든 산문일 수 있습니다.", "error");
                return;
            }

            const found = new Set(parsed.found ?? []);
            const defaulted = new Set(parsed.defaulted ?? []);
            const located = findAreas(node, spec.labels);
            if (!located.areas) {
                toast(`${located.reason}\n${FALLBACK_HINT}`, "error");
                return;
            }

            // A defaulted value must not wipe something the user already typed.
            const values = spec.fields.map((field, index) => {
                if (found.has(field)) return parsed.fields[field] ?? "";
                if (defaulted.has(field) && !located.areas[index].value.trim()) {
                    return parsed.fields[field] ?? "";
                }
                return undefined;
            });

            let translated = 0;
            if (translate) {
                const indices = values.map((v, i) => (v === undefined ? -1 : i)).filter((i) => i >= 0);
                const results = await translateTexts(indices.map((i) => values[i]));
                indices.forEach((target, position) => {
                    if (results[position] !== values[target]) translated += 1;
                    values[target] = results[position];
                });
            }

            const applied = applyValues(node, located.areas, values, "붙여넣기", spec);
            if (!applied.ok) {
                toast(`${applied.reason}\n${FALLBACK_HINT}`, "error");
                return;
            }
            close();
            if (!applied.written.length) {
                toast("이미 같은 내용이라 바뀐 칸이 없습니다.", "warn");
                return;
            }
            toast(`${applied.written.join(", ")} 채웠습니다 (${located.how} 기준`
                + `${translate ? `, ${translated}칸 번역` : ""}).`);
        } catch (error) {
            toast(`실패: ${error.message}`, "error");
        } finally {
            confirm.disabled = false;
            confirm.textContent = translate ? "채우고 번역" : "채우기";
        }
    };
}

async function translateInPlace(node) {
    const spec = panelSpec(node);
    const located = findAreas(node, spec.labels);
    if (!located.areas) {
        toast(`${located.reason}\n한글 그대로 Run 하셔도 서버가 번역합니다.`, "error");
        return;
    }
    const current = located.areas.map((area) => area.value);
    if (!current.some((text) => /[가-힣]/.test(text))) {
        toast("번역할 한글이 없습니다.");
        return;
    }
    try {
        const results = await translateTexts(current);
        const values = results.map((text, index) => (text === current[index] ? undefined : text));
        const applied = applyValues(node, located.areas, values, "번역", spec);
        if (!applied.ok) {
            toast(applied.reason, "error");
            return;
        }
        toast(applied.written.length ? `${applied.written.join(", ")} 번역했습니다.` : "바뀐 칸이 없습니다.");
    } catch (error) {
        toast(`번역 실패: ${error.message}`, "error");
    }
}

// --------------------------------------------------------------------------- button

/**
 * A DOM button inside DaSiWa's panel. It must NOT be a litegraph widget.
 *
 * `node.addWidget("button", ...)` was tried and corrupted saved workflows. ComfyUI writes
 * widgets_values by walking node.widgets, and restores it by index. The button was added
 * from nodeCreated (after configure) but was present at save time, so every save wrote one
 * extra leading entry and every load shifted every widget one slot: duration read the
 * mode string and went NaN, ref_image_size read the duration number, and timeline_data
 * read "match" — which is not JSON, so DaSiWa reset the timeline and the attached images
 * were lost. `widget.serialize = false` did not prevent it.
 *
 * A DOM element cannot participate in serialization at all, which is the whole point.
 */
const BAR_CLASS = "h3-ko2en-bar";

function panelOf(node) {
    for (const root of candidateRoots(node)) {
        const panel = root.querySelector(".ds-h3-prompt-panel");
        if (panel) return panel;
    }
    return null;
}

function barButton(label, background, onClick) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.style.cssText = `flex:1;padding:6px 10px;border-radius:6px;border:1px solid #40515e;
        background:${background};color:#e5eef4;cursor:pointer;font:600 12px/1.4 sans-serif`;
    button.onclick = (event) => {
        event.preventDefault?.();
        event.stopPropagation?.();
        onClick();
    };
    return button;
}

function ensureButton(node) {
    const panel = panelOf(node);
    if (!panel || panel.querySelector(`.${BAR_CLASS}`)) return;
    const bar = document.createElement("div");
    bar.className = BAR_CLASS;
    bar.style.cssText = "display:flex;gap:6px;margin:0 0 6px";
    bar.appendChild(barButton("📥 JSON 붙여넣기", "#2b5d7d", () => openJsonDialog(node, false)));
    bar.appendChild(barButton("📋 JSON 복사", "#3a4a56", () => copyJson(node)));
    panel.insertBefore(bar, panel.firstChild);
    node.__h3Button = bar;
}

/** DaSiWa rebuilds the panel on mode changes, which drops the button; put it back. */
function addPasteButton(node) {
    ensureButton(node);
    if (node.__h3Observer || typeof MutationObserver === "undefined") return;
    const root = candidateRoots(node).find((element) =>
        element.querySelector(".ds-h3-prompt-panel"));
    if (!root) return;
    const observer = new MutationObserver(() => ensureButton(node));
    observer.observe(root, { childList: true, subtree: true });
    node.__h3Observer = observer;

    const onRemoved = node.onRemoved;
    node.onRemoved = function (...args) {
        observer.disconnect();
        node.__h3Observer = null;
        return onRemoved?.apply(this, args);
    };
}

// --------------------------------------------------------------------------- register

/** Reuse DaSiWa's current UI installer without copying or editing its source. */
function runDaSiWaHook(hook, node) {
    const extension = app.extensions?.find((item) => item.name === DASIWA_EXTENSION);
    const callback = extension?.[hook];
    if (typeof callback !== "function") {
        console.warn(`[H3 ko2en] ${DASIWA_EXTENSION}.${hook} 를 찾지 못했습니다.`);
        return false;
    }
    const actualClass = node.comfyClass;
    try {
        // DaSiWa deliberately accepts only its original class name. Temporarily present
        // that identity while its own hook builds/restores the UI, then put ours back.
        node.comfyClass = ORIGINAL_NODE_TYPE;
        callback.call(extension, node);
        return true;
    } finally {
        node.comfyClass = actualClass;
    }
}

/**
 * Attach to both the original node and the Modified subclass.
 *
 * The buttons and the menu are pure UI over the three prompt boxes, so they are useful on
 * either node. What differs is the backend: only the Modified node runs the Korean and
 * JSON preprocessing at queue time. On the original node these are manual tools.
 */
function attach(node, hook) {
    const type = node.comfyClass ?? node.type;
    if (!NODE_TYPES.includes(type)) return;
    // Only the subclass needs the UI borrowed; DaSiWa builds it for its own class already,
    // and running their installer twice would stack a second panel on the node.
    if (type === NODE_TYPE) runDaSiWaHook(hook, node);
    setTimeout(() => addPasteButton(node), 0);
}

app.registerExtension({
    name: "zz.h3.ko2en",
    nodeCreated(node) {
        attach(node, "nodeCreated");
    },
    loadedGraphNode(node) {
        attach(node, "loadedGraphNode");
    },
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (!NODE_TYPES.includes(nodeData?.name)) return;
        const original = nodeType.prototype.getExtraMenuOptions;
        nodeType.prototype.getExtraMenuOptions = function (canvas, options) {
            const result = original?.apply(this, arguments);
            const node = this;
            options.push(
                null,
                { content: "📥 JSON → 3칸 채우기", callback: () => openJsonDialog(node, false) },
                { content: "📥 JSON → 3칸 채우기 + 영어 번역", callback: () => openJsonDialog(node, true) },
                { content: "📋 현재 3칸 → JSON 복사", callback: () => copyJson(node) },
                { content: "🌐 3칸 한글 → 영어 번역", callback: () => translateInPlace(node) },
            );
            if (node.__h3Undo) {
                options.push({
                    content: `↩ 방금 ${node.__h3UndoLabel ?? "변경"} 되돌리기`,
                    callback: () => undoFill(node),
                });
            }
            return result;
        };
    },
});

console.log(`[H3 ko2en] 준비됨 — ${NODE_TYPES.join(" + ")}`);

// Exported for .tests/test_h3_ko2en.mjs. Unused by the browser.
export { findAreas, applyValues, undoFill, openJsonDialog, translateInPlace, writeArea,
    addPasteButton, buildJson, copyJson, runDaSiWaHook };
