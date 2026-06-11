"""录制子进程入口（macOS 上使用）。

放在独立模块里方便 multiprocessing.spawn 序列化。子进程内自行
构造 Platform 实例与 pynput Listener，事件通过 Queue 回传主进程。
"""

from __future__ import annotations

import sys
import time
from typing import Any


def _build_platform():
    if sys.platform == "darwin":
        from app.platform.mac import MacPlatform

        return MacPlatform()
    if sys.platform.startswith("win"):
        from app.platform.win import WinPlatform

        return WinPlatform()
    raise RuntimeError(f"不支持的平台: {sys.platform}")


def _key_to_str(key) -> str:
    if hasattr(key, "char") and key.char is not None:
        return key.char
    return str(key)


def run(target_handle: Any, queue, stop_evt, only_inside: bool) -> None:
    """子进程主函数。

    target_handle: 平台句柄（mac 上是 (pid, window_no)，win 上是 hwnd）。
    queue        : multiprocessing.Queue，用来把事件 dict 推回主进程。
    stop_evt     : multiprocessing.Event，置位后子进程退出。
    only_inside  : 是否只记录窗口内的事件。
    """
    # 子进程里再 import pynput，避免父进程提前加载与 Tk 冲突
    from pynput import keyboard, mouse  # noqa: WPS433 (子进程独立 import)

    platform = _build_platform()
    start_ts = time.perf_counter()
    last_move_ts = [0.0]
    MOVE_INTERVAL_MS = 16

    def now_ms() -> int:
        return int((time.perf_counter() - start_ts) * 1000)

    def to_relative(x: int, y: int):
        info = platform.get_window_info(target_handle)
        if info is None:
            return None
        if only_inside and not info.contains(x, y):
            return None
        return x - info.left, y - info.top

    def on_move(x, y):
        now = time.perf_counter() * 1000
        if now - last_move_ts[0] < MOVE_INTERVAL_MS:
            return
        rel = to_relative(int(x), int(y))
        if rel is None:
            return
        last_move_ts[0] = now
        queue.put({"t": now_ms(), "type": "mouse_move", "x": rel[0], "y": rel[1]})

    def on_click(x, y, button, pressed):
        rel = to_relative(int(x), int(y))
        if rel is None:
            return
        queue.put({
            "t": now_ms(),
            "type": "mouse_down" if pressed else "mouse_up",
            "x": rel[0],
            "y": rel[1],
            "button": str(button).split(".")[-1],
        })

    def on_scroll(x, y, dx, dy):
        rel = to_relative(int(x), int(y))
        if rel is None:
            return
        queue.put({
            "t": now_ms(),
            "type": "mouse_scroll",
            "x": rel[0],
            "y": rel[1],
            "dx": int(dx),
            "dy": int(dy),
        })

    def on_press(key):
        queue.put({"t": now_ms(), "type": "key_down", "key": _key_to_str(key)})

    def on_release(key):
        queue.put({"t": now_ms(), "type": "key_up", "key": _key_to_str(key)})

    ml = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
    kl = keyboard.Listener(on_press=on_press, on_release=on_release)
    ml.start()
    kl.start()

    try:
        while not stop_evt.is_set():
            # 监听器都挂了说明权限被撤销之类的异常，提前退出
            if not ml.running or not kl.running:
                break
            time.sleep(0.05)
    finally:
        try:
            ml.stop()
            kl.stop()
        except Exception:
            pass
