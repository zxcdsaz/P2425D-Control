"""P2425D Bridge 独立命令行入口（供岛仔插件在后台读取/控制显示器）。"""
from __future__ import annotations

import sys

from p2425d.bridge import main

if __name__ == "__main__":
    sys.exit(main())
