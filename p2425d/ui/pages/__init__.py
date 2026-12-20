"""页面导出与导航元数据。"""
from __future__ import annotations

from .color import ColorPage
from .diagnostics import DiagnosticsPage
from .overview import OverviewPage
from .picture import PicturePage
from .scenes import ScenesPage
from .system import SystemPage

PAGE_ORDER = ["overview", "picture", "color", "scenes", "system", "diagnostics"]

# key: (eyebrow, 标题, 副标题, 导航图标)
PAGE_META: dict[str, tuple[str, str, str, str]] = {
    "overview": (
        "OVERVIEW · DELL P2425D",
        "概览",
        "通过 DDC/CI 直接控制显示器的硬件参数，所有数值均从显示器回读。",
        "overview",
    ),
    "picture": (
        "PICTURE",
        "画面",
        "调整亮度、对比度与锐度。每次写入后都会等待面板处理并回读确认。",
        "picture",
    ),
    "color": (
        "COLOR",
        "色彩",
        "在六个 OSD 预设之间切换，或在自定义模式下微调 RGB 三通道增益。",
        "palette",
    ),
    "scenes": (
        "SCENES",
        "场景",
        "把一组画面参数保存成一键切换的场景；内置四组常用组合，也可以保存自己的。",
        "scenes",
    ),
    "system": (
        "INPUT & SYSTEM",
        "输入与系统",
        "切换输入源、OSD 语言与电源模式；可能中断画面的操作都会先向你确认。",
        "input",
    ),
    "diagnostics": (
        "DIAGNOSTICS",
        "诊断与信息",
        "查看显示器身份、实时 VCP 读数与能力字符串，并导出诊断文件。",
        "diagnostics",
    ),
}

PAGE_CLASSES = {
    "overview": OverviewPage,
    "picture": PicturePage,
    "color": ColorPage,
    "scenes": ScenesPage,
    "system": SystemPage,
    "diagnostics": DiagnosticsPage,
}

__all__ = ["PAGE_ORDER", "PAGE_META", "PAGE_CLASSES", "OverviewPage", "PicturePage", "ColorPage", "ScenesPage", "SystemPage", "DiagnosticsPage"]
