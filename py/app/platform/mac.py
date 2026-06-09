"""macOS 平台适配（开发期使用，能力够主流程跑通即可）。

依赖：pyobjc 自带的 Quartz / AppKit（macOS 上通常已存在）。
若未安装也不会让 import 失败——所有原生调用都在方法内 import。
"""

from __future__ import annotations

import re
from typing import List, Optional

from .base import WindowInfo


class MacPlatform:
    name = "macos"

    def enable_dpi_awareness(self) -> None:
        # macOS 上由系统统一处理高 DPI，无需特殊设置。
        return

    # ---------- 内部 ----------
    @staticmethod
    def _list_raw_windows():
        """调用 Quartz 拿到所有 on-screen 窗口字典列表。"""
        try:
            from Quartz import (
                CGWindowListCopyWindowInfo,
                kCGWindowListOptionOnScreenOnly,
                kCGNullWindowID,
            )
        except ImportError:
            return []
        return CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly, kCGNullWindowID
        ) or []

    @staticmethod
    def _raw_to_info(w) -> Optional[WindowInfo]:
        title = w.get("kCGWindowName") or ""
        owner = w.get("kCGWindowOwnerName") or ""
        # 没有标题的窗口大多是系统栏 / Dock 之类，跳过
        if not title and not owner:
            return None
        bounds = w.get("kCGWindowBounds") or {}
        try:
            left = int(bounds.get("X", 0))
            top = int(bounds.get("Y", 0))
            width = int(bounds.get("Width", 0))
            height = int(bounds.get("Height", 0))
        except Exception:
            return None
        if width <= 1 or height <= 1:
            return None
        return WindowInfo(
            handle=(int(w.get("kCGWindowOwnerPID", 0)),
                    int(w.get("kCGWindowNumber", 0))),
            title=title or owner,
            process=owner,
            left=left,
            top=top,
            width=width,
            height=height,
        )

    # ---------- 公共接口 ----------
    def list_windows(self) -> List[WindowInfo]:
        infos: List[WindowInfo] = []
        for w in self._list_raw_windows():
            info = self._raw_to_info(w)
            if info is not None:
                infos.append(info)
        return infos

    def get_window_info(self, handle: object) -> Optional[WindowInfo]:
        if not isinstance(handle, tuple) or len(handle) != 2:
            return None
        pid, win_no = handle
        for w in self._list_raw_windows():
            if (
                int(w.get("kCGWindowOwnerPID", -1)) == pid
                and int(w.get("kCGWindowNumber", -1)) == win_no
            ):
                return self._raw_to_info(w)
        return None

    def find_window(
        self,
        title_pattern: str = "",
        process: str = "",
    ) -> Optional[WindowInfo]:
        pat = re.compile(title_pattern) if title_pattern else None
        for info in self.list_windows():
            if pat and not pat.search(info.title):
                continue
            if process and info.process.lower() != process.lower():
                continue
            return info
        return None

    def activate_window(self, handle: object) -> bool:
        # 在 macOS 上把任意窗口前置比较麻烦，这里只激活其所属进程，
        # 已经够用于本地开发期验证。
        if not isinstance(handle, tuple) or len(handle) != 2:
            return False
        pid, _ = handle
        try:
            from AppKit import NSRunningApplication, NSApplicationActivateIgnoringOtherApps

            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
            if app is None:
                return False
            app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
            return True
        except Exception:
            return False
