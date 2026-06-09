"""全局热键。

基于 pynput 的全局键盘监听实现，跨平台可用。
默认热键：
- F9  : 开始 / 停止录制
- F10 : 开始 / 停止回放
- Esc : 中断当前操作
"""

from __future__ import annotations

import threading
from typing import Callable, Dict, Optional

from pynput import keyboard


class HotkeyManager:
    def __init__(self) -> None:
        self._listener: Optional[keyboard.Listener] = None
        self._handlers: Dict[str, Callable[[], None]] = {}
        self._lock = threading.Lock()

    def bind(self, key_name: str, handler: Callable[[], None]) -> None:
        """key_name 形如 "f9" / "f10" / "esc"。"""
        with self._lock:
            self._handlers[key_name.lower()] = handler

    def start(self) -> None:
        if self._listener is not None:
            return
        self._listener = keyboard.Listener(on_press=self._on_press)
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _on_press(self, key) -> None:
        name = self._key_name(key)
        if not name:
            return
        with self._lock:
            handler = self._handlers.get(name)
        if handler is not None:
            try:
                handler()
            except Exception:
                pass

    @staticmethod
    def _key_name(key) -> str:
        if hasattr(key, "name"):  # Key.f9 / Key.esc
            return str(key.name).lower()
        if hasattr(key, "char") and key.char:
            return key.char.lower()
        return ""
