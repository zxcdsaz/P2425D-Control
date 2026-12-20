"""场景预设：把亮度、对比度、锐度和色彩预设打包成一次写入。"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .capabilities import MonitorInfo


@dataclass
class Scene:
    id: str
    name: str
    description: str
    icon: str
    accent: str
    brightness: int
    contrast: int
    sharpness: int
    preset_id: str
    builtin: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Scene":
        return cls(
            id=str(data.get("id", "")),
            name=str(data.get("name", "自定义场景")),
            description=str(data.get("description", "")),
            icon=str(data.get("icon", "bookmark")),
            accent=str(data.get("accent", "teal")),
            brightness=int(data.get("brightness", 50)),
            contrast=int(data.get("contrast", 50)),
            sharpness=int(data.get("sharpness", 50)),
            preset_id=str(data.get("preset_id", "standard")),
            builtin=bool(data.get("builtin", False)),
        )


# 内置场景的数值都落在 P2425D 的实际可写范围内（对比度 >= 25，锐度为 10 的倍数）。
BUILTIN_SCENES: list[Scene] = [
    Scene(
        id="office",
        name="日间办公",
        description="明亮清晰，适合白天处理文档、表格与网页。",
        icon="sun",
        accent="amber",
        brightness=70,
        contrast=60,
        sharpness=50,
        preset_id="standard",
        builtin=True,
    ),
    Scene(
        id="reading",
        name="阅读时光",
        description="暖色温配合稍高的锐度，长时间阅读更轻松。",
        icon="book",
        accent="green",
        brightness=42,
        contrast=50,
        sharpness=60,
        preset_id="warm",
        builtin=True,
    ),
    Scene(
        id="cinema",
        name="影音之夜",
        description="电影预设与更高对比度，保留暗部细节与氛围。",
        icon="film",
        accent="violet",
        brightness=55,
        contrast=65,
        sharpness=50,
        preset_id="movie",
        builtin=True,
    ),
    Scene(
        id="night",
        name="深夜护眼",
        description="低亮度与暖色温，减少夜间屏幕的刺眼感。",
        icon="moon",
        accent="blue",
        brightness=22,
        contrast=45,
        sharpness=40,
        preset_id="warm",
        builtin=True,
    ),
]

BUILTIN_BY_ID: dict[str, Scene] = {scene.id: scene for scene in BUILTIN_SCENES}


def preset_label(info: MonitorInfo, preset_id: str | None) -> str:
    item = info.preset(preset_id)
    return item.label if item else "—"


def scene_summary(scene: Scene, info: MonitorInfo) -> str:
    """用于卡片和提示的一行参数摘要。"""
    parts = [
        f"亮度 {scene.brightness}",
        f"对比度 {scene.contrast}",
        f"锐度 {scene.sharpness}",
        preset_label(info, scene.preset_id),
    ]
    return " · ".join(parts)


def scene_matches(scene: Scene, state) -> bool:
    """当前状态是否与场景一致（仅比较 P2425D 的四个可写参数）。"""
    if state is None:
        return False
    return (
        state.brightness == scene.brightness
        and state.contrast == scene.contrast
        and state.sharpness == scene.sharpness
        and state.preset_id == scene.preset_id
    )


def make_custom_scene(name: str, state, info: MonitorInfo, existing_ids: set[str]) -> Scene:
    """根据当前显示器状态创建自定义场景。"""
    presets = {p.id: p.label for p in info.presets}
    preset_id = state.preset_id or (info.presets[0].id if info.presets else "standard")
    bright = state.brightness if state.brightness is not None else 50
    contrast = state.contrast if state.contrast is not None else 50
    sharp = state.sharpness if state.sharpness is not None else 50
    summary = f"亮度 {bright} · 对比度 {contrast} · 锐度 {sharp} · {presets.get(preset_id, '—')}"
    index = 1
    while f"custom-{index}" in existing_ids:
        index += 1
    return Scene(
        id=f"custom-{index}",
        name=name.strip() or f"自定义场景 {index}",
        description=summary + "（保存于当前设置）",
        icon="bookmark",
        accent="teal",
        brightness=bright,
        contrast=contrast,
        sharpness=sharp,
        preset_id=preset_id,
        builtin=False,
    )
