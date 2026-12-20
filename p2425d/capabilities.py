"""VESA MCCS 能力字符串解析与 Dell P2425D 语义表。

显示器通过 DDC/CI 的 CAPABILITIES 请求返回类似下面的字符串：

    (prot(monitor)type(LCD)model(P2425D)cmds(01 02 03)vcp(10 12 14(05 08 0B 0C)
     16 18 1A 60(0F 11) 87 DC(00 03 05) E2(00 02 04 0E 12 14))mccs_ver(2.1))

本模块把它解析成 {VCP 代码: 可选值列表}，再结合 P2425D 的实测语义构建界面所需的
预设、输入源、语言、范围等信息。所有值映射都来自 Dell P2425D 用户手册与真机实测。
"""
from __future__ import annotations

from dataclasses import dataclass, field

# 真机读取到的 P2425D 能力字符串。若个别转接器无法读取能力字符串（但 VCP 读写正常），
# 且设备名包含 P2425D，则用这份已知能力作为回退。
FALLBACK_P2425D_CAPS = (
    "(prot(monitor)type(LCD)model(P2425D)cmds(01 02 03 07 0C E3 F3)"
    "vcp(02 04 05 08 10 12 14(05 08 0B 0C) 16 18 1A 52 60(0F 11 ) 63() 87 "
    "AA(00 01 02 04 ) AC AE B2 B6 C8 C9 CA CC(02 0A 03 04 0E 09 0D 06 ) "
    "D6(01 04 05) DC(00 03 05 ) DF E0(03) E2(00 02 04 0E 12 14 ) F1 F2 FD)"
    "mswhql(1)asset_eep(40)mccs_ver(2.1))"
)

# 功能相关的 VCP 代码
VCP_BRIGHTNESS = 0x10
VCP_CONTRAST = 0x12
VCP_COLOR_PRESET = 0x14
VCP_RED_GAIN = 0x16
VCP_GREEN_GAIN = 0x18
VCP_BLUE_GAIN = 0x1A
VCP_INPUT = 0x60
VCP_SHARPNESS = 0x87
VCP_OSD_LANGUAGE = 0xCC
VCP_POWER = 0xD6
VCP_DISPLAY_MODE = 0xDC
VCP_PRESET_ACTIVE = 0xE2
VCP_FACTORY_RESET = 0x04
VCP_RESET_LUMINANCE = 0x05
VCP_RESET_COLOR = 0x08

CONTINUOUS_CODES = (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_SHARPNESS,
    VCP_RED_GAIN,
    VCP_GREEN_GAIN,
    VCP_BLUE_GAIN,
)

# 初始连接、自动刷新和手动刷新时读取的状态代码
CORE_STATE_CODES = (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_SHARPNESS,
    VCP_RED_GAIN,
    VCP_GREEN_GAIN,
    VCP_BLUE_GAIN,
    VCP_COLOR_PRESET,
    VCP_DISPLAY_MODE,
    VCP_PRESET_ACTIVE,
    VCP_INPUT,
    VCP_OSD_LANGUAGE,
    VCP_POWER,
)
QUICK_REFRESH_CODES = (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_SHARPNESS,
    VCP_RED_GAIN,
    VCP_GREEN_GAIN,
    VCP_BLUE_GAIN,
    VCP_INPUT,
    VCP_PRESET_ACTIVE,
)
INFO_CODES = (0xDF, 0xB6, 0xC0, 0xAC, 0xAE, 0xC8, 0xC9)


class CapabilityParseError(ValueError):
    """能力字符串格式无法识别。"""


@dataclass(frozen=True)
class ParsedCapabilities:
    raw: str
    prot: str
    model: str
    panel_type: str
    mccs_ver: str
    cmds: tuple[int, ...]
    vcp: dict[int, tuple[int, ...] | None]


@dataclass(frozen=True)
class PresetItem:
    id: str
    label: str
    en: str
    write_code: int
    write_value: int
    e2_value: int


@dataclass(frozen=True)
class InputOption:
    code: int
    label: str
    detail: str
    icon: str


@dataclass(frozen=True)
class Option:
    value: int
    label: str


@dataclass(frozen=True)
class FeatureRange:
    minimum: int
    maximum: int
    step: int = 1
    calibrated: bool = False


@dataclass
class MonitorInfo:
    model: str
    display_name: str
    description: str
    device_name: str
    primary: bool
    is_dell: bool
    is_p2425d: bool
    caps_raw: str
    caps: dict[int, tuple[int, ...] | None]
    presets: list[PresetItem]
    inputs: list[InputOption]
    languages: list[Option]
    power_modes: list[Option]
    timing: tuple[int, int, int] | None
    mccs_ver: str
    panel_type: str
    fallback_caps: bool = False
    preset_by_e2: dict[int, PresetItem] = field(default_factory=dict)

    def __post_init__(self) -> None:
        mapping: dict[int, PresetItem] = {}
        for item in self.presets:
            mapping.setdefault(item.e2_value, item)
        self.preset_by_e2 = mapping

    def has(self, code: int) -> bool:
        return code in self.caps

    def values(self, code: int) -> tuple[int, ...]:
        return self.caps.get(code) or ()

    def preset(self, preset_id: str | None) -> PresetItem | None:
        if not preset_id:
            return None
        for item in self.presets:
            if item.id == preset_id:
                return item
        return None

    @property
    def signature(self) -> tuple:
        return (
            self.model,
            self.description,
            self.device_name,
            self.caps_raw,
            self.timing,
            self.fallback_caps,
        )

    @property
    def is_writable(self) -> bool:
        return self.is_dell

    @property
    def has_merged_presets(self) -> bool:
        return bool(self.presets)


# --------------------------------------------------------------------------- 解析


def _tokenize(text: str) -> list[str]:
    return text.replace("(", " ( ").replace(")", " ) ").split()


def _parse_expr(tokens: list[str], pos: int):
    if pos >= len(tokens):
        raise CapabilityParseError("能力字符串意外结束")
    tok = tokens[pos]
    if tok == "(":
        items = []
        pos += 1
        while pos < len(tokens) and tokens[pos] != ")":
            expr, pos = _parse_expr(tokens, pos)
            items.append(expr)
        if pos >= len(tokens):
            raise CapabilityParseError("能力字符串括号不匹配")
        return items, pos + 1
    if tok == ")":
        raise CapabilityParseError("能力字符串括号不匹配")
    return tok, pos + 1


def _first_scalar(expr, default: str = "") -> str:
    if isinstance(expr, list):
        for item in expr:
            if isinstance(item, str):
                return item
        return default
    return str(expr) if expr is not None else default


def _hex_int(value: str) -> int:
    try:
        return int(value, 16)
    except (TypeError, ValueError) as exc:
        raise CapabilityParseError(f"无效的十六进制值：{value!r}") from exc


def parse_capabilities(raw: str) -> ParsedCapabilities:
    """解析 CAPABILITIES 回复字符串。"""
    text = (raw or "").strip()
    if not text:
        raise CapabilityParseError("能力字符串为空")
    tokens = _tokenize(text)
    try:
        expr, pos = _parse_expr(tokens, 0)
    except IndexError as exc:
        raise CapabilityParseError("能力字符串格式错误") from exc
    if not isinstance(expr, list):
        raise CapabilityParseError("能力字符串缺少顶层括号")

    top: dict[str, object] = {}
    i = 0
    while i < len(expr):
        key = expr[i]
        if isinstance(key, str):
            if i + 1 < len(expr) and isinstance(expr[i + 1], list):
                top[key] = expr[i + 1]
                i += 2
                continue
            top[key] = True
        i += 1

    vcp_expr = top.get("vcp")
    if not isinstance(vcp_expr, list):
        raise CapabilityParseError("能力字符串中没有 vcp(...) 列表")

    vcp: dict[int, tuple[int, ...] | None] = {}
    i = 0
    while i < len(vcp_expr):
        tok = vcp_expr[i]
        if isinstance(tok, str):
            code = _hex_int(tok)
            if i + 1 < len(vcp_expr) and isinstance(vcp_expr[i + 1], list):
                vals = tuple(_hex_int(v) for v in vcp_expr[i + 1] if isinstance(v, str))
                vcp[code] = vals
                i += 2
                continue
            vcp[code] = None
        i += 1

    if not vcp:
        raise CapabilityParseError("能力字符串的 vcp(...) 为空")

    cmds_expr = top.get("cmds")
    cmds: list[int] = []
    if isinstance(cmds_expr, list):
        for item in cmds_expr:
            if isinstance(item, str):
                try:
                    cmds.append(_hex_int(item))
                except CapabilityParseError:
                    pass

    return ParsedCapabilities(
        raw=text,
        prot=_first_scalar(top.get("prot", "")),
        model=_first_scalar(top.get("model", "")),
        panel_type=_first_scalar(top.get("type", "")),
        mccs_ver=_first_scalar(top.get("mccs_ver", "")),
        cmds=tuple(cmds),
        vcp=vcp,
    )


# --------------------------------------------------------------------------- 预设、输入源、语言、电源

# (id, 中文名, 英文名, 写回后 E2 应读到的值)
_DC_CATALOG: dict[int, tuple[str, str, str, int]] = {
    0x00: ("standard", "标准", "Standard", 0x00),
    0x02: ("multimedia", "多媒体", "Multimedia", 0x01),
    0x03: ("movie", "电影", "Movie", 0x02),
    0x04: ("nature", "自然", "Nature", 0x03),
    0x05: ("game", "游戏", "Game", 0x04),
    0x06: ("sport", "运动", "Sport", 0x05),
}

_TEMP_CATALOG: dict[int, tuple[str, str, str, int]] = {
    0x01: ("srgb", "sRGB", "sRGB", 0x0B),
    0x04: ("5000k", "5000K", "5000K", 0x0C),
    # 6500K 在 P2425D 上就是“标准”模式（两者 E2 都读回 0x00）
    0x05: ("6500k", "标准", "6500K", 0x00),
    0x06: ("7500k", "7500K", "7500K", 0x10),
    0x08: ("cool", "冷色", "Cool · 9300K", 0x12),
    0x09: ("10000k", "10000K", "10000K", 0x13),
    0x0B: ("warm", "暖色", "Warm · 5700K", 0x0E),
    0x0C: ("custom", "自定义", "Custom Color", 0x14),
}

_PRESET_RANK: dict[str, float] = {
    "standard": 0,
    "multimedia": 1,
    "movie": 1.5,
    "nature": 2,
    "game": 2.2,
    "sport": 2.4,
    "srgb": 2.6,
    "5000k": 2.8,
    "6500k": 2.9,
    "7500k": 3.1,
    "warm": 3,
    "cool": 4,
    "10000k": 4.1,
    "custom": 5,
}


def build_presets(caps: dict[int, tuple[int, ...] | None]) -> list[PresetItem]:
    """把 0xDC（图像模式）与 0x14（色温）合并成 OSD 里那一个“预设模式”列表。

    只有两者都被显示器声明时才合并（与 Dell 软件行为一致）。0xE2 是只读寄存器，
    用来判断当前处于哪个预设。
    """
    dc_values = caps.get(VCP_DISPLAY_MODE)
    temp_values = caps.get(VCP_COLOR_PRESET)
    if not dc_values or not temp_values:
        return []

    items: dict[str, PresetItem] = {}
    used_labels: set[str] = set()

    def add_from(catalog: dict[int, tuple[str, str, str, int]], write_code: int, values) -> None:
        for value in values:
            meta = catalog.get(value)
            if not meta:
                continue
            pid, label, en, e2 = meta
            if pid in items or label in used_labels:
                continue
            items[pid] = PresetItem(pid, label, en, write_code, value, e2)
            used_labels.add(label)

    add_from(_DC_CATALOG, VCP_DISPLAY_MODE, dc_values)
    # 先处理色温项，保证“标准 / 暖色 / 冷色 / 自定义”的展示顺序符合说明书。
    add_from(_TEMP_CATALOG, VCP_COLOR_PRESET, temp_values)

    ordered = sorted(items.values(), key=lambda it: (_PRESET_RANK.get(it.id, 9), it.write_code, it.write_value))
    return ordered


_INPUT_CATALOG: dict[int, tuple[str, str]] = {
    0x01: ("VGA", "vga"),
    0x03: ("DVI-D", "dvi"),
    0x0F: ("DisplayPort", "dp"),
    0x10: ("DisplayPort 2", "dp"),
    0x11: ("HDMI", "hdmi"),
    0x12: ("HDMI 2", "hdmi"),
    0x1B: ("USB-C", "usbc"),
    0x1C: ("USB-C 2", "usbc"),
    0x1D: ("USB-C 3", "usbc"),
    0x1E: ("USB-C 4", "usbc"),
}

_INPUT_ORDER = [0x0F, 0x11, 0x01, 0x03, 0x10, 0x12, 0x1B, 0x1C, 0x1D, 0x1E]


def build_inputs(caps: dict[int, tuple[int, ...] | None], is_p2425d: bool) -> list[InputOption]:
    values = caps.get(VCP_INPUT) or ()
    by_code = {v: i for i, v in enumerate(_INPUT_ORDER)}

    def detail(code: int) -> str:
        if is_p2425d:
            if code == 0x0F:
                return "DP 1.4 · 最高 2560 × 1440 @ 100 Hz"
            if code == 0x11:
                return "HDMI · 最高 2560 × 1440 @ 100 Hz"
        return {
            0x0F: "DisplayPort 1",
            0x11: "HDMI 1",
            0x01: "VGA",
            0x03: "DVI-D",
            0x1B: "USB-C",
        }.get(code, f"VCP 0x{code:02X}")

    options = []
    for value in sorted(set(values), key=lambda v: (by_code.get(v, 99), v)):
        label, icon = _INPUT_CATALOG.get(value, (f"输入源 0x{value:02X}", "plug"))
        options.append(InputOption(value, label, detail(value), icon))
    return options


_LANGUAGE_CATALOG: dict[int, str] = {
    0x01: "繁體中文",
    0x02: "English",
    0x03: "Français",
    0x04: "Deutsch",
    0x05: "Italiano",
    0x06: "日本語",
    0x07: "한국어",
    0x08: "Português",
    0x09: "Русский",
    0x0A: "Español",
    0x0B: "Svenska",
    0x0C: "Türkçe",
    0x0D: "简体中文",
    0x0E: "Português (Brasil)",
}

_LANGUAGE_ORDER = [0x0D, 0x02, 0x06, 0x03, 0x04, 0x0A, 0x09, 0x0E, 0x01, 0x05, 0x07, 0x08, 0x0B, 0x0C]


def build_languages(caps: dict[int, tuple[int, ...] | None]) -> list[Option]:
    values = caps.get(VCP_OSD_LANGUAGE) or ()
    by_value = {v: i for i, v in enumerate(_LANGUAGE_ORDER)}
    ordered = sorted(set(values), key=lambda v: (by_value.get(v, 99), v))
    return [Option(v, _LANGUAGE_CATALOG.get(v, f"语言 0x{v:02X}")) for v in ordered]


_POWER_CATALOG: dict[int, str] = {0x01: "开启", 0x04: "待机", 0x05: "关机"}
_POWER_ORDER = [0x01, 0x04, 0x05]


def build_power_modes(caps: dict[int, tuple[int, ...] | None]) -> list[Option]:
    values = caps.get(VCP_POWER) or ()
    by_value = {v: i for i, v in enumerate(_POWER_ORDER)}
    ordered = sorted(set(values), key=lambda v: (by_value.get(v, 99), v))
    return [Option(v, _POWER_CATALOG.get(v, f"模式 0x{v:02X}")) for v in ordered]


def build_monitor_info(
    parsed: ParsedCapabilities,
    *,
    description: str,
    device_name: str,
    primary: bool,
    timing: tuple[int, int, int] | None,
    fallback_caps: bool = False,
) -> MonitorInfo:
    model = (parsed.model or "").strip()
    desc_upper = (description or "").upper()
    is_p2425d = model.upper() == "P2425D" or "P2425D" in desc_upper
    is_dell = "DELL" in desc_upper.split("(")[0] or "DELL" in desc_upper or is_p2425d
    if is_p2425d:
        display_name = "DELL P2425D"
    else:
        cleaned = (description or "").replace("_", " ").strip()
        display_name = cleaned or model or "未知显示器"
    caps = parsed.vcp
    return MonitorInfo(
        model=model or ("P2425D" if is_p2425d else "Unknown"),
        display_name=display_name,
        description=description,
        device_name=device_name,
        primary=primary,
        is_dell=is_dell,
        is_p2425d=is_p2425d,
        caps_raw=parsed.raw,
        caps=caps,
        presets=build_presets(caps),
        inputs=build_inputs(caps, is_p2425d),
        languages=build_languages(caps),
        power_modes=build_power_modes(caps),
        timing=timing,
        mccs_ver=parsed.mccs_ver,
        panel_type=parsed.panel_type or "LCD",
        fallback_caps=fallback_caps,
    )


# --------------------------------------------------------------------------- 范围、解码与说明


def feature_range(info: MonitorInfo, code: int, reported_max: int) -> FeatureRange:
    """返回连续控制的有效范围与步进。

    P2425D 的 DDC 范围比 OSD 窄：对比度下限 25、RGB 增益下限 30、锐度按 10 步进。
    这些限制都在真机上验证过，所以界面只提供真实可写入的值，避免拖动后“跳回去”。
    """
    reported = max(int(reported_max or 0), 1)
    if info.is_p2425d:
        if code == VCP_CONTRAST:
            return FeatureRange(25, max(reported, 25), 1, True)
        if code in (VCP_RED_GAIN, VCP_GREEN_GAIN, VCP_BLUE_GAIN):
            return FeatureRange(30, max(reported, 30), 1, True)
        if code == VCP_SHARPNESS:
            return FeatureRange(0, reported, 10, True)
    return FeatureRange(0, reported, 1, False)


def clamp_snap(value: float | int, rng: FeatureRange) -> int:
    """把数值限制到范围内并吸附到最近的合法步进。"""
    v = int(round(float(value)))
    v = max(rng.minimum, min(rng.maximum, v))
    if rng.step > 1:
        # 半数向上取整（真机：锐度 5 → 10、55 → 60），不用银行家舍入。
        import math

        steps = math.floor((v - rng.minimum) / rng.step + 0.5)
        v = rng.minimum + steps * rng.step
        if v > rng.maximum:
            v = rng.minimum + ((rng.maximum - rng.minimum) // rng.step) * rng.step
    return max(rng.minimum, min(rng.maximum, v))


def decode_input(raw: int, info: MonitorInfo) -> int:
    """从 0x60 的读数解出当前输入源。

    P2425D 的 0x60 会把当前与目标输入源打包成一个 16 位值（HDMI 读作 0x1111），
    因此先看低字节，再看高字节，取一个在能力列表中的值。
    """
    advertised = {opt.code for opt in info.inputs}
    low = raw & 0xFF
    high = (raw >> 8) & 0xFF
    if low in advertised:
        return low
    if high in advertised:
        return high
    return low if low else high


def input_label(info: MonitorInfo, code: int | None) -> str:
    if code is None:
        return "—"
    for opt in info.inputs:
        if opt.code == code:
            return opt.label
    return f"0x{code:02X}"


def language_label(info: MonitorInfo, value: int | None) -> str:
    if value is None:
        return "—"
    for opt in info.languages:
        if opt.value == value:
            return opt.label
    return f"0x{value:02X}"


def power_label(info: MonitorInfo, value: int | None) -> str:
    if value is None:
        return "—"
    for opt in info.power_modes:
        if opt.value == value:
            return opt.label
    return f"0x{value:02X}"


def format_vcp_version(value: int) -> str:
    """0xDF 返回的 MCCS 版本，例如 0x0201 -> 2.1。"""
    return f"{(value >> 8) & 0xFF}.{value & 0xFF}"


def describe_range(rng: FeatureRange) -> str:
    if rng.step > 1:
        return f"{rng.minimum}–{rng.maximum} · 步进 {rng.step}"
    return f"{rng.minimum}–{rng.maximum}"


# --------------------------------------------------------------------------- 诊断表


@dataclass(frozen=True)
class VcpDoc:
    code: int
    name: str
    access: str  # 读写 / 只读 / 写入
    note: str = ""


VCP_DOCS: dict[int, VcpDoc] = {
    0x10: VcpDoc(0x10, "亮度", "读写", "背光亮度，写入后回读验证"),
    0x12: VcpDoc(0x12, "对比度", "读写", "P2425D 的 DDC 下限为 25"),
    0x87: VcpDoc(0x87, "锐度", "读写", "按 10 吸附，例如 55 → 60"),
    0x16: VcpDoc(0x16, "红色增益", "读写", "会切换到自定义预设，下限 30"),
    0x18: VcpDoc(0x18, "绿色增益", "读写", "会切换到自定义预设，下限 30"),
    0x1A: VcpDoc(0x1A, "蓝色增益", "读写", "会切换到自定义预设，下限 30"),
    0x14: VcpDoc(0x14, "色温预设", "读写", "6500K / 暖色 / 冷色 / 自定义"),
    0xDC: VcpDoc(0xDC, "图像模式", "读写", "标准 / 电影 / 游戏"),
    0xE2: VcpDoc(0xE2, "当前预设指示", "只读", "只读寄存器，写入会被面板忽略"),
    0x60: VcpDoc(0x60, "输入源", "读写", "0x0F = DisplayPort，0x11 = HDMI"),
    0xCC: VcpDoc(0xCC, "OSD 语言", "读写", "显示器菜单语言"),
    0xD6: VcpDoc(0xD6, "电源模式", "读写", "待机或关机后需按电源键唤醒"),
    0xDF: VcpDoc(0xDF, "MCCS 版本", "只读", ""),
    0xB6: VcpDoc(0xB6, "显示技术", "只读", "3 = LCD"),
    0xAC: VcpDoc(0xAC, "行频", "只读", "单位 0.01 kHz"),
    0xAE: VcpDoc(0xAE, "场频", "只读", "单位 0.01 Hz"),
    0xC0: VcpDoc(0xC0, "使用时长", "只读", "单位：小时"),
    0xC8: VcpDoc(0xC8, "控制器", "只读", ""),
    0xC9: VcpDoc(0xC9, "固件版本", "只读", ""),
    0x04: VcpDoc(0x04, "恢复出厂设置", "写入", "写 0x01 执行，不可回读"),
    0x05: VcpDoc(0x05, "重置亮度 / 对比度", "写入", "写 0x01 执行，不可回读"),
    0x08: VcpDoc(0x08, "重置颜色", "写入", "写 0x01 执行，不可回读"),
}

_DIAGNOSTIC_ORDER = (
    0x10, 0x12, 0x87, 0x16, 0x18, 0x1A,
    0x14, 0xDC, 0xE2,
    0x60, 0xCC, 0xD6,
    0xDF, 0xB6, 0xAC, 0xAE, 0xC0, 0xC8, 0xC9,
    0x04, 0x05, 0x08,
)


def diagnostic_codes(info: MonitorInfo) -> list[int]:
    """诊断页显示的 VCP 行（只显示显示器能力字符串里声明的代码）。"""
    return [code for code in _DIAGNOSTIC_ORDER if info.has(code)]


def describe_diagnostic(info: MonitorInfo, code: int, current: int | None, maximum: int | None) -> tuple[str, str, str, str]:
    """返回 (名称, 当前值文本, 范围文本, 权限)。current 为 None 表示未读取成功。"""
    doc = VCP_DOCS.get(code, VcpDoc(code, f"VCP 0x{code:02X}", "只读"))
    if doc.access == "写入":
        return doc.name, "—", "命令", doc.access

    if current is None:
        return doc.name, "—", "—", doc.access

    caps_vals = info.values(code)

    if code == VCP_BRIGHTNESS:
        rng = feature_range(info, code, maximum or 100)
        return doc.name, str(current), describe_range(rng), doc.access
    if code == VCP_CONTRAST:
        rng = feature_range(info, code, maximum or 100)
        return doc.name, str(current), describe_range(rng), doc.access
    if code == VCP_SHARPNESS:
        rng = feature_range(info, code, maximum or 100)
        return doc.name, str(current), describe_range(rng), doc.access
    if code in (VCP_RED_GAIN, VCP_GREEN_GAIN, VCP_BLUE_GAIN):
        rng = feature_range(info, code, maximum or 100)
        return doc.name, str(current), describe_range(rng), doc.access
    if code in (VCP_COLOR_PRESET, VCP_DISPLAY_MODE):
        return doc.name, f"0x{current:02X}", " ".join(f"0x{v:02X}" for v in caps_vals) or "—", doc.access
    if code == VCP_PRESET_ACTIVE:
        item = info.preset_by_e2.get(current)
        cur_text = f"0x{current:02X} · {item.label}" if item else f"0x{current:02X}"
        return doc.name, cur_text, " ".join(f"0x{v:02X}" for v in caps_vals) or "—", doc.access
    if code == VCP_INPUT:
        decoded = decode_input(current, info)
        return doc.name, f"{input_label(info, decoded)} (0x{current:04X})", " / ".join(o.label for o in info.inputs) or "—", doc.access
    if code == VCP_OSD_LANGUAGE:
        return doc.name, language_label(info, current), f"{len(info.languages)} 种语言", doc.access
    if code == VCP_POWER:
        return doc.name, power_label(info, current), " / ".join(o.label for o in info.power_modes) or "—", doc.access
    if code == 0xDF:
        return doc.name, format_vcp_version(current), "—", doc.access
    if code == 0xB6:
        tech = {3: "LCD", 2: "CRT", 1: "Other"}.get(current, f"{current}")
        return doc.name, tech, "—", doc.access
    if code == 0xAC:
        return doc.name, f"{current / 100:.2f} kHz", "—", doc.access
    if code == 0xAE:
        return doc.name, f"{current / 100:.2f} Hz", "—", doc.access
    if code == 0xC0:
        return doc.name, f"{current} 小时", "—", doc.access
    if code in (0xC8, 0xC9):
        return doc.name, f"0x{current:04X}", "—", doc.access
    return doc.name, f"0x{current:02X}", "—", doc.access
