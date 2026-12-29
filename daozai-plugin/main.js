// P2425D 显示控制 · 岛仔（Daozai）插件脚本
// 数据与动作都经由岛仔官方 SDK 的本机回环代理，与 P2425D Bridge（默认 127.0.0.1:39779）通信。
// 每次调用都从头执行：状态从 input.source.text（GET /p2425d/status）读取，写入由 action 返回 request 完成。

var W = 387;
var RIGHT = 385;

var PRESET_COLOR = {
    standard: "#4DA3FF",
    movie: "#FFA45C",
    game: "#E36BFF",
    warm: "#FFB55C",
    cool: "#7AD7FF",
    custom: "#B48BFF"
};

var DEFAULT_PRESETS = [
    { id: "standard", label: "标准" },
    { id: "movie", label: "电影" },
    { id: "game", label: "游戏" },
    { id: "warm", label: "暖色" },
    { id: "cool", label: "冷色" },
    { id: "custom", label: "自定义" }
];

var SCENES = [
    { id: "office", label: "日间办公", color: "#F4B65E", hint: "亮度 59% · 对比 59 · 锐度 50 · 标准" },
    { id: "reading", label: "阅读时光", color: "#3ED598", hint: "亮度 42% · 对比 50 · 锐度 60 · 暖色" },
    { id: "cinema", label: "影音之夜", color: "#B48BFF", hint: "亮度 55% · 对比 65 · 锐度 50 · 电影" },
    { id: "night", label: "深夜护眼", color: "#7AD7FF", hint: "亮度 22% · 对比 45 · 锐度 40 · 暖色" }
];

var VALUE_REQUESTS = {
    "brightness-down": { action: "brightness", delta: -5 },
    "brightness-up": { action: "brightness", delta: 5 },
    "contrast-down": { action: "contrast", delta: -5 },
    "contrast-up": { action: "contrast", delta: 5 },
    "sharpness-down": { action: "sharpness", delta: -10 },
    "sharpness-up": { action: "sharpness", delta: 10 }
};

var DEFAULT_INPUTS = [
    { code: 15, label: "DisplayPort" },
    { code: 17, label: "HDMI" }
];

// --------------------------------------------------------------------------- 解析

function parseRaw(input) {
    var src = input && input.source;
    if (!src || src.status !== "ready" || typeof src.text !== "string") return null;
    try {
        var data = JSON.parse(src.text);
        return data && typeof data === "object" ? data : null;
    } catch (e) {
        return { ok: false, parseError: true, error: "桥接返回了无法解析的数据" };
    }
}

function normalize(data) {
    if (!data || typeof data !== "object") return null;
    if (data.snapshot && typeof data.snapshot === "object") data = data.snapshot;
    if (data.ok !== true) return null;
    if (typeof data.brightness !== "number" || typeof data.contrast !== "number" || typeof data.sharpness !== "number") return null;
    return data;
}

function clamp(n, lo, hi) {
    return Math.max(lo, Math.min(hi, n));
}

function pad2(n) {
    return n < 10 ? "0" + n : "" + n;
}

function formatTime(ts) {
    if (typeof ts !== "number" || !isFinite(ts)) return "";
    var d = new Date(ts * 1000);
    if (isNaN(d.getTime())) return "";
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds());
}

function truncate(s, n) {
    s = String(s == null ? "" : s);
    return s.length > n ? s.slice(0, Math.max(0, n - 1)) + "…" : s;
}

function presetColor(id) {
    return PRESET_COLOR[id] || "#4DA3FF";
}

function shortInputLabel(label) {
    var s = String(label || "");
    if (/displayport/i.test(s)) return "DP";
    if (/hdmi/i.test(s)) return "HDMI";
    if (/usb-?c/i.test(s)) return "USB-C";
    return truncate(s, 4);
}

function inputOptions(snap) {
    if (snap && Array.isArray(snap.inputs) && snap.inputs.length) {
        var list = [];
        for (var i = 0; i < snap.inputs.length; i++) {
            var it = snap.inputs[i] || {};
            var code = Number(it.code);
            if (!isFinite(code)) continue;
            list.push({ code: code, label: String(it.label || ("输入源 " + code)) });
        }
        if (list.length) return list;
    }
    return DEFAULT_INPUTS;
}

function nextInputOption(snap) {
    var list = inputOptions(snap);
    if (list.length < 2) return null;
    var cur = snap && typeof snap.input_code === "number" ? snap.input_code : list[0].code;
    var idx = 0;
    for (var i = 0; i < list.length; i++) {
        if (list[i].code === cur) { idx = i; break; }
    }
    return list[(idx + 1) % list.length];
}

function inputOptionByCode(snap, code) {
    var list = inputOptions(snap);
    for (var i = 0; i < list.length; i++) {
        if (list[i].code === code) return list[i];
    }
    return null;
}

function appScore(app) {
    var name = String(app && app.name || "").toLowerCase();
    if (name.indexOf("p2425d") >= 0) {
        if (name.indexOf("bridge") >= 0) return 0;
        if (name.indexOf("edge") >= 0) return 1;
        if (name.indexOf("control") >= 0) return 2;
        return 3;
    }
    if (/bridge|桥接/.test(name)) return 4;
    if (/p2425d|edge|control|控制/.test(name)) return 5;
    return 9;
}

function pickLaunchApp(input) {
    var apps = input && Array.isArray(input.localApps) ? input.localApps : [];
    var best = null;
    var bestScore = 10;
    for (var i = 0; i < apps.length; i++) {
        var app = apps[i];
        if (!app || typeof app.id !== "string" || !app.id) continue;
        var score = appScore(app);
        if (score < bestScore) {
            best = app;
            bestScore = score;
        }
    }
    return bestScore < 9 ? best : null;
}

function launchOutput(input, app, launching) {
    var name = String(app && app.name || "P2425D Bridge");
    return {
        status: {
            state: "offline",
            label: truncate((launching ? "正在启动 " : "启动 ") + name, 40)
        },
        canvas: offlineCanvas("", {
            mode: launching ? "launching" : "bridge",
            launching: !!launching,
            launchApp: app
        })
    };
}

// --------------------------------------------------------------------------- 画布工具

function addButton(nodes, x, y, w, h, label, action, hint, fill, textFill, fontSize, fontWeight, disabled) {
    var rect = { rect: [x, y, w, h], r: 9, fill: fill, stroke: fill, width: 1 };
    if (!disabled) {
        rect.hit = { action: action };
        if (hint) rect.hover = { hint: hint };
    } else {
        rect.opacity = 0.38;
    }
    nodes.push(rect);
    nodes.push({
        text: label,
        at: [x + w / 2, y + h / 2 + fontSize * 0.34],
        size: fontSize,
        weight: fontWeight,
        align: "center",
        fill: textFill,
        max_width: w - 4,
        opacity: disabled ? 0.45 : 1
    });
}

function addControlRow(nodes, y, id, name, displayValue, current, pct, accent, minValue, maxValue, step, downAction, upAction, downHint, upHint) {
    nodes.push({ rect: [0, y, W, 50], r: 12, fill: "$card", stroke: "$track", width: 1 });
    nodes.push({ rect: [14, y + 13, 3, 24], r: 1.5, fill: accent });
    nodes.push({ text: name, at: [24, y + 30], size: 13, weight: 600, fill: "$text" });
    nodes.push({ text: displayValue, at: [88, y + 31], size: 21, weight: 700, fill: accent, id: "value-" + id, roll: true });

    var barX = 24, barW = 270, barY = y + 39;
    nodes.push({ rect: [barX, barY, barW, 4], r: 2, fill: "$track" });
    var fillW = barW * clamp(pct, 0, 1);
    if (fillW > 0.4) {
        nodes.push({
            id: "bar-" + id,
            rect: [barX, barY, Math.max(2.5, fillW), 4],
            r: 2,
            fill: accent,
            animate: { ms: 240, ease: "spring" }
        });
        nodes.push({
            id: "knob-" + id,
            circle: [barX + fillW, barY + 2, 3.6],
            fill: accent,
            animate: { ms: 240, ease: "spring" }
        });
    }
    var canDown = current > minValue;
    var canUp = current < maxValue;
    addButton(nodes, 305, y + 9, 36, 32, "−", downAction, downHint, "$track", "$text", 20, 600, !canDown);
    addButton(nodes, 347, y + 9, 36, 32, "+", upAction, upHint, "$track", "$text", 20, 600, !canUp);
}

// --------------------------------------------------------------------------- 正常画布

function buildCanvas(s, opts) {
    opts = opts || {};
    var b = Math.round(clamp(s.brightness, 0, 100));
    var c = Math.round(clamp(s.contrast, 0, 100));
    var sh = Math.round(clamp(s.sharpness, 0, 100));
    var limits = s.limits && typeof s.limits === "object" ? s.limits : {};
    var contrastMin = typeof limits.contrast_min === "number" ? limits.contrast_min : 25;
    var sharpMax = typeof limits.sharpness_max === "number" ? limits.sharpness_max : 100;
    var sharpStep = typeof limits.sharpness_step === "number" && limits.sharpness_step > 0 ? limits.sharpness_step : 10;
    var presetId = s.preset || "";
    var presetLabel = s.preset_label || "—";
    var inputLabel = s.input || "—";
    var nodes = [];

    // ---- 顶栏：小显示器插画 + 名称 + 当前状态
    nodes.push({ rect: [0, 5, 56, 38], r: 7, fill: "$card", stroke: "$text", width: 1.5 });
    nodes.push({
        rect: [5, 10, 46, 27],
        r: 3,
        fill: { linear: [[5, 10], [51, 37]], stops: [[0, "#6FC3FF"], [1, "#1D4D7C"]] }
    });
    nodes.push({ line: [10, 19, 33, 19], stroke: "#FFFFFFCC", width: 2, cap: "round" });
    nodes.push({ line: [10, 26, 25, 26], stroke: "#FFFFFF80", width: 2, cap: "round" });
    nodes.push({ rect: [21, 43, 14, 5], r: 2, fill: "$text", opacity: 0.82 });
    nodes.push({ rect: [13, 48, 30, 3.5], r: 1.75, fill: "$text", opacity: 0.82 });

    var modelName = s.monitor || "DELL P2425D";
    nodes.push({ text: String(modelName), at: [68, 25], size: 17, weight: 700, fill: "$text", max_width: 230 });
    nodes.push({
        text: "2560×1440 · " + presetLabel,
        at: [68, 43],
        size: 11.5,
        fill: "$muted",
        max_width: 132
    });

    var inputs = inputOptions(s).slice(0, 2);
    if (inputs.length) {
        var chipX = 204, chipY = 33, chipW = 20, chipGap = 4;
        var totalW = 98;
        chipW = (totalW - chipGap * (inputs.length - 1)) / inputs.length;
        for (var ii = 0; ii < inputs.length; ii++) {
            var inp = inputs[ii];
            var ix = chipX + ii * (chipW + chipGap);
            var isCurrent = typeof s.input_code === "number"
                ? inp.code === s.input_code
                : String(inp.label) === String(inputLabel);
            var chipFill = isCurrent ? "#4DA3FF" : "$track";
            var chipNode = { rect: [ix, chipY, chipW, 20], r: 10, fill: chipFill, stroke: chipFill, width: 1 };
            if (!isCurrent) {
                chipNode.hit = { action: "input-ask-" + inp.code };
                chipNode.hover = { hint: "切换到 " + inp.label + "（会先确认）" };
            }
            nodes.push(chipNode);
            nodes.push({
                text: shortInputLabel(inp.label),
                at: [ix + chipW / 2, 46.5],
                size: 10.5,
                weight: isCurrent ? 700 : 600,
                align: "center",
                fill: isCurrent ? "#06131F" : "$text",
                max_width: chipW - 6
            });
        }
    }

    var pillFill = "$track";
    var dotFill = "#3ED598";
    var pillText = "DDC 在线";
    if (opts.pending) {
        dotFill = "#F4B65E";
        pillText = "写入中";
    } else if (opts.error) {
        dotFill = "#FF6B6E";
        pillText = "写入失败";
    }
    nodes.push({ rect: [307, 10, 76, 24], r: 12, fill: pillFill });
    nodes.push({ circle: [319, 22, 3.2], fill: dotFill });
    nodes.push({ text: pillText, at: [328, 26], size: 10.5, weight: 600, fill: "$text" });
    nodes.push({ line: [0, 60, W, 60], stroke: "$track", width: 1 });

    // ---- 三行步进控制
    addControlRow(
        nodes, 68, "brightness", "亮度", b + "%", b, b / 100, "#F4B65E", 0, 100, 5,
        "brightness-down", "brightness-up", "亮度 -5%", "亮度 +5%"
    );
    addControlRow(
        nodes, 122, "contrast", "对比度", c + "%", c, (c - contrastMin) / Math.max(1, 100 - contrastMin), "#4DA3FF",
        contrastMin, 100, 5, "contrast-down", "contrast-up", "对比度 -5%", "对比度 +5%"
    );
    addControlRow(
        nodes, 176, "sharpness", "锐度", String(sh), sh, sh / 100, "#35D0BA", 0, sharpMax, sharpStep,
        "sharpness-down", "sharpness-up", "锐度 -" + sharpStep, "锐度 +" + sharpStep
    );

    // ---- 色彩预设
    nodes.push({ text: "色彩预设", at: [2, 247], size: 10.5, weight: 600, fill: "$muted" });
    nodes.push({ text: "点按切换", at: [RIGHT, 247], size: 10, align: "right", fill: "$muted" });
    var presets = Array.isArray(s.presets) && s.presets.length ? s.presets.slice(0, 6) : DEFAULT_PRESETS;
    var pgap = 5;
    var pw = (383 - pgap * (presets.length - 1)) / presets.length;
    for (var i = 0; i < presets.length; i++) {
        var p = presets[i] || {};
        var pid = String(p.id || "");
        if (!pid) continue;
        var plabel = String(p.label || pid);
        var px = 2 + i * (pw + pgap);
        var py = 254;
        var pcolor = presetColor(pid);
        var selected = pid === presetId;
        var pfill = selected ? pcolor : "$track";
        nodes.push({
            rect: [px, py, pw, 32],
            r: 9,
            fill: pfill,
            stroke: pfill,
            width: 1,
            hit: { action: "preset-" + pid },
            hover: { hint: "切换到「" + plabel + "」" }
        });
        nodes.push({ circle: [px + 10.5, py + 16, 2.7], fill: selected ? "#0A1622" : pcolor });
        nodes.push({
            text: plabel,
            at: [px + pw / 2 + 5.5, py + 20.2],
            size: 11.5,
            weight: selected ? 700 : 600,
            align: "center",
            fill: selected ? "#0A1622" : "$text",
            max_width: pw - 12
        });
    }

    // ---- 一键场景
    nodes.push({ text: "一键场景", at: [2, 299], size: 10.5, weight: 600, fill: "$muted" });
    nodes.push({ text: "整组写入", at: [RIGHT, 299], size: 10, align: "right", fill: "$muted" });
    var sgap = 6;
    var sw = (383 - sgap * (SCENES.length - 1)) / SCENES.length;
    for (var j = 0; j < SCENES.length; j++) {
        var sc = SCENES[j];
        var sx = 2 + j * (sw + sgap);
        var sy = 306;
        nodes.push({
            rect: [sx, sy, sw, 32],
            r: 10,
            fill: "$track",
            stroke: "$track",
            width: 1,
            hit: { action: "scene-" + sc.id },
            hover: { hint: sc.hint }
        });
        nodes.push({ circle: [sx + 14, sy + 16, 3.4], fill: sc.color });
        nodes.push({
            text: sc.label,
            at: [sx + 23, sy + 20.2],
            size: 11.5,
            weight: 600,
            fill: "$text",
            max_width: sw - 27
        });
    }

    // ---- 底部状态行
    var footer = opts.message || "点按 − / + 调整数值，全部读数来自显示器回读";
    var footerColor = "$muted";
    if (opts.error) footerColor = "#FF8A8C";
    else if (opts.pending) footerColor = "#F4B65E";
    nodes.push({ text: truncate(footer, 34), at: [2, 354], size: 10.5, fill: footerColor, max_width: 286 });
    var timeText = formatTime(s.updated_at);
    if (timeText) {
        nodes.push({ text: timeText + " 更新", at: [RIGHT, 354], size: 10, align: "right", fill: "$muted", max_width: 86 });
    }

    return { height: 360, nodes: nodes };
}

function buildPinned(s, input) {
    if (!s) return null;
    var label = truncate(s.preset_label || "—", 3);
    var nodes = [
        { rect: [0, 3, 3, 16], r: 1.5, fill: "#F4B65E" },
        { circle: [15, 11, 3.1], stroke: "#F4B65E", width: 1.5 },
        { line: [15, 4.2, 15, 6.0], stroke: "#F4B65E", width: 1.3, cap: "round" },
        { line: [15, 16.0, 15, 17.8], stroke: "#F4B65E", width: 1.3, cap: "round" },
        { line: [8.2, 11, 9.9, 11], stroke: "#F4B65E", width: 1.3, cap: "round" },
        { line: [20.1, 11, 21.8, 11], stroke: "#F4B65E", width: 1.3, cap: "round" },
        { text: "亮度", at: [26, 15], size: 10.5, fill: "$muted" },
        { id: "pinned-brightness", text: Math.round(s.brightness) + "%", at: [52, 15.4], size: 12, weight: 700, fill: "$text", roll: true },
        { circle: [87, 11, 1.4], fill: "$muted" },
        { text: label, at: [94, 15], size: 10.5, fill: "$muted", max_width: 34 }
    ];
    var canvas = { width: 130, nodes: nodes };
    if (input && input.supports_pinned_primary === true) {
        canvas.primary = { view: "status" };
    }
    return { canvas: canvas };
}

// --------------------------------------------------------------------------- 离线 / 错误画布

function wrapText(raw, maxWidth, fontSize, maxLines) {
    var text = String(raw == null ? "" : raw).replace(/\s+/g, " ").trim();
    if (!text) return [];
    var lines = [];
    var cur = "";
    var curW = 0;
    var truncated = false;
    for (var i = 0; i < text.length; i++) {
        var ch = text[i];
        var cw = (ch.charCodeAt(0) > 255 ? 1 : 0.56) * fontSize;
        if (curW + cw > maxWidth && cur) {
            if (lines.length === maxLines - 1) {
                truncated = true;
                break;
            }
            lines.push(cur);
            cur = "";
            curW = 0;
        }
        cur += ch;
        curW += cw;
    }
    if (cur) {
        if (truncated) {
            cur = cur.slice(0, Math.max(1, cur.length - 1)) + "…";
        }
        lines.push(cur);
    }
    return lines;
}

function offlineCanvas(errorText, opts) {
    opts = opts || {};
    var message = opts.message || "";
    var mode = opts.mode || (opts.unconfigured ? "unconfigured" : (message ? "action" : "bridge"));
    var title;
    var sub;
    var steps;
    if (mode === "unconfigured") {
        title = "等待授权本机数据源";
        sub = "在插件设置里授权本机回环数据源后即可读取。";
        steps = [
            "1. 启动 P2425D 控制中心或 P2425D Bridge.exe",
            "2. 打开本插件设置，在「授权数据源」中确认本机地址",
            "3. 授权完成后返回本页，几秒内会自动刷新"
        ];
    } else if (mode === "monitor") {
        title = "显示器未响应";
        sub = errorText || "桥接在线，但没有读到显示器状态。";
        steps = [
            "1. 确认显示器已开机，OSD → 其他 → DDC/CI 处于开启状态",
            "2. 显示器尽量用 HDMI / DP 直连电脑，不经过扩展坞或转接器",
            "3. 显示器恢复后，本页会在几秒内自动刷新"
        ];
    } else if (mode === "parse") {
        title = "桥接返回异常";
        sub = "P2425D Bridge 返回了无法解析的数据。";
        steps = [
            "1. 请更新到最新版 P2425D Edge.exe 或 P2425D Bridge.exe",
            "2. 重启桥接程序后再打开本页",
            "3. 查看 39779 端口是否被其他程序占用"
        ];
    } else if (mode === "launching") {
        title = "正在启动桥接…";
        sub = "已请求岛仔启动本机应用，几秒后会自动刷新。";
        steps = [
            "1. 首次启动可能需要几秒",
            "2. 启动完成后本页会自动连接显示器",
            "3. 如果没有启动，请检查插件设置里的本机应用授权"
        ];
    } else if (mode === "action") {
        title = "写入没有送达";
        sub = message || "动作请求没有完成。";
        steps = [
            "1. 启动 P2425D 控制中心或 P2425D Edge.exe",
            "2. 或运行 P2425D Bridge.exe 并保持后台运行",
            "3. 确认显示器已开机，OSD → 其他 → DDC/CI 已开启"
        ];
    } else {
        title = "显示桥接未连接";
        sub = "岛仔没有收到 P2425D Bridge 的状态。";
        steps = [
            "1. 启动 P2425D 控制中心（最小化到托盘即可）",
            "2. 或运行 P2425D Edge.exe / P2425D Bridge.exe 并保持后台运行",
            "3. 确认显示器已开机，OSD → 其他 → DDC/CI 已开启"
        ];
    }

    var detail = truncate(errorText || "", 58);
    var launchApp = opts.mode === "bridge" ? opts.launchApp : null;
    var launcher = launchApp && !opts.launching ? launchApp : null;
    var showTip = mode === "bridge" && !opts.launching && !launcher && opts.supportsAppDrop === true;
    var height = 184;
    if (launcher) height = detail ? 224 : 206;
    else if (showTip) height = detail ? 200 : 184;

    var nodes = [
        { rect: [0, 0, W, height], r: 14, fill: "$card", stroke: "$track", width: 1 },
        { rect: [18, 24, 56, 36], r: 7, fill: "$track", stroke: "$text", width: 1.4 },
        { rect: [23, 29, 46, 25], r: 3, fill: "$card", stroke: "$track", width: 1 },
        { rect: [40, 60, 12, 5], r: 2, fill: "$text", opacity: 0.75 },
        { rect: [30, 65, 32, 3.5], r: 1.75, fill: "$muted" },
        { circle: [73, 49, 10], fill: "#FF6B6E" },
        { text: "!", at: [73, 53.5], size: 13, weight: 700, align: "center", fill: "#FFFFFF" },
        { text: title, at: [92, 38], size: 16, weight: 700, fill: "$text", max_width: 275 },
        { line: [18, 80, 369, 80], stroke: "$track", width: 1 }
    ];
    var subLines = wrapText(sub, 275, 11.5, 2);
    for (var i = 0; i < subLines.length; i++) {
        nodes.push({ text: subLines[i], at: [92, 57 + i * 16], size: 11.5, fill: "$muted", max_width: 275 });
    }
    for (var j = 0; j < steps.length; j++) {
        nodes.push({ text: steps[j], at: [20, 100 + j * 19], size: 11.5, fill: "$muted", max_width: 350 });
    }
    if (launcher) {
        var btnY = 152;
        nodes.push({
            rect: [20, btnY, 347, 36],
            r: 10,
            fill: "#4DA3FF",
            stroke: "#4DA3FF",
            width: 1,
            hit: { action: "launch-bridge" },
            hover: { hint: "启动已授权的本机应用" }
        });
        nodes.push({
            text: truncate("启动 " + String(launcher.name || "P2425D"), 28),
            at: [193.5, btnY + 23],
            size: 12.5,
            weight: 700,
            align: "center",
            fill: "#06131F",
            max_width: 333
        });
        if (detail) nodes.push({ text: detail, at: [20, 210], size: 10.5, fill: "$muted", max_width: 350 });
    } else if (showTip) {
        nodes.push({
            text: "把 P2425D Edge.exe 或 Bridge.exe 拖到本页，可在这里一键启动",
            at: [20, 158],
            size: 10.5,
            fill: "$muted",
            max_width: 350
        });
        if (detail) nodes.push({ text: detail, at: [20, 180], size: 10.5, fill: "$muted", max_width: 350 });
    } else if (detail) {
        nodes.push({ text: detail, at: [20, 164], size: 10.5, fill: "$muted", max_width: 350 });
    }
    return { height: height, nodes: nodes };
}

function offlineOutput(errorText, opts) {
    opts = opts || {};
    var mode = opts.mode || (opts.unconfigured ? "unconfigured" : (opts.message ? "action" : "bridge"));
    var titles = {
        unconfigured: "等待授权本机数据源",
        monitor: "显示器未响应",
        parse: "桥接返回异常",
        launching: "正在启动桥接…",
        action: "写入没有送达",
        bridge: "显示桥接未连接"
    };
    opts = Object.assign({}, opts, { mode: mode });
    return {
        status: { state: "offline", label: titles[mode] || "显示桥接未连接" },
        canvas: offlineCanvas(errorText, opts)
    };
}

// --------------------------------------------------------------------------- 渲染与动作

function render(input, override, opts) {
    opts = opts || {};
    var raw = parseRaw(input);
    var snap = normalize(override) || normalize(raw);
    var message = opts.message || "";
    if (!snap) {
        var src = input && input.source;
        var unconfigured = !src || src.status === "unconfigured";
        var mode = opts.mode;
        if (!mode) {
            if (unconfigured) mode = "unconfigured";
            else if (message) mode = "action";
            else if (raw && raw.parseError) mode = "parse";
            else if (raw && raw.ok === false && src && src.status === "ready") mode = "monitor";
            else mode = "bridge";
        }
        var errText = opts.errorText || (raw && raw.error) || "";
        var launchApp = opts.launchApp || (mode === "bridge" ? pickLaunchApp(input) : null);
        return offlineOutput(errText, {
            message: message,
            unconfigured: unconfigured,
            error: !!opts.error,
            mode: mode,
            launchApp: launchApp,
            launching: !!opts.launching,
            supportsAppDrop: input && input.supportsAppDrop === true
        });
    }
    var error = !!opts.error;
    var pending = !!opts.pending;
    var state = "succeeded";
    var label = "在线 · 亮度 " + Math.round(snap.brightness) + "%";
    if (pending) {
        state = "running";
        label = truncate(message || "正在写入显示器…", 40);
    } else if (error) {
        state = "error";
        label = truncate(message || "写入没有成功", 40);
    } else if (message) {
        label = truncate(message, 40);
    }
    var canvasMessage = pending ? (message || "正在写入显示器…") : message;
    var out = {
        status: {
            state: state,
            label: label,
            summary: "对比度 " + Math.round(snap.contrast) + "% · 锐度 " + Math.round(snap.sharpness) + " · " + (snap.preset_label || "—")
        },
        canvas: buildCanvas(snap, { message: canvasMessage, pending: pending, error: error })
    };
    if (Array.isArray(opts.actions) && opts.actions.length) {
        out.status.actions = opts.actions;
    }
    var pinned = buildPinned(snap, input);
    if (pinned) out.pinned = pinned;
    return out;
}

function requestFor(id) {
    if (VALUE_REQUESTS[id]) {
        return { action: VALUE_REQUESTS[id].action, delta: VALUE_REQUESTS[id].delta };
    }
    if (id.indexOf("preset-") === 0) {
        var pid = id.slice(7);
        if (/^[a-z0-9][a-z0-9-]{0,23}$/.test(pid)) return { action: "preset", id: pid };
        return null;
    }
    if (id.indexOf("scene-") === 0) {
        var sid = id.slice(6);
        for (var i = 0; i < SCENES.length; i++) {
            if (SCENES[i].id === sid) return { action: "scene", id: sid };
        }
    }
    return null;
}

function refresh(input) {
    return render(input, null, {});
}

function action(input) {
    var act = (input && input.action) || {};
    if (act.lastWrite) {
        var lw = act.lastWrite;
        var current = normalize(parseRaw(input));
        if (lw.error) {
            return render(input, current, { message: truncate(lw.error, 36), error: true, errorText: lw.error });
        }
        var body = lw.body;
        if (!body || typeof body !== "object") {
            return render(input, current, { message: "桥接收到无效回执", error: true, errorText: "POST /p2425d/action 没有返回 JSON 对象" });
        }
        var snap = normalize(body.snapshot) || current || normalize(body);
        var ok = body.ok !== false;
        if (!snap) {
            var err = body.error || body.message || "桥接没有返回显示器状态";
            return render(input, null, { message: truncate(err, 36), error: true, errorText: err });
        }
        var msg = typeof body.message === "string" && body.message ? body.message : (ok ? "已写入显示器" : "写入没有成功");
        return render(input, snap, { message: truncate(msg, 40), error: !ok });
    }

    var id = String(act.id || "");
    if (id === "launch-bridge") {
        var app = pickLaunchApp(input);
        if (!app) {
            return offlineOutput("", {
                mode: "bridge",
                supportsAppDrop: input && input.supportsAppDrop === true
            });
        }
        var launching = launchOutput(input, app, true);
        launching.launchApp = app.id;
        return launching;
    }

    var ask = /^input-ask-(\d+)$/.exec(id);
    if (ask) {
        var askCode = parseInt(ask[1], 10);
        var askNow = normalize(parseRaw(input));
        if (!askNow) return render(input, null, {});
        var askTarget = inputOptionByCode(askNow, askCode);
        if (!askTarget || askTarget.code === askNow.input_code) return render(input, askNow, {});
        return render(input, askNow, {
            message: "确认切换到 " + askTarget.label + "？",
            actions: [
                { id: "input-yes-" + askTarget.code, label: "确认切换" },
                { id: "input-no", label: "取消" }
            ]
        });
    }
    if (id === "input-no") return refresh(input);
    var yes = /^input-yes-(\d+)$/.exec(id);
    if (yes) {
        var yesCode = parseInt(yes[1], 10);
        var yesNow = normalize(parseRaw(input));
        if (!yesNow) return render(input, null, {});
        var yesTarget = inputOptionByCode(yesNow, yesCode);
        if (!yesTarget || yesTarget.code === yesNow.input_code) return render(input, yesNow, {});
        var out = render(input, yesNow, { pending: true, message: "正在切换到 " + yesTarget.label + "…" });
        out.request = { key: "action", method: "POST", body: { action: "input", code: yesTarget.code } };
        return out;
    }

    var req = requestFor(id);
    if (!req) return render(input, null, { message: "未识别的操作", error: true, errorText: "动作 ID：" + id });
    var now = normalize(parseRaw(input));
    if (!now) return render(input, null, {});
    var out = render(input, now, { pending: true });
    out.request = { key: "action", method: "POST", body: req };
    return out;
}
