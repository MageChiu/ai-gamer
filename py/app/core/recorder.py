"""录制器：监听全局键鼠事件，过滤目标窗口内的输入并写入事件序列。

实现策略：
- macOS 上 pynput 的 CGEventTap 与 Tk 主线程共存时容易触发 SIGTRAP
  （ObjC 异常被 Python 解释器捕获不了），因此我们在 mac 上把监听放到
  **独立子进程**里跑，事件通过 multiprocessing.Queue 传回主进程。
- Windows 上 SendInput / RawInput 没有这个问题，沿用线程内方案。
"""

from __future__ import annotations

import multiprocessing as mp
import sys
import threading
import time
from typing import Callable, List, Optional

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


_USE_SUBPROCESS = sys.platform == "darwin"


class Recorder:
    """录制目标窗口内的键鼠事件。"""

    MOUSE_MOVE_MIN_INTERVAL_MS = 16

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
        self._running = False

        # 线程内方案专用
        self._mouse_listener = None
        self._kb_listener = None
        self._start_ts: float = 0.0
        self._last_move_ts: float = 0.0

        # 子进程方案专用
        self._proc: Optional[mp.Process] = None
        self._queue: Optional[mp.Queue] = None
        self._stop_evt: Optional[mp.Event] = None
        self._collector: Optional[threading.Thread] = None

    # ---------- 生命周期 ----------
    def start(self) -> None:
        if self._running:
            return
        self._events.clear()
        self._running = True
        if _USE_SUBPROCESS:
            self._start_subprocess()
        else:
            self._start_inline()

    def stop(self) -> Script:
        if not self._running:
            return self._build_script()
        self._running = False
        if _USE_SUBPROCESS:
            self._stop_subprocess()
        else:
            self._stop_inline()
        return self._build_script()

    @property
    def event_count(self) -> int:
        with self._lock:
            return len(self._events)

    # ---------- 内部 ----------
    def _build_script(self) -> Script:
        target = TargetWindow(
            title=self._target.title,
            title_pattern=self._target.title,
            process=self._target.process,
            size_at_record=[self._target.width, self._target.height],
        )
        with self._lock:
            return Script(target=target, events=list(self._events))

    def _append(self, evt: Event) -> None:
        with self._lock:
            self._events.append(evt)
        if self._on_event is not None:
            try:
                self._on_event(evt)
            except Exception:
                pass

    # ---------- 子进程方案（macOS） ----------
    def _start_subprocess(self) -> None:
        from . import recorder_proc

        ctx = mp.get_context("spawn")  # mac 默认 spawn，显式声明更稳
        self._queue = ctx.Queue()
        self._stop_evt = ctx.Event()
        self._proc = ctx.Process(
            target=recorder_proc.run,
            args=(self._target.handle, self._queue, self._stop_evt, self._only_inside),
            daemon=True,
        )
        self._proc.start()

        self._collector = threading.Thread(target=self._collect_loop, daemon=True)
        self._collector.start()

    def _collect_loop(self) -> None:
        assert self._queue is not None
        while self._running:
            try:
                data = self._queue.get(timeout=0.2)
            except Exception:
                continue
            try:
                evt = Event.from_dict(data)
                self._append(evt)
            except Exception:
                continue

    def _stop_subprocess(self) -> None:
        if self._stop_evt is not None:
            self._stop_evt.set()
        # 把队列里残留的数据收完
        if self._queue is not None:
            deadline = time.perf_counter() + 1.0
            while time.perf_counter() < deadline:
                try:
                    data = self._queue.get(timeout=0.05)
                except Exception:
                    break
                try:
                    self._append(Event.from_dict(data))
                except Exception:
                    pass
        if self._proc is not None:
            self._proc.join(timeout=2.0)
            if self._proc.is_alive():
                self._proc.terminate()
                self._proc.join(timeout=1.0)
        self._proc = None
        self._queue = None
        self._stop_evt = None
        self._collector = None

    # ---------- 线程内方案（Windows） ----------
    def _start_inline(self) -> None:
        from pynput import keyboard, mouse  # 仅在 Win 上才用到

        self._start_ts = time.perf_counter()
        self._last_move_ts = 0.0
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

    def _stop_inline(self) -> None:
        if self._mouse_listener:
            self._mouse_listener.stop()
        if self._kb_listener:
            self._kb_listener.stop()
        self._mouse_listener = None
        self._kb_listener = None

    def _now_ms(self) -> int:
        return int((time.perf_counter() - self._start_ts) * 1000)

    def _to_relative(self, x: int, y: int) -> Optional[tuple]:
        info = self._platform.get_window_info(self._target.handle)
        if info is None:
            return None
        if self._only_inside and not info.contains(x, y):
            return None
        return x - info.left, y - info.top

    # ----- 鼠标 -----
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
                button=str(button).split(".")[-1],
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

    # ----- 键盘 -----
    @staticmethod
    def _key_to_str(key) -> str:
        if hasattr(key, "char") and key.char is not None:
            return key.char
        return str(key)

    def _on_key_press(self, key) -> None:
        if not self._running:
            return
        self._append(Event(t=self._now_ms(), type=EVT_KEY_DOWN, key=self._key_to_str(key)))

    def _on_key_release(self, key) -> None:
        if not self._running:
            return
        self._append(Event(t=self._now_ms(), type=EVT_KEY_UP, key=self._key_to_str(key)))
