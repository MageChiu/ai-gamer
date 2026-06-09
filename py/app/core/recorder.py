"""录制器：监听全局键鼠事件，过滤目标窗口内的输入并写入事件序列。"""

from __future__ import annotations

import threading
import time
from typing import Callable, List, Optional

from pynput import keyboard, mouse

from ..platform.base import Platform, WindowInfo
from .event_model import (
    EVT_KEY_DOWN,
    EVT_KEY_UP,
    EVT_MOUSE_DOWN,
    EVT_MOUSE_MOVE,
    EVT_MOUSE_SCROLL,
    EVT_MOUSE_UP,
    Event,
    Script,
    TargetWindow,
)


class Recorder:
    """录制目标窗口内的键鼠事件。

    用法：
        rec = Recorder(platform, target_window_info)
        rec.start()
        ...
        script = rec.stop()
    """

    # 鼠标移动事件采样间隔（ms），避免脚本过大
    MOUSE_MOVE_MIN_INTERVAL_MS = 16  # 约 60Hz

    def __init__(
        self,
        platform: Platform,
        target: WindowInfo,
        only_inside_window: bool = True,
        on_event: Optional[Callable[[Event], None]] = None,
    ) -> None:
        self._platform = platform
        self._target = target
        self._only_inside = only_inside_window
        self._on_event = on_event

        self._events: List[Event] = []
        self._lock = threading.Lock()
        self._start_ts: float = 0.0
        self._last_move_ts: float = 0.0

        self._mouse_listener: Optional[mouse.Listener] = None
        self._kb_listener: Optional[keyboard.Listener] = None
        self._running = False

    # ---------- 生命周期 ----------
    def start(self) -> None:
        if self._running:
            return
        self._events.clear()
        self._start_ts = time.perf_counter()
        self._last_move_ts = 0.0
        self._running = True

        self._mouse_listener = mouse.Listener(
            on_move=self._on_move,
            on_click=self._on_click,
            on_scroll=self._on_scroll,
        )
        self._kb_listener = keyboard.Listener(
            on_press=self._on_key_press,
            on_release=self._on_key_release,
        )
        self._mouse_listener.start()
        self._kb_listener.start()

    def stop(self) -> Script:
        if not self._running:
            return self._build_script()
        self._running = False
        if self._mouse_listener:
            self._mouse_listener.stop()
        if self._kb_listener:
            self._kb_listener.stop()
        self._mouse_listener = None
        self._kb_listener = None
        return self._build_script()

    @property
    def event_count(self) -> int:
        with self._lock:
            return len(self._events)

    # ---------- 内部 ----------
    def _build_script(self) -> Script:
        target = TargetWindow(
            title=self._target.title,
            title_pattern=self._target.title,  # 默认按完整标题精确匹配
            process=self._target.process,
            size_at_record=[self._target.width, self._target.height],
        )
        with self._lock:
            return Script(target=target, events=list(self._events))

    def _now_ms(self) -> int:
        return int((time.perf_counter() - self._start_ts) * 1000)

    def _to_relative(self, x: int, y: int) -> Optional[tuple]:
        """把屏幕坐标换算为窗口相对坐标。"""
        info = self._platform.get_window_info(self._target.handle)
        if info is None:
            return None
        if self._only_inside and not info.contains(x, y):
            return None
        return x - info.left, y - info.top

    def _append(self, evt: Event) -> None:
        with self._lock:
            self._events.append(evt)
        if self._on_event is not None:
            try:
                self._on_event(evt)
            except Exception:
                pass

    # ---------- 鼠标 ----------
    def _on_move(self, x, y) -> None:
        if not self._running:
            return
        now = time.perf_counter() * 1000
        if now - self._last_move_ts < self.MOUSE_MOVE_MIN_INTERVAL_MS:
            return
        rel = self._to_relative(int(x), int(y))
        if rel is None:
            return
        self._last_move_ts = now
        self._append(Event(t=self._now_ms(), type=EVT_MOUSE_MOVE, x=rel[0], y=rel[1]))

    def _on_click(self, x, y, button, pressed) -> None:
        if not self._running:
            return
        rel = self._to_relative(int(x), int(y))
        if rel is None:
            return
        evt_type = EVT_MOUSE_DOWN if pressed else EVT_MOUSE_UP
        self._append(
            Event(
                t=self._now_ms(),
                type=evt_type,
                x=rel[0],
                y=rel[1],
                button=str(button).split(".")[-1],  # Button.left -> "left"
            )
        )

    def _on_scroll(self, x, y, dx, dy) -> None:
        if not self._running:
            return
        rel = self._to_relative(int(x), int(y))
        if rel is None:
            return
        self._append(
            Event(
                t=self._now_ms(),
                type=EVT_MOUSE_SCROLL,
                x=rel[0],
                y=rel[1],
                dx=int(dx),
                dy=int(dy),
            )
        )

    # ---------- 键盘 ----------
    @staticmethod
    def _key_to_str(key) -> str:
        # 普通字符
        if hasattr(key, "char") and key.char is not None:
            return key.char
        # 特殊键（Key.enter / Key.shift 等）
        return str(key)

    def _on_key_press(self, key) -> None:
        if not self._running:
            return
        self._append(Event(t=self._now_ms(), type=EVT_KEY_DOWN, key=self._key_to_str(key)))

    def _on_key_release(self, key) -> None:
        if not self._running:
            return
        self._append(Event(t=self._now_ms(), type=EVT_KEY_UP, key=self._key_to_str(key)))
