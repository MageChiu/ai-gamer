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
        repeat: int = 1,
        on_finish: Optional[Callable[[bool], None]] = None,
        on_loop: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        """
        repeat: 回放次数。0 表示无限循环，正整数表示重复指定次数。
        on_loop: 每轮回放开始时的回调 (current_round_1based, total_rounds)，
                 total_rounds 为 0 时代表无限循环。
        """
        self._platform = platform
        self._script = script
        self._repeat = max(repeat, 0)
        self._on_finish = on_finish
        self._on_loop = on_loop

        self._mouse = mouse.Controller()
        self._kb = keyboard.Controller()

        self._thread: Optional[threading.Thread] = None
        self._stop_flag = threading.Event()
        self._target_window: Optional[WindowInfo] = None
        self._current_round: int = 0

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

    @property
    def current_round(self) -> int:
        return self._current_round

    # ---------- 内部 ----------
    def _run(self) -> None:
        completed = False
        try:
            self._do_repeat()
            completed = not self._stop_flag.is_set()
        finally:
            if self._on_finish is not None:
                try:
                    self._on_finish(completed)
                except Exception:
                    pass

    def _do_repeat(self) -> None:
        """按 repeat 设置循环回放。"""
        round_idx = 0
        while True:
            if self._stop_flag.is_set():
                return
            round_idx += 1
            self._current_round = round_idx
            if self._on_loop is not None:
                try:
                    self._on_loop(round_idx, self._repeat)
                except Exception:
                    pass
            self._play_once()
            # 检查是否还需要继续
            if self._repeat != 0 and round_idx >= self._repeat:
                break

    def _play_once(self) -> None:
        """回放一遍脚本中的所有事件。"""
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
