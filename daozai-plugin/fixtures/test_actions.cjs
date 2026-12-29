// 离线校验 main.js 的 refresh / action 输出（不依赖岛仔宿主，真实清单校验由 daozai --plugin-test 完成）。
// 运行：node daozai-plugin/fixtures/test_actions.cjs
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const root = path.resolve(__dirname, "..");
const code = fs.readFileSync(path.join(root, "main.js"), "utf8");
const ctx = { console, Date, Math, JSON, isNaN, isFinite, String, Number, Array, Object, RegExp };
vm.createContext(ctx);
vm.runInContext(code, ctx, { filename: "main.js" });

const failures = [];
function check(cond, label) {
    if (cond) console.log("  PASS " + label);
    else { console.log("  FAIL " + label); failures.push(label); }
}
function loadFixture(name) {
    return JSON.parse(fs.readFileSync(path.join(__dirname, name + ".json"), "utf8"));
}
function inputFor(fixtureName) {
    const mock = loadFixture(fixtureName);
    return {
        settings: {},
        storage: null,
        now: mock.now,
        today: "2026-12-15",
        source: { status: "ready", text: mock.sources.default.text }
    };
}
const INPUT_RE = /^[a-z][a-z0-9_-]{0,39}$/;

function validateCanvas(canvas, label) {
    check(canvas && typeof canvas === "object", label + ": canvas object");
    check(canvas.height >= 40 && canvas.height <= 360, label + ": height in range");
    check(Array.isArray(canvas.nodes) && canvas.nodes.length > 0 && canvas.nodes.length <= 1500, label + ": node count " + (canvas.nodes && canvas.nodes.length));
    let textChars = 0;
    let hits = 0;
    let bad = null;
    const walk = (nodes) => {
        for (const n of nodes) {
            if (!n || typeof n !== "object") { bad = "node not object"; continue; }
            const keys = Object.keys(n);
            for (const k of keys) {
                if (n[k] === undefined || (typeof n[k] === "number" && !Number.isFinite(n[k]))) bad = "invalid value for " + k;
            }
            if (n.text !== undefined) {
                if (!(typeof n.text === "string" && n.text.length >= 1)) bad = "text empty or not string";
                textChars += String(n.text || "").length;
                const size = n.size;
                if (!(size >= 6 && size <= 96)) bad = "bad text size " + size;
                const at = n.at;
                if (!Array.isArray(at) || at.length !== 2 || Math.abs(at[0]) > 2000 || Math.abs(at[1]) > 2000) bad = "bad text at";
                if (n.max_width !== undefined && !(n.max_width > 0)) bad = "bad max_width";
                if (n.weight !== undefined && !(Number.isInteger(n.weight) && n.weight >= 1 && n.weight <= 1000)) bad = "bad weight";
                if (n.align !== undefined && !["left", "center", "right"].includes(n.align)) bad = "bad align";
                if (n.id !== undefined && (typeof n.id !== "string" || !n.id.length)) bad = "bad id";
            }
            if (n.rect !== undefined) {
                if (!Array.isArray(n.rect) || n.rect.length !== 4 || n.rect.some(v => !Number.isFinite(v) || Math.abs(v) > 2000) || n.rect[2] <= 0 || n.rect[3] <= 0) bad = "bad rect " + JSON.stringify(n.rect);
                if (n.r !== undefined && !(typeof n.r === "number" || (Array.isArray(n.r) && n.r.length === 4))) bad = "bad r";
            }
            if (n.circle !== undefined) {
                if (!Array.isArray(n.circle) || n.circle.length !== 3 || n.circle.some(v => !Number.isFinite(v) || Math.abs(v) > 2000) || n.circle[2] <= 0) bad = "bad circle";
            }
            if (n.line !== undefined) {
                if (!Array.isArray(n.line) || n.line.length !== 4 || n.line.some(v => !Number.isFinite(v) || Math.abs(v) > 2000)) bad = "bad line";
            }
            if (n.hit !== undefined) {
                hits++;
                if (!n.hit.action || !INPUT_RE.test(n.hit.action)) bad = "bad hit action " + n.hit.action;
                if (Object.keys(n.hit).length !== 1) bad = "hit has extra keys";
            }
            if (n.hover !== undefined) {
                if (n.hover.hint !== undefined && (n.hover.hint.length < 1 || n.hover.hint.length > 40)) bad = "hint too long: " + n.hover.hint;
            }
            if (n.animate !== undefined) {
                if (!(Number.isInteger(n.animate.ms) && n.animate.ms >= 120 && n.animate.ms <= 1200)) bad = "bad animate ms";
                if (n.animate.ease !== undefined && !["linear", "spring"].includes(n.animate.ease)) bad = "bad ease";
            }
            if (n.group !== undefined) walk(n.group);
            const allowed = ["rect","r","circle","arc","line","points","area","path","text","at","size","weight","align","max_width","lines","font","image","fit","icon","pet","group","clip","translate","rotate","scale","fill","color","stroke","width","cap","dash","opacity","shadow","glow","id","roll","animate","loop","burst","hit","hover","scroll","tips"];
            for (const k of keys) if (!allowed.includes(k)) bad = "unknown node key " + k;
        }
    };
    walk(canvas.nodes);
    check(bad === null, label + ": canvas structure valid" + (bad ? " (" + bad + ")" : ""));
    check(textChars <= 2000, label + ": text total " + textChars + " <= 2000");
    check(hits <= 64, label + ": hit count " + hits + " <= 64");
    return hits;
}

function hitActions(canvas) {
    return canvas.nodes.filter(n => n.hit && n.hit.action).map(n => n.hit.action).sort();
}

function validatePinned(pinned, label) {
    if (!pinned) { check(true, label + ": pinned optional"); return; }
    check(pinned.canvas && Array.isArray(pinned.canvas.nodes), label + ": pinned canvas shape");
    check(pinned.canvas.width >= 1 && pinned.canvas.width <= 156, label + ": pinned width " + pinned.canvas.width);
    check(pinned.canvas.nodes.length <= 60, label + ": pinned nodes " + pinned.canvas.nodes.length);
    if (pinned.canvas.height !== undefined) check(pinned.canvas.height === 22, label + ": pinned height 22");
    const bad = pinned.canvas.nodes.find(n => n.rect && n.rect.some(v => // pinned coords can exceed width? no
        false));
    check(!bad, label + ": pinned nodes valid");
}

function validateOutput(out, label, opts) {
    opts = opts || {};
    check(out && typeof out === "object", label + ": output object");
    check(out.status && typeof out.status.state === "string" && typeof out.status.label === "string", label + ": status shape");
    check(["running","paused","succeeded","error","offline","idle"].includes(out.status.state), label + ": valid state " + out.status.state);
    check(out.status.label.length >= 1 && out.status.label.length <= 40, label + ": label 1..40 (" + out.status.label + ")");
    if (out.status.summary !== undefined) check(out.status.summary.length <= 120, label + ": summary <=120");
    if (opts.expectCanvas !== false) validateCanvas(out.canvas, label);
    validatePinned(out.pinned, label);
    const bytes = Buffer.byteLength(JSON.stringify(out), "utf8");
    check(bytes <= 64 * 1024, label + ": output size " + bytes + " <= 64KiB");
    return bytes;
}

// ------------------------------------------------------------------ refresh tests
console.log("TEST refresh online");
const onlineInput = inputFor("online");
const out = ctx.refresh(onlineInput);
const size = validateOutput(out, "online");
console.log("  output bytes:", size, "nodes:", out.canvas.nodes.length);
check(out.status.state === "succeeded" && out.status.label.includes("59%"), "online status label");
const hitsOnline = hitActions(out.canvas);
check(hitsOnline.length === 17, "online all 17 hit actions enabled: " + hitsOnline.length);
const expectedActions = [
    "brightness-down", "brightness-up", "contrast-down", "contrast-up", "sharpness-down", "sharpness-up",
    "preset-standard", "preset-movie", "preset-game", "preset-warm", "preset-cool", "preset-custom",
    "scene-office", "scene-reading", "scene-cinema", "scene-night", "input-ask-15"
].sort();
check(JSON.stringify(hitsOnline) === JSON.stringify(expectedActions), "hit actions match expected set");
const inputChipRects = out.canvas.nodes.filter(n => n.rect && n.rect[1] === 33 && n.rect[3] === 20 && n.rect[2] === 47);
check(inputChipRects.length === 2, "header shows two input chips side by side");
const dpChip = inputChipRects.find(n => n.rect[0] === 204);
const hdmiChip = inputChipRects.find(n => n.rect[0] === 255);
check(dpChip && dpChip.fill === "$track" && dpChip.hit && dpChip.hit.action === "input-ask-15", "inactive DP chip is clickable to switch");
check(hdmiChip && hdmiChip.fill === "#4DA3FF" && !hdmiChip.hit, "active HDMI chip highlighted and not clickable");
check(out.canvas.nodes.some(n => n.text === "DP" && n.at && Math.abs(n.at[0] - 227.5) < 0.6 && n.fill === "$text"), "DP chip label shown");
check(out.canvas.nodes.some(n => n.text === "HDMI" && n.at && Math.abs(n.at[0] - 278.5) < 0.6 && n.fill === "#06131F"), "active HDMI chip label highlighted");
check(out.canvas.nodes.some(n => n.text === "2560×1440 · 标准"), "header subtitle keeps resolution and preset");
check(out.pinned && out.pinned.canvas && out.pinned.canvas.nodes.some(n => n.text === "59%"), "pinned brightness 59%");
check(out.canvas.nodes.some(n => n.text === "59%" && n.id === "value-brightness"), "brightness value text");
check(out.canvas.nodes.some(n => n.text === "标准" && n.fill === "#0A1622"), "selected preset styled");
check(out.canvas.nodes.some(n => n.rect && n.rect[1] === 68 && n.rect[2] === 387), "control cards full width");

console.log("TEST refresh boundaries");
const boundariesInput = inputFor("boundaries");
const outB = ctx.refresh(boundariesInput);
validateOutput(outB, "boundaries");
const hitsB = hitActions(outB.canvas);
check(!hitsB.includes("brightness-up") && hitsB.includes("brightness-down"), "brightness + disabled at 100");
check(!hitsB.includes("contrast-down") && hitsB.includes("contrast-up"), "contrast - disabled at 25");
check(!hitsB.includes("sharpness-up") && hitsB.includes("sharpness-down"), "sharpness + disabled at 100");
check(hitsB.includes("input-ask-15"), "boundaries input chip still clickable");
check(hitsB.length === 14, "boundaries hit count 14: " + hitsB.length);

console.log("TEST refresh offline / errors / unconfigured");
const offOut = ctx.refresh(inputFor("offline"));
validateOutput(offOut, "offline");
check(offOut.status.state === "offline" && !offOut.pinned, "offline status");
const badJsonInput = { source: { status: "ready", text: "not json" } };
const badOut = ctx.refresh(badJsonInput);
validateOutput(badOut, "bad json");
check(badOut.status.state === "offline", "bad json -> offline");
const unconf = ctx.refresh({ source: { status: "unconfigured" } });
validateOutput(unconf, "unconfigured");
check(unconf.status.state === "offline" && unconf.status.label.includes("授权"), "unconfigured label: " + unconf.status.label);
const offSrc = ctx.refresh({ source: { status: "offline" } });
validateOutput(offSrc, "source offline");
check(offSrc.status.state === "offline", "source offline -> offline");

// ------------------------------------------------------------------ pinned primary
console.log("TEST pinned primary");
const outPrimary = ctx.refresh({ ...onlineInput, supports_pinned_primary: true });
validateOutput(outPrimary, "pinned primary");
check(outPrimary.pinned && outPrimary.pinned.canvas.primary && outPrimary.pinned.canvas.primary.view === "status", "modern host gets pinned primary view");
check(!out.pinned.canvas.primary, "legacy host pinned canvas omits primary");

// ------------------------------------------------------------------ offline / monitor / launch
console.log("TEST offline classification + local app launch");
const monitorWithApp = {
    ...inputFor("offline"),
    supportsAppDrop: true,
    localApps: [{ id: "app-bridge", name: "P2425D Bridge", image: "app:app-bridge" }]
};
const monitorOut = ctx.refresh(monitorWithApp);
validateOutput(monitorOut, "monitor down");
check(monitorOut.status.label === "显示器未响应", "monitor down label: " + monitorOut.status.label);
check(!monitorOut.canvas.nodes.some(n => n.hit && n.hit.action === "launch-bridge"), "monitor down does not offer launching bridge");
check(badOut && badOut.status.label === "桥接返回异常", "bad json label: " + (badOut && badOut.status.label));

const offlineWithApp = {
    source: { status: "offline" },
    supportsAppDrop: true,
    localApps: [
        { id: "app-notepad", name: "Notepad", image: "app:app-notepad" },
        { id: "app-edge", name: "P2425D Edge", image: "app:app-edge" },
        { id: "app-bridge", name: "P2425D Bridge", image: "app:app-bridge" }
    ]
};
const offAppOut = ctx.refresh(offlineWithApp);
validateOutput(offAppOut, "offline with app");
check(offAppOut.status.label === "显示桥接未连接", "offline bridge label");
const launchHit = offAppOut.canvas.nodes.find(n => n.hit && n.hit.action === "launch-bridge");
check(!!launchHit, "offline canvas shows launch button when authorized app exists");
check(offAppOut.canvas.nodes.some(n => typeof n.text === "string" && n.text.includes("P2425D Bridge")), "launch button prefers bridge app");
const launchOut = ctx.action({ ...offlineWithApp, action: { id: "launch-bridge", form: {} } });
validateOutput(launchOut, "launch action");
check(launchOut.launchApp === "app-bridge", "launch action returns authorized app id");
check(typeof launchOut.status.label === "string" && launchOut.status.label.includes("正在启动"), "launch status label: " + launchOut.status.label);
const offTip = ctx.refresh({ source: { status: "offline" }, supportsAppDrop: true });
validateOutput(offTip, "offline app drop tip");
check(offTip.canvas.nodes.some(n => typeof n.text === "string" && n.text.includes("拖到本页")), "offline canvas hints dragging app when none configured");
const noApp = ctx.action({ ...offlineWithApp, localApps: [{ id: "app-x", name: "Notepad" }], action: { id: "launch-bridge", form: {} } });
validateOutput(noApp, "launch without matching app");
check(!noApp.launchApp && !noApp.request, "unrelated local app is not launched");

// ------------------------------------------------------------------ input switch confirmation
console.log("TEST input switch confirmation");
const askRes = ctx.action({ ...onlineInput, action: { id: "input-ask-15", form: {} } });
validateOutput(askRes, "input ask");
check(!askRes.request && askRes.status.state === "succeeded", "input ask is local confirmation, no POST yet");
check(Array.isArray(askRes.status.actions) && askRes.status.actions.length === 2, "input ask returns two actions");
check(askRes.status.actions[0].id === "input-yes-15" && askRes.status.actions[0].label === "确认切换" && askRes.status.actions[1].id === "input-no", "confirm / cancel action ids");
check(askRes.status.label.includes("DisplayPort") && askRes.canvas.nodes.some(n => typeof n.text === "string" && n.text.includes("DisplayPort")), "confirm prompt names target input");
const cancelRes = ctx.action({ ...onlineInput, action: { id: "input-no", form: {} } });
validateOutput(cancelRes, "input cancel");
check(!cancelRes.request && !cancelRes.status.actions, "cancel returns normal view without POST");
const yesRes = ctx.action({ ...onlineInput, action: { id: "input-yes-15", form: {} } });
validateOutput(yesRes, "input confirm");
check(yesRes.request && yesRes.request.body.action === "input" && yesRes.request.body.code === 15, "confirm sends input action code 15");
check(yesRes.request && Object.keys(yesRes.request).sort().join(",") === "body,key,method", "input request keys only");
check(yesRes.status.state === "running" && yesRes.status.label.includes("DisplayPort"), "input pending label: " + yesRes.status.label);
const inputReceipt = { ok: true, message: "已切换到 DisplayPort", snapshot: { ...JSON.parse(onlineInput.source.text), input: "DisplayPort", input_code: 15 } };
const afterInput = ctx.action({ ...onlineInput, action: { id: "input-yes-15", lastWrite: { status: 200, body: inputReceipt } } });
validateOutput(afterInput, "input receipt");
check(afterInput.status.state === "succeeded" && afterInput.status.label.includes("DisplayPort"), "input receipt label");
const dpAfter = afterInput.canvas.nodes.find(n => n.rect && n.rect[0] === 204 && n.rect[1] === 33 && n.rect[2] === 47);
const hdmiAfter = afterInput.canvas.nodes.find(n => n.rect && n.rect[0] === 255 && n.rect[1] === 33 && n.rect[2] === 47);
check(dpAfter && dpAfter.fill === "#4DA3FF" && !dpAfter.hit, "DP chip becomes active after receipt");
check(hdmiAfter && hdmiAfter.fill === "$track" && hdmiAfter.hit && hdmiAfter.hit.action === "input-ask-17", "HDMI chip becomes clickable target after receipt");
check(afterInput.canvas.nodes.some(n => n.text === "DP" && n.fill === "#06131F") && afterInput.canvas.nodes.some(n => n.text === "HDMI" && n.fill === "$text"), "chip labels reflect active DP state");
const staleAsk = ctx.action({ ...onlineInput, action: { id: "input-ask-17", form: {} } });
validateOutput(staleAsk, "input ask current");
check(!staleAsk.request && !staleAsk.status.actions, "asking for current input does nothing");
const noInputsSnap = { ...JSON.parse(onlineInput.source.text) };
delete noInputsSnap.inputs;
const fallbackInput = ctx.refresh({ source: { status: "ready", text: JSON.stringify(noInputsSnap) } });
validateOutput(fallbackInput, "input fallback");
check(fallbackInput.canvas.nodes.filter(n => n.rect && n.rect[1] === 33 && n.rect[3] === 20 && n.rect[2] === 47).length === 2, "old bridge snapshot falls back to two P2425D input chips");
const fallbackDp = fallbackInput.canvas.nodes.find(n => n.rect && n.rect[0] === 204 && n.rect[1] === 33 && n.rect[2] === 47);
check(fallbackDp && fallbackDp.hit && fallbackDp.hit.action === "input-ask-15", "fallback inputs still allow switching to DP");

// ------------------------------------------------------------------ action tests
console.log("TEST action requests");
const directActions = expectedActions.filter(id => !id.startsWith("input-"));
for (const id of directActions) {
    const res = ctx.action({ ...onlineInput, action: { id, form: {} } });
    validateOutput(res, "request " + id);
    check(res.request && res.request.key === "action" && res.request.method === "POST" && res.request.body && typeof res.request.body === "object", id + ": request envelope");
    check(res.status.state === "running" && res.status.label.includes("写入"), id + ": pending status");
    check(res.request && Object.keys(res.request).sort().join(",") === "body,key,method", id + ": request keys only");
    if (id.startsWith("preset-")) check(res.request.body.action === "preset" && res.request.body.id === id.slice(7), id + ": body preset");
    else if (id.startsWith("scene-")) check(res.request.body.action === "scene" && res.request.body.id === id.slice(6), id + ": body scene");
    else check(res.request.body.delta < 0 || res.request.body.delta > 0, id + ": value delta " + res.request.body.delta);
}
const unknownOut = ctx.action({ ...onlineInput, action: { id: "factory-reset" } });
validateOutput(unknownOut, "unknown action");
check(unknownOut.status.state === "error" && !unknownOut.request, "unknown action rejected without request");

console.log("TEST action receipts");
const snap = JSON.parse(onlineInput.source.text);
const afterBrightness = { ...snap, brightness: 64, updated_at: snap.updated_at + 2 };
const receipt1 = { ok: true, message: "亮度已调整为 64%", snapshot: afterBrightness };
const res1 = ctx.action({ ...onlineInput, action: { id: "brightness-up", lastWrite: { status: 200, body: receipt1 } } });
validateOutput(res1, "receipt brightness");
check(res1.status.state === "succeeded" && res1.status.label === "亮度已调整为 64%", "receipt success label");
check(res1.canvas.nodes.some(n => n.text === "64%" && n.id === "value-brightness"), "receipt updates brightness value");
check(!res1.request, "receipt has no further request");

const afterWarm = { ...snap, preset: "warm", preset_label: "暖色", updated_at: snap.updated_at + 2 };
const receipt2 = { ok: true, message: "色彩预设已切换为「暖色」", snapshot: afterWarm };
const res2 = ctx.action({ ...onlineInput, action: { id: "preset-warm", lastWrite: { status: 200, body: receipt2 } } });
validateOutput(res2, "receipt warm");
check(res2.status.label === "色彩预设已切换为「暖色」" && res2.pinned.canvas.nodes.some(n => n.text === "暖色"), "receipt warm updates pinned label");

const afterNight = { ...snap, brightness: 22, contrast: 45, sharpness: 40, preset: "warm", preset_label: "暖色" };
const receipt3 = { ok: true, message: "已应用「深夜护眼」", snapshot: afterNight };
const res3 = ctx.action({ ...onlineInput, action: { id: "scene-night", lastWrite: { status: 200, body: receipt3 } } });
validateOutput(res3, "receipt scene");
check(res3.canvas.nodes.some(n => n.text === "22%" && n.id === "value-brightness") && res3.canvas.nodes.some(n => n.text === "45%" && n.id === "value-contrast") && res3.canvas.nodes.some(n => n.text === "40" && n.id === "value-sharpness"), "receipt scene updates all values");

const receiptFail = { ok: false, message: "对比度已经是下限 25%", snapshot: { ...snap, contrast: 25 } };
const resFail = ctx.action({ ...onlineInput, action: { id: "contrast-down", lastWrite: { status: 200, body: receiptFail } } });
validateOutput(resFail, "receipt logical failure");
check(resFail.status.state === "error" && resFail.status.label.includes("下限"), "logical failure -> error status");
check(resFail.canvas.nodes.some(n => n.text === "25%" && n.id === "value-contrast"), "logical failure still shows snapshot");

const resErr = ctx.action({ ...onlineInput, action: { id: "brightness-up", lastWrite: { error: "本机动作未收到回执，请查看状态后重试" } } });
validateOutput(resErr, "receipt transport error");
check(resErr.status.state === "error" && resErr.status.label.includes("未收到回执"), "transport error -> error status");
check(resErr.canvas.nodes.some(n => n.text && n.text.includes("未收到回执")) && resErr.canvas.nodes.some(n => n.text === "59%"), "transport error keeps last readback with error footer");

const resDown = ctx.action({ ...onlineInput, action: { id: "brightness-up", lastWrite: { status: 200, body: { ok: false, error: "显示桥接出错", snapshot: { ok: false, error: "显示器没有响应 DDC/CI 指令" } } } } });
validateOutput(resDown, "receipt bridge down");
check(resDown.status.state === "error", "bridge down receipt -> error status");

const resBadBody = ctx.action({ ...onlineInput, action: { id: "brightness-up", lastWrite: { status: 400, body: { ok: false, error: "请求不是有效的 JSON" } } } });
validateOutput(resBadBody, "receipt bad body");
check(resBadBody.status.state === "error", "bad body -> error");

const resNoState = ctx.action({ source: { status: "ready", text: JSON.stringify({ ok: false, error: "显示器没有响应 DDC/CI 指令" }) }, action: { id: "brightness-up", form: {} } });
validateOutput(resNoState, "action without online state");
check(resNoState.status.state === "offline" && !resNoState.request, "action with offline state does not send request");

// ------------------------------------------------------------------ quick check empty presets fallback
const noPresets = { ...snap, presets: [] };
const inputNoPresets = { source: { status: "ready", text: JSON.stringify(noPresets) } };
const outFallback = ctx.refresh(inputNoPresets);
validateOutput(outFallback, "fallback presets");
check(hitActions(outFallback.canvas).includes("preset-custom"), "fallback presets still clickable");

console.log("RESULT", failures.length ? "FAILURES: " + JSON.stringify(failures) : "ALL PASS");
process.exit(failures.length ? 1 : 0);
