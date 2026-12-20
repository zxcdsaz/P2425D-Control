"""资源路径辅助：同时兼容源码运行与 PyInstaller 单文件打包。"""
from __future__ import annotations

import sys
from pathlib import Path


def project_root() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return Path(bundled)
    return Path(__file__).resolve().parents[1]


def asset_path(*parts: str) -> Path:
    return project_root().joinpath("assets", *parts)
