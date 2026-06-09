"""平台适配层。

通过 ``get_platform()`` 自动选择当前操作系统对应的实现。
"""

from __future__ import annotations

import sys

from .base import Platform, WindowInfo


def get_platform() -> Platform:
    """根据当前操作系统返回对应的 Platform 实现。"""
    if sys.platform.startswith("win"):
        from .win import WinPlatform

        return WinPlatform()
    if sys.platform == "darwin":
        from .mac import MacPlatform

        return MacPlatform()
    raise RuntimeError(f"不支持的操作系统: {sys.platform}")


__all__ = ["Platform", "WindowInfo", "get_platform"]
