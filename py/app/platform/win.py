"""Windows 平台适配。

依赖：pywin32, pygetwindow。
本文件中所有 win32 相关 import 都在函数体内进行，便于在 macOS 上 import 整个包时不报错。
"""

from __future__ import annotations

import re
from typing import List, Optional

from .base import WindowInfo


class WinPlatform:
    name = "windows"

    # ---------- DPI ----------
    def enable_dpi_awareness(self) -> None:
        import ctypes

        # 优先使用 Per-Monitor V2，失败则降级到 System DPI Aware
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    # ---------- 内部工具 ----------
    @staticmethod
    def _process_name(hwnd: int) -> str:
        try:
            import win32process
            import psutil  # 可选依赖；没装就退回空字符串

            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            return psutil.Process(pid).name()
        except Exception:
            return ""

    @staticmethod
    def _hwnd_to_info(hwnd: int) -> Optional[WindowInfo]:
        import win32gui

        if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
            return None
        title = win32gui.GetWindowText(hwnd) or ""
        if not title:
            return None
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        except Exception:
            return None
        return WindowInfo(
            handle=hwnd,
            title=title,
            process=WinPlatform._process_name(hwnd),
            left=left,
            top=top,
            width=right - left,
            height=bottom - top,
        )

    # ---------- 公共接口 ----------
    def list_windows(self) -> List[WindowInfo]:
        import win32gui

        results: List[WindowInfo] = []

        def _cb(hwnd, _):
            info = self._hwnd_to_info(hwnd)
            if info is not None and info.width > 0 and info.height > 0:
                results.append(info)

        win32gui.EnumWindows(_cb, None)
        return results

    def get_window_info(self, handle: object) -> Optional[WindowInfo]:
        return self._hwnd_to_info(int(handle))

    def find_window(
        self,
        title_pattern: str = "",
        process: str = "",
    ) -> Optional[WindowInfo]:
        pat = re.compile(title_pattern) if title_pattern else None
        for w in self.list_windows():
            if pat and not pat.search(w.title):
                continue
            if process and w.process.lower() != process.lower():
                continue
            return w
        return None

    def activate_window(self, handle: object) -> bool:
        import win32con
        import win32gui

        hwnd = int(handle)
        try:
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            return True
        except Exception:
            # 受 Windows 焦点策略限制时，尝试 AttachThreadInput 兜底
            try:
                import win32process
                import win32api

                fg = win32gui.GetForegroundWindow()
                fg_thread, _ = win32process.GetWindowThreadProcessId(fg)
                target_thread, _ = win32process.GetWindowThreadProcessId(hwnd)
                current_thread = win32api.GetCurrentThreadId()
                win32process.AttachThreadInput(current_thread, fg_thread, True)
                win32process.AttachThreadInput(current_thread, target_thread, True)
                win32gui.SetForegroundWindow(hwnd)
                win32process.AttachThreadInput(current_thread, fg_thread, False)
                win32process.AttachThreadInput(current_thread, target_thread, False)
                return True
            except Exception:
                return False
