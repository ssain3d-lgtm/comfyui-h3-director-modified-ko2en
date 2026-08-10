/**
 * Frontend tests. No browser, no ComfyUI, no network.
 *
 *   node custom_nodes/zz-h3-ko2en/.tests/test_h3_ko2en.mjs
 *
 * The harness rebuilds the DOM shape DaSiWa's `createBuilderField` produces — a label div
 * followed by a textarea whose `onchange` writes into builder_state — because that shape,
 * not their source, is what this pack depends on. If a future version stops firing
 * `onchange`, test "죽은 배선이면 되돌린다" is the one that goes red.
 *
 * The module is imported from a scratch tree laid out at the same depth ComfyUI serves it,
 * so the `../../scripts/app.js` specifier is exercised for real rather than stubbed away.
 */
import assert from "node:assert";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const PACK = path.dirname(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")));
const results = [];

function check(name, condition, detail = "") {
    results.push([Boolean(condition), name, condition ? "" : detail]);
}

function eq(name, actual, expected) {
    const ok = JSON.stringify(actual) === JSON.stringify(expected);
    check(name, ok, `기대=${JSON.stringify(expected)} 실제=${JSON.stringify(actual)}`);
}

// --------------------------------------------------------------------------- fake DOM

class El {
    constructor(tag) {
        this.tagName = String(tag).toUpperCase();
        this.children = [];
        this.parentNode = null;
        this.className = "";
        this.style = { cssText: "" };
        this.value = "";
        this.placeholder = "";
        this.disabled = false;
        this._text = "";
    }
    appendChild(child) { child.parentNode = this; this.children.push(child); return child; }
    append(...nodes) { nodes.forEach((n) => this.appendChild(n)); }
    insertBefore(child, reference) {
        child.parentNode = this;
        const index = reference ? this.children.indexOf(reference) : -1;
        if (index < 0) this.children.push(child);
        else this.children.splice(index, 0, child);
        observers.forEach((o) => { if (o.root === this || o.root._all().includes(this)) o.fire(); });
        return child;
    }
    get firstChild() { return this.children[0] ?? null; }
    remove() {
        if (this.parentNode) {
            this.parentNode.children = this.parentNode.children.filter((c) => c !== this);
        }
        this.parentNode = null;
    }
    get previousElementSibling() {
        const siblings = this.parentNode?.children ?? [];
        const index = siblings.indexOf(this);
        return index > 0 ? siblings[index - 1] : null;
    }
    get parentElement() { return this.parentNode; }
    set textContent(value) { this._text = String(value); this.children = []; }
    get textContent() {
        return this._text || this.children.map((c) => c.textContent).join("");
    }
    set innerHTML(value) { this._text = String(value).replace(/<[^>]*>/g, " "); }
    _all() {
        return this.children.flatMap((child) => [child, ...child._all()]);
    }
    _matches(selector) {
        return selector.startsWith(".")
            ? this.className.split(/\s+/).includes(selector.slice(1))
            : this.tagName === selector.toUpperCase();
    }
    querySelectorAll(selector) { return this._all().filter((e) => e._matches(selector)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
    dispatchEvent(event) {
        const handler = this["on" + event.type];
        if (typeof handler === "function") handler({ target: this, type: event.type });
        return true;
    }
    addEventListener() {}
    focus() {}
}

const observers = [];
// Node 24 defines `navigator` as a getter-only global, so plain assignment throws.
function setNavigator(value) {
    Object.defineProperty(globalThis, "navigator", { value, configurable: true, writable: true });
}
globalThis.Event = class { constructor(type) { this.type = type; } };
globalThis.document = { createElement: (tag) => new El(tag), body: new El("body") };
globalThis.MutationObserver = class {
    constructor(callback) { this.callback = callback; this.root = null; }
    observe(root) { this.root = root; observers.push(this); }
    disconnect() { const i = observers.indexOf(this); if (i >= 0) observers.splice(i, 1); }
    fire() { if (!this._busy) { this._busy = true; try { this.callback([]); } finally { this._busy = false; } } }
};

// --------------------------------------------------------------------------- fake ComfyUI

const toasts = [];
const registered = {};
let apiHandler = null;

const harness = fs.mkdtempSync(path.join(os.tmpdir(), "h3ko2en-"));
fs.mkdirSync(path.join(harness, "scripts"), { recursive: true });
fs.mkdirSync(path.join(harness, "extensions", "zz-h3-ko2en"), { recursive: true });
fs.writeFileSync(path.join(harness, "scripts", "app.js"), `
export const app = {
    graph: { setDirtyCanvas() {} },
    extensionManager: { toast: { add: (t) => globalThis.__toasts.push(t) } },
    extensions: [{
        name: "DaSiWa.MiniMaxH3Director",
        nodeCreated(node) {
            if (node.comfyClass === "MiniMaxH3Director") node.__dasiwaCreated = true;
        },
        loadedGraphNode(node) {
            if (node.comfyClass === "MiniMaxH3Director") node.__dasiwaLoaded = true;
        },
    }],
    registerExtension: (definition) => { globalThis.__registered.def = definition; },
};`);
fs.writeFileSync(path.join(harness, "scripts", "api.js"), `
export const api = {
    fetchApi: (p, o) => globalThis.__apiHandler(p, o),
};`);
fs.copyFileSync(path.join(PACK, "web", "js", "h3_ko2en.js"),
    path.join(harness, "extensions", "zz-h3-ko2en", "h3_ko2en.js"));

globalThis.__toasts = toasts;
globalThis.__registered = registered;
globalThis.__apiHandler = (p, o) => apiHandler(p, o);

const mod = await import(pathToFileURL(
    path.join(harness, "extensions", "zz-h3-ko2en", "h3_ko2en.js")).href);

check("서빙 깊이대로 import 성공 (../../scripts/app.js)", typeof mod.findAreas === "function");
check("확장이 등록됨", registered.def?.name === "zz.h3.ko2en");

// Same module URL, so this is the very object the product code sees.
const { app: fakeApp } = await import(pathToFileURL(path.join(harness, "scripts", "app.js")).href);
const dasiwaStub = fakeApp.extensions.find((e) => e.name === "DaSiWa.MiniMaxH3Director");
check("DaSiWa 스텁 확보", Boolean(dasiwaStub));

function respond(map) {
    apiHandler = async (route, options) => {
        const body = JSON.parse(options.body);
        const entry = map[route];
        const payload = typeof entry === "function" ? entry(body) : entry;
        if (payload === undefined) return { ok: false, status: 404, json: async () => ({}) };
        return { ok: true, status: 200, json: async () => payload };
    };
}

// --------------------------------------------------------------------------- fake node

function makeNode({ labels = true, wired = true, mode = "FL2VA", values = ["", "", "N/A"] } = {}) {
    const state = { version: 1, mode, imd: values[0], soundscape: values[1], music: values[2] };
    const builderWidget = { name: "builder_state", value: JSON.stringify(state) };
    const modeWidget = { name: "mode", value: mode };

    const root = new El("div");
    root.className = "ds-h3-root";
    const panel = new El("div");
    panel.className = "ds-h3-prompt-panel";
    root.appendChild(panel);

    const keys = ["imd", "soundscape", "music"];
    const captions = ["integrated_multimodal_description", "overall_soundscape", "non_diegetic_music"];
    const areas = keys.map((key, index) => {
        const wrap = new El("div");
        wrap.className = "ds-h3-prompt-field";
        if (labels) {
            const label = new El("div");
            label.className = "ds-h3-small";
            label.textContent = captions[index];
            wrap.appendChild(label);
        }
        const area = new El("textarea");
        area.className = "ds-h3-prompt";
        area.value = values[index];
        if (wired) {
            // Mirrors DaSiWa: onChange -> builderState[key] = val -> emit()
            area.onchange = (event) => {
                state[key] = event.target.value;
                builderWidget.value = JSON.stringify(state);
            };
        }
        wrap.appendChild(area);
        panel.appendChild(wrap);
        return area;
    });

    // Real widget order. `prompt` is a multiline STRING, so ComfyUI gives it its own DOM
    // widget that sits BEFORE DaSiWa's panel — DaSiWa hides it, but it is still there.
    // A harness without it hides the "first element wins" bug, which is how that bug
    // reached the user once already.
    const container = new El("div");
    container.className = "dom-widget-container";
    const promptElement = new El("div");
    promptElement.className = "comfy-multiline-input-wrapper";
    promptElement.appendChild(new El("textarea"));
    container.appendChild(promptElement);
    container.appendChild(root);

    const node = {
        comfyClass: "MiniMaxH3DirectorModified",
        widgets: [
            modeWidget,
            { name: "prompt", element: promptElement, hidden: true },
            builderWidget,
            { element: root },
        ],
        _state: state,
        _areas: areas,
        _panel: panel,
        _addWidgetCalls: 0,
        // Present so the test can prove the product code never calls it.
        addWidget(type, name, value, callback) {
            this._addWidgetCalls += 1;
            const widget = { type, name, value, callback };
            this.widgets.push(widget);
            return widget;
        },
        setDirtyCanvas() {},
    };
    return node;
}

// --------------------------------------------------------------------------- locating

{
    const node = makeNode();
    const found = mod.findAreas(node);
    eq("라벨로 3칸을 찾음", found.how, "라벨");
    eq("찾은 칸이 3개", found.areas?.length, 3);
    check("첫 칸이 imd", found.areas[0] === node._areas[0]);
    check("숨은 prompt DOM 위젯을 건너뜀 (회귀)",
        !found.areas.includes(node.widgets[1].element.children[0]));

    // Only the container holds the panel; every widget element must be tried.
    const panelLast = makeNode();
    panelLast.widgets = [
        { name: "prompt", element: panelLast.widgets[1].element },
        panelLast.widgets[0],
        panelLast.widgets[2],
        panelLast.widgets[3],
    ];
    eq("패널이 마지막 위젯이어도 찾음", mod.findAreas(panelLast).how, "라벨");

    const noLabels = makeNode({ labels: false });
    const fallback = mod.findAreas(noLabels);
    eq("라벨이 없으면 순서로 폴백", fallback.how, "순서");
    eq("순서 폴백도 3개", fallback.areas?.length, 3);

    const empty = { widgets: [{ name: "mode", value: "FL2VA" }] };
    eq("DOM 이 없으면 실패", mod.findAreas(empty).areas, null);
    check("실패 사유를 알려줌", Boolean(mod.findAreas(empty).reason));

    const bare = makeNode({ labels: false });
    bare._areas.forEach((area) => { area.className = "something-else"; });
    eq("라벨도 클래스도 없으면 실패", mod.findAreas(bare).areas, null);
}

// --------------------------------------------------------------------------- writing

{
    const node = makeNode();
    const { areas } = mod.findAreas(node);
    const applied = mod.applyValues(node, areas, ["A woman walks", "Rain", undefined], "테스트");
    check("쓰기 성공", applied.ok);
    eq("쓴 칸만 보고됨", applied.written, ["imd", "soundscape"]);
    eq("builder_state 에 반영됨", node._state.imd, "A woman walks");
    eq("undefined 칸은 안 건드림", node._state.music, "N/A");

    mod.undoFill(node);
    eq("되돌리면 원래 값", node._state.imd, "");
    check("되돌린 뒤 스냅샷 비움", !node.__h3Undo);
}

{
    const node = makeNode({ wired: false, values: ["원본", "", "N/A"] });
    const { areas } = mod.findAreas(node);
    const applied = mod.applyValues(node, areas, ["new text", undefined, undefined], "테스트");
    check("죽은 배선이면 실패로 보고", !applied.ok);
    check("죽은 배선이면 사유 설명", /builder_state/.test(applied.reason));
    eq("죽은 배선이면 되돌린다", areas[0].value, "원본");
    check("죽은 배선이면 스냅샷도 비움", !node.__h3Undo);
}

// --------------------------------------------------------------------------- dialog

async function runDialog(node, translate, text) {
    mod.openJsonDialog(node, translate);
    const overlay = document.body.children[document.body.children.length - 1];
    const input = overlay.querySelector("textarea");
    input.value = text;
    const buttons = overlay.querySelectorAll("button");
    await buttons[buttons.length - 1].onclick();
    return overlay;
}

{
    toasts.length = 0;
    respond({
        "/h3_ko2en/parse": () => ({
            ok: true,
            fields: { imd: "[Shot 1] 붉은 드레스", soundscape: "빗소리", music: "N/A" },
            found: ["imd", "soundscape"], defaulted: ["music"], warnings: [],
        }),
    });
    const node = makeNode();
    await runDialog(node, false, '{"imd":"..."}');
    eq("JSON 으로 imd 채움", node._state.imd, "[Shot 1] 붉은 드레스");
    eq("JSON 으로 soundscape 채움", node._state.soundscape, "빗소리");
    eq("비어 있던 music 은 기본값으로", node._state.music, "N/A");
    check("모달이 닫힘", document.body.children.length === 0);
}

{
    // The music default must not overwrite something the user already typed.
    respond({
        "/h3_ko2en/parse": () => ({
            ok: true, fields: { imd: "new", music: "N/A" },
            found: ["imd"], defaulted: ["music"], warnings: [],
        }),
    });
    const node = makeNode({ values: ["", "", "Calm piano"] });
    await runDialog(node, false, "{}");
    eq("이미 쓴 music 은 기본값이 덮지 않음", node._state.music, "Calm piano");
    eq("imd 는 채워짐", node._state.imd, "new");
}

{
    respond({
        "/h3_ko2en/parse": () => ({
            ok: true, fields: { imd: "붉은 드레스", soundscape: "빗소리", music: "N/A" },
            found: ["imd", "soundscape"], defaulted: [], warnings: [],
        }),
        "/h3_ko2en/translate": (body) => ({
            ok: true,
            texts: body.texts.map((t) => t.replace("붉은 드레스", "a red dress")
                .replace("빗소리", "rain")),
        }),
    });
    const node = makeNode();
    await runDialog(node, true, "{}");
    eq("채우면서 번역", node._state.imd, "a red dress");
    eq("사운드도 번역", node._state.soundscape, "rain");
}

{
    toasts.length = 0;
    respond({ "/h3_ko2en/parse": () => ({ ok: false, found: [], defaulted: [], warnings: [] }) });
    const node = makeNode();
    const overlay = await runDialog(node, false, "그냥 평문입니다");
    check("JSON 이 아니면 오류 토스트", toasts.some((t) => t.severity === "error"));
    check("JSON 이 아니면 모달 유지", document.body.children.includes(overlay));
    eq("JSON 이 아니면 칸은 그대로", node._state.imd, "");
    overlay.remove();
}

{
    toasts.length = 0;
    respond({ "/h3_ko2en/parse": () => ({ ok: true, fields: { imd: "x" }, found: ["imd"], defaulted: [], warnings: [] }) });
    const node = makeNode({ labels: false });
    node._areas.forEach((area) => { area.className = "renamed"; });
    const overlay = await runDialog(node, false, "{}");
    check("칸을 못 찾으면 백엔드 경로 안내",
        toasts.some((t) => /붙여넣고 Run/.test(t.detail)));
    overlay.remove();
}

{
    // REF2VA 는 더 이상 거부하지 않는다. 다만 base 3칸 패널만 있는 노드에서 REF2VA 를
    // 고르면 6칸을 못 찾으므로, 조용히 실패하지 말고 이유를 알려야 한다.
    toasts.length = 0;
    respond({ "/h3_ko2en/parse_ref": () => ({ ok: true, fields: { summary: "x" },
        found: ["summary"], defaulted: [], warnings: [] }) });
    const node = makeNode({ mode: "REF2VA" });
    const overlay = await runDialog(node, false, "summary: x");
    check("REF2VA 인데 6칸이 없으면 안내", toasts.some((t) => t.severity === "error"));
    check("칸 개수를 알려줌", toasts.some((t) => /6칸을 찾지 못했습니다/.test(t.detail)));
    overlay?.remove();
}

// --------------------------------------------------------------------------- in-place

{
    toasts.length = 0;
    respond({
        "/h3_ko2en/translate": (body) => ({
            ok: true, texts: body.texts.map((t) => t.replace("붉은 드레스", "a red dress")),
        }),
    });
    const node = makeNode({ values: ["[Shot 1] 붉은 드레스", "", "N/A"] });
    await mod.translateInPlace(node);
    eq("제자리 번역", node._state.imd, "[Shot 1] a red dress");
    eq("빈 칸은 그대로", node._state.soundscape, "");

    toasts.length = 0;
    const english = makeNode({ values: ["[Shot 1] a red dress", "", "N/A"] });
    let called = false;
    respond({ "/h3_ko2en/translate": () => { called = true; return { ok: true, texts: [] }; } });
    await mod.translateInPlace(english);
    check("한글이 없으면 서버를 부르지 않음", !called);
    check("한글이 없으면 안내만", toasts.some((t) => /한글이 없습니다/.test(t.detail)));
}

{
    toasts.length = 0;
    respond({ "/h3_ko2en/translate": () => ({ ok: false, error: "network down" }) });
    const node = makeNode({ values: ["붉은 드레스", "", "N/A"] });
    await mod.translateInPlace(node);
    check("번역 실패는 토스트로", toasts.some((t) => t.severity === "error"));
    eq("번역 실패해도 원본 유지", node._state.imd, "붉은 드레스");
}

// --------------------------------------------------------------------------- menu

{
    const options = [];
    const prototype = {};
    let originalCalled = false;
    prototype.getExtraMenuOptions = function () { originalCalled = true; };
    await registered.def.beforeRegisterNodeDef({ prototype }, { name: "MiniMaxH3DirectorModified" });
    const node = makeNode();
    prototype.getExtraMenuOptions.call(node, null, options);
    check("기존 메뉴 핸들러를 이어받음", originalCalled);
    const labels = options.filter(Boolean).map((o) => o.content);
    eq("메뉴 4개 추가", labels.length, 4);
    check("JSON 채우기 있음", labels.some((l) => /JSON → 3칸 채우기$/.test(l)));
    check("JSON 복사 있음", labels.some((l) => /JSON 복사/.test(l)));
    check("번역 메뉴 있음", labels.some((l) => /한글 → 영어 번역/.test(l)));
    check("되돌리기는 스냅샷 없으면 숨김", !labels.some((l) => /되돌리기/.test(l)));

    node.__h3Undo = ["a", "b", "c"];
    node.__h3UndoLabel = "JSON 채우기";
    const withUndo = [];
    prototype.getExtraMenuOptions.call(node, null, withUndo);
    check("스냅샷 있으면 되돌리기 노출",
        withUndo.filter(Boolean).some((o) => /되돌리기/.test(o.content)));

    const other = { prototype: {} };
    await registered.def.beforeRegisterNodeDef(other, { name: "SomeOtherNode" });
    check("다른 노드에는 메뉴를 붙이지 않음", !other.prototype.getExtraMenuOptions);

    // Both node types carry the menu; the Guide node must not be caught by a prefix match.
    for (const name of ["MiniMaxH3Director", "MiniMaxH3DirectorModified"]) {
        const target = { prototype: {} };
        await registered.def.beforeRegisterNodeDef(target, { name });
        check(`${name} 에 메뉴 부착`, typeof target.prototype.getExtraMenuOptions === "function");
    }
    const guide = { prototype: {} };
    await registered.def.beforeRegisterNodeDef(guide, { name: "MiniMaxH3DirectorGuide" });
    check("Guide 노드는 제외", !guide.prototype.getExtraMenuOptions);
}

// --------------------------------------------------------------------------- button

{
    // The regression that corrupted a real workflow: a litegraph widget shifts
    // widgets_values by one on every save/load round trip.
    const node = makeNode();
    const widgetsBefore = node.widgets.length;
    const namesBefore = node.widgets.map((w) => w.name);
    mod.addPasteButton(node);

    eq("node.widgets 를 건드리지 않음 (회귀)", node.widgets.length, widgetsBefore);
    eq("위젯 이름 순서 불변 (회귀)", node.widgets.map((w) => w.name), namesBefore);
    check("addWidget 을 쓰지 않음 (회귀)", node._addWidgetCalls === 0);

    const panel = node._panel;
    const bar = panel.querySelector(".h3-ko2en-bar");
    const [button, copyButton] = panel.querySelectorAll("button");
    check("패널 맨 위에 버튼 바", Boolean(bar) && panel.children[0] === bar);
    check("붙여넣기 버튼", /붙여넣기/.test(button.textContent));
    check("복사 버튼이 옆에", /복사/.test(copyButton.textContent));

    mod.addPasteButton(node);
    eq("두 번 불러도 버튼 두 개", panel.querySelectorAll("button").length, 2);

    respond({
        "/h3_ko2en/parse": () => ({
            ok: true, fields: { imd: "from button" }, found: ["imd"], defaulted: [], warnings: [],
        }),
    });
    button.onclick({ preventDefault() {}, stopPropagation() {} });
    const overlay = document.body.children[document.body.children.length - 1];
    check("버튼이 모달을 연다", Boolean(overlay?.querySelector("textarea")));
    const buttons = overlay.querySelectorAll("button");
    await buttons[buttons.length - 1].onclick();
    eq("버튼 경로로도 채워짐", node._state.imd, "from button");

    // DaSiWa rebuilds the panel when the mode changes; the observer must put it back.
    panel.children = panel.children.filter((c) => c !== bar);
    const rebuilt = new El("div");
    rebuilt.className = "ds-h3-prompt-field";
    panel.insertBefore(rebuilt, panel.firstChild);
    check("패널이 다시 그려져도 버튼 복구", Boolean(panel.querySelector(".h3-ko2en-bar")));
    eq("복구해도 두 개만", panel.querySelectorAll("button").length, 2);
}

// --------------------------------------------------------------------------- copy out

{
    const node = makeNode({ values: ["[Shot 1] a woman walks", "rain, footsteps", "calm piano"] });
    const built = mod.buildJson(node);
    check("복사용 JSON 생성", built.ok);
    const parsed = JSON.parse(built.text);
    eq("키 3개 정확", Object.keys(parsed),
        ["integrated_multimodal_description", "overall_soundscape", "non_diegetic_music"]);
    eq("imd 값", parsed.integrated_multimodal_description, "[Shot 1] a woman walks");
    eq("soundscape 값", parsed.overall_soundscape, "rain, footsteps");
    eq("music 값", parsed.non_diegetic_music, "calm piano");
    check("사람이 읽을 수 있게 들여쓰기", built.text.includes("\n  \""));

    const blank = makeNode({ values: ["x", "", "   "] });
    eq("music 이 비면 N/A", JSON.parse(mod.buildJson(blank).text).non_diegetic_music, "N/A");

    const missing = makeNode();
    missing._panel.className = "renamed";
    missing._areas.forEach((a) => { a.className = "renamed"; });
    missing.widgets = [missing.widgets[0], missing.widgets[2]];
    check("칸을 못 찾으면 실패로 보고", !mod.buildJson(missing).ok);
}

{
    let copied = null;
    setNavigator({ clipboard: { writeText: async (text) => { copied = text; } } });
    toasts.length = 0;
    const node = makeNode({ values: ["[Shot 1] 붉은 드레스", "빗소리", "N/A"] });
    await mod.copyJson(node);
    check("클립보드에 씀", typeof copied === "string" && copied.includes("붉은 드레스"));
    check("복사 성공 토스트", toasts.some((t) => /복사했습니다/.test(t.detail)));
    check("복사본은 유효한 JSON", (() => { try { JSON.parse(copied); return true; } catch { return false; } })());

    // Round trip: what we copy must be what the paste path accepts.
    respond({
        "/h3_ko2en/parse": (body) => {
            const data = JSON.parse(body.text);
            return {
                ok: true,
                fields: {
                    imd: data.integrated_multimodal_description,
                    soundscape: data.overall_soundscape,
                    music: data.non_diegetic_music,
                },
                found: ["imd", "soundscape", "music"], defaulted: [], warnings: [],
            };
        },
    });
    const target = makeNode();
    await runDialog(target, false, copied);
    eq("복사 → 붙여넣기 왕복 imd", target._state.imd, "[Shot 1] 붉은 드레스");
    eq("복사 → 붙여넣기 왕복 sound", target._state.soundscape, "빗소리");
}

{
    toasts.length = 0;
    setNavigator({ clipboard: { writeText: async () => { throw new Error("denied"); } } });
    const node = makeNode({ values: ["abc", "", "N/A"] });
    await mod.copyJson(node);
    const overlay = document.body.children[document.body.children.length - 1];
    const shown = overlay?.querySelector("textarea");
    check("클립보드 실패 시 창으로 대체", Boolean(shown) && shown.value.includes("abc"));
    check("대체 창은 읽기 전용", shown.readOnly === true);
    overlay.remove();

    toasts.length = 0;
    const noAreas = makeNode();
    noAreas._panel.className = "renamed";
    noAreas._areas.forEach((a) => { a.className = "renamed"; });
    noAreas.widgets = [noAreas.widgets[0], noAreas.widgets[2]];
    await mod.copyJson(noAreas);
    check("칸이 없으면 오류 토스트", toasts.some((t) => t.severity === "error"));
}

{
    const noPanel = makeNode();
    noPanel._panel.className = "renamed";
    mod.addPasteButton(noPanel);
    check("패널을 못 찾으면 조용히 넘어감 (우클릭은 살아있음)", !noPanel.__h3Button);
    eq("그래도 위젯은 그대로", noPanel.widgets.length, 4);

    const bare = { comfyClass: "MiniMaxH3DirectorModified", widgets: [] };
    mod.addPasteButton(bare);
    check("DOM 이 없어도 안 죽음", !bare.__h3Button);
}

{
    const stub = makeNode();
    registered.def.nodeCreated(stub);
    await new Promise((resolve) => setTimeout(resolve, 5));
    check("수정 노드가 DaSiWa 원본 UI 훅을 재사용", stub.__dasiwaCreated === true);
    eq("UI 설치 뒤 수정 노드 이름 복원", stub.comfyClass, "MiniMaxH3DirectorModified");
    check("nodeCreated 가 버튼을 붙임", Boolean(stub._panel.querySelector("button")));
    eq("nodeCreated 도 위젯을 안 늘림", stub.widgets.length, 4);

    registered.def.loadedGraphNode(stub);
    await new Promise((resolve) => setTimeout(resolve, 5));
    check("불러오기 때 DaSiWa 복원 훅도 재사용", stub.__dasiwaLoaded === true);
    eq("복원 훅 뒤 수정 노드 이름 유지", stub.comfyClass, "MiniMaxH3DirectorModified");

    // The original node gets the same buttons, but its UI already exists — borrowing
    // DaSiWa's installer again would stack a second panel on it.
    const original = makeNode();
    original.comfyClass = "MiniMaxH3Director";
    original.__dasiwaCreated = false;
    registered.def.nodeCreated(original);
    await new Promise((resolve) => setTimeout(resolve, 5));
    check("원본 노드에도 버튼이 붙음", Boolean(original._panel.querySelector("button")));
    eq("원본 노드도 위젯을 안 늘림", original.widgets.length, 4);
    eq("원본에는 DaSiWa 훅을 다시 부르지 않음", original.__dasiwaCreated, false);

    const originalLoaded = makeNode();
    originalLoaded.comfyClass = "MiniMaxH3Director";
    originalLoaded.__dasiwaLoaded = false;
    registered.def.loadedGraphNode(originalLoaded);
    await new Promise((resolve) => setTimeout(resolve, 5));
    check("원본 노드도 로드 경로에서 버튼", Boolean(originalLoaded._panel.querySelector("button")));
    eq("로드 경로에서도 원본은 훅 재호출 없음", originalLoaded.__dasiwaLoaded, false);

    const other = makeNode();
    other.comfyClass = "SomeOtherNode";
    registered.def.nodeCreated(other);
    await new Promise((resolve) => setTimeout(resolve, 5));
    check("다른 노드에는 버튼 안 붙임", !other._panel.querySelector("button"));

    // Losing DaSiWa must warn, not throw.
    const savedCreated = dasiwaStub.nodeCreated;
    dasiwaStub.nodeCreated = undefined;
    const orphan = makeNode();
    let threw = false;
    try {
        registered.def.nodeCreated(orphan);
        await new Promise((resolve) => setTimeout(resolve, 5));
    } catch { threw = true; }
    check("DaSiWa 훅이 사라져도 안 죽음", !threw);
    eq("그래도 comfyClass 는 그대로", orphan.comfyClass, "MiniMaxH3DirectorModified");
    dasiwaStub.nodeCreated = savedCreated;
}

// --------------------------------------------------------------------------- Ref2VA

/** DaSiWa's Ref2VA panel: six fields, labels rendered with a trailing colon. */
function makeRefNode(values = ["", "", "", "", "", ""]) {
    const keys = ["subject_definitions", "summary", "retention_analysis",
        "detailed_description", "soundscape", "music"];
    const captions = ["subject_definitions:", "summary:", "retention_analysis:",
        "detailed_description:", "overall_soundscape:", "non_diegetic_music:"];
    const state = { version: 1, mode: "REF2VA", ref: {} };
    keys.forEach((k, i) => { state.ref[k] = values[i]; });
    const builderWidget = { name: "builder_state", value: JSON.stringify(state) };

    const root = new El("div");
    const panel = new El("div");
    panel.className = "ds-h3-prompt-panel";
    root.appendChild(panel);
    const areas = keys.map((key, index) => {
        const wrap = new El("div");
        const label = new El("div");
        label.textContent = captions[index];
        wrap.appendChild(label);
        const area = new El("textarea");
        area.className = "ds-h3-prompt";
        area.value = values[index];
        area.onchange = (event) => {
            state.ref[key] = event.target.value;
            builderWidget.value = JSON.stringify(state);
        };
        wrap.appendChild(area);
        panel.appendChild(wrap);
        return area;
    });
    return {
        comfyClass: "MiniMaxH3DirectorModified",
        widgets: [{ name: "mode", value: "REF2VA" }, builderWidget, { element: root }],
        _state: state, _areas: areas, _panel: panel,
        addWidget() { throw new Error("위젯을 추가하면 안 됨"); },
        setDirtyCanvas() {},
    };
}

{
    const node = makeRefNode();
    const found = mod.findAreas(node, ["subject_definitions", "summary", "retention_analysis",
        "detailed_description", "overall_soundscape", "non_diegetic_music"]);
    eq("Ref2VA 6칸을 라벨로 찾음", found.how, "라벨");
    eq("6개", found.areas?.length, 6);
    check("콜론 붙은 라벨도 매칭", found.areas[0] === node._areas[0]);

    respond({
        "/h3_ko2en/parse_ref": () => ({
            ok: true,
            fields: {
                subject_definitions: "<Subject 1> a stylist",
                summary: "[reference generation] cutting hair",
                retention_analysis: "<Subject 1>: fully_preserved - same",
                detailed_description: "[Shot 1] medium shot",
                soundscape: "scissors",
                music: "N/A",
            },
            found: ["subject_definitions", "summary", "retention_analysis",
                "detailed_description", "soundscape", "music"],
            defaulted: [], warnings: [],
        }),
        "/h3_ko2en/parse": () => ({ ok: false, found: [], defaulted: [], warnings: [] }),
    });
    await runDialog(node, false, "subject_definitions: ...");
    eq("Ref2VA subject 채움", node._state.ref.subject_definitions, "<Subject 1> a stylist");
    eq("Ref2VA retention 채움", node._state.ref.retention_analysis,
        "<Subject 1>: fully_preserved - same");
    eq("Ref2VA music 채움", node._state.ref.music, "N/A");
    check("builder_state.ref 아래에 들어감", !("subject_definitions" in node._state));

    const built = mod.buildJson(node);
    check("Ref2VA 복사 생성", built.ok);
    const parsed = JSON.parse(built.text);
    eq("복사 키 6개", Object.keys(parsed).length, 6);
    check("복사 키가 Ref2VA 이름", "subject_definitions" in parsed && "retention_analysis" in parsed);
    check("base 키는 없음", !("integrated_multimodal_description" in parsed));

    // base 노드는 여전히 3칸 경로를 탄다
    const base = makeNode();
    eq("base 노드는 3칸 그대로", mod.buildJson(base).ok && Object.keys(JSON.parse(mod.buildJson(base).text)).length, 3);
}

// --------------------------------------------------------------------------- report

fs.rmSync(harness, { recursive: true, force: true });

const passed = results.filter(([ok]) => ok).length;
const failed = results.length - passed;
const report = [`${passed} pass / ${failed} fail`, ""];
for (const [ok, name, detail] of results) {
    report.push((ok ? "  ok   " : "  FAIL ") + name + (detail ? `   [${detail}]` : ""));
}
fs.writeFileSync(path.join(PACK, ".tests", "_result_js.txt"), report.join("\n") + "\n", "utf8");
console.log(`${passed} pass / ${failed} fail`);
assert.equal(failed, 0, "see .tests/_result_js.txt");
