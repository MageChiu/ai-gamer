"""回放器：按时间轴注入键鼠事件。"""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from pynput import keyboard, mouse
from pynput.keyboard import Key, KeyCode
from pynput.mouse import Button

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
)


class WindowNotFoundError(RuntimeError):
    pass


class Player:
    """回放脚本。

    用法：
        p = Player(platform, script)
        p.start()
        p.wait()        # 阻塞至回放完成
        p.stop()        # 中途取消
    """

    _BUTTON_MAP = {
        "left": Button.left,
        "right": Button.right,
        "middle": Button.middle,
    }

    def __init__(
        self,
        platform: Platform,
        script: Script,
        on_finish: Optional[Callable[[bool], None]] = None,
    ) -> None:
        self._platform = platform
        self._script = script
        self._on_finish = on_finish

        self._mouse = mouse.Controller()
        self._kb = keyboard.Controller()

        self._thread: Optional[threading.Thread] = None
        self._stop_flag = threading.Event()
        self._target_window: Optional[WindowInfo] = None

    # ---------- 生命周期 ----------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        target = self._platform.find_window(
            title_pattern=self._script.target.title_pattern or self._script.target.title,
            process=self._script.target.process,
        )
        if target is None:
            raise WindowNotFoundError(
                f"未找到目标窗口: title={self._script.target.title!r}, "
                f"process={self._script.target.process!r}"
            )
        self._target_window = target
        self._platform.activate_window(target.handle)
        # 给窗口前置后留一点稳定时间
        time.sleep(0.3)

        self._stop_flag.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_flag.set()

    def wait(self, timeout: Optional[float] = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # ---------- 内部 ----------
    def _run(self) -> None:
        completed = False
        try:
            self._play_loop()
            completed = not self._stop_flag.is_set()
        finally:
            if self._on_finish is not None:
                try:
                    self._on_finish(completed)
                except Exception:
                    pass

    def _play_loop(self) -> None:
        events = self._script.events
        if not events:
            return

        play_start = time.perf_counter()
        for evt in events:
            if self._stop_flag.is_set():
                return
            # 时间对齐：等到 evt.t 毫秒
            target_at = play_start + evt.t / 1000.0
            while True:
                if self._stop_flag.is_set():
                    return
                remaining = target_at - time.perf_counter()
                if remaining <= 0:
                    break
                time.sleep(min(remaining, 0.02))
            self._dispatch(evt)

    def _abs_xy(self, x: Optional[int], y: Optional[int]) -> Optional[tuple]:
        if x is None or y is None or self._target_window is None:
            return None
        # 回放期间窗口可能被移动，每次都拿最新位置
        latest = self._platform.get_window_info(self._target_window.handle)
        info = latest or self._target_window
        return info.left + int(x), info.top + int(y)

    def _dispatch(self, evt: Event) -> None:
        t = evt.type
        if t == EVT_MOUSE_MOVE:
            xy = self._abs_xy(evt.x, evt.y)
            if xy is not None:
                self._mouse.position = xy
        elif t in (EVT_MOUSE_DOWN, EVT_MOUSE_UP):
            xy = self._abs_xy(evt.x, evt.y)
            if xy is not None:
                self._mouse.position = xy
            btn = self._BUTTON_MAP.get(evt.button or "left", Button.left)
            if t == EVT_MOUSE_DOWN:
                self._mouse.press(btn)
            else:
                self._mouse.release(btn)
        elif t == EVT_MOUSE_SCROLL:
            self._mouse.scroll(evt.dx or 0, evt.dy or 0)
        elif t == EVT_KEY_DOWN:
            key = self._parse_key(evt.key)
            if key is not None:
                self._kb.press(key)
        elif t == EVT_KEY_UP:
            key = self._parse_key(evt.key)
            if key is not None:
                self._kb.release(key)

    @staticmethod
    def _parse_key(name: Optional[str]):
        """把录制时存的字符串还原为 pynput 的 Key / KeyCode。"""
        if not name:
            return None
        # 特殊键，如 "Key.enter"
        if name.startswith("Key."):
            attr = name.split(".", 1)[1]
            return getattr(Key, attr, None)
        # 普通字符
        return KeyCode.from_char(name) if len(name) == 1 else KeyCode.from_char(name[0])
