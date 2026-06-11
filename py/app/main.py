"""ai-gamer 入口脚本。

运行方式：
    cd py
    python -m app.main
"""

from __future__ import annotations

import multiprocessing
import os
import sys
import threading
import traceback


def _install_excepthook() -> None:
    """让所有线程的未捕获异常都打印出来，避免静默崩溃。"""

    def _hook(exc_type, exc, tb):
        traceback.print_exception(exc_type, exc, tb)

    sys.excepthook = _hook
    if hasattr(threading, "excepthook"):
        def _thread_hook(args):
            traceback.print_exception(args.exc_type, args.exc_value, args.exc_traceback)

        threading.excepthook = _thread_hook


def main() -> None:
    # 让 multiprocessing.spawn 起的子进程也能 import 到 app.*
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 指向 py/
    if here not in sys.path:
        sys.path.insert(0, here)

    _install_excepthook()
    # 延迟 import，确保 sys.path 已经被修正
    from .gui.main_window import MainWindow

    win = MainWindow()
    win.run()


if __name__ == "__main__":
    # PyInstaller / multiprocessing 在 Windows 与 macOS 都需要这一行
    multiprocessing.freeze_support()
    main()

