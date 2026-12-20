"""本地设置存储：自定义场景、上次页面、窗口几何信息。"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from . import APP_ID


def default_config_dir() -> Path:
    base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / APP_ID
    return Path.home() / f".{APP_ID.lower()}"


class AppStore:
    """非常小的 JSON 配置存储，不写注册表，方便备份与排查。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_config_dir() / "settings.json"
        self.data: dict = {}
        self.load()

    def load(self) -> None:
        try:
            raw = self.path.read_text(encoding="utf-8")
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                self.data = loaded
        except (OSError, ValueError):
            self.data = {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(self.data, ensure_ascii=False, indent=2)
            fd, temp_name = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=str(self.path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(text)
                os.replace(temp_name, self.path)
            except Exception:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
                raise
        except OSError:
            # 设置保存失败不应影响主功能。
            pass

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        self.data[key] = value
        self.save()
