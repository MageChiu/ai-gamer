"""ai-gamer 入口脚本。

运行方式：
    cd py
    python -m app.main
"""

from __future__ import annotations

from .gui.main_window import MainWindow


def main() -> None:
    win = MainWindow()
    win.run()


if __name__ == "__main__":
    main()
