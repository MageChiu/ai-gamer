"""平台抽象层：定义统一接口，由 win.py / mac.py 提供具体实现。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Protocol


@dataclass
class WindowInfo:
    """对外暴露的窗口信息（不暴露 hwnd 这种平台句柄）。

    handle 是平台相关的不透明句柄，由各 Platform 自己解读：
    - Windows: hwnd (int)
    - macOS  : (pid, window_number) 元组
    """

    handle: object
    title: str
    process: str
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


class Platform(Protocol):
    """平台适配接口。

    设计原则：
    - 录制时只需要 list_windows / get_window_rect 用于坐标换算；
    - 回放时只需要 find_window / activate_window 用于定位与前置；
    - 输入注入由 pynput 跨平台 controller 完成，本接口不再额外定义。
    """

    name: str

    def list_windows(self) -> List[WindowInfo]:
        """枚举当前所有可见、可交互的顶层窗口。"""
        ...

    def get_window_info(self, handle: object) -> Optional[WindowInfo]:
        """根据句柄获取最新窗口信息（位置 / 尺寸可能已经变了）。"""
        ...

    def find_window(
        self,
        title_pattern: str = "",
        process: str = "",
    ) -> Optional[WindowInfo]:
        """按标题正则 + 进程名查找一个窗口。找不到返回 None。"""
        ...

    def activate_window(self, handle: object) -> bool:
        """将窗口前置 / 取得焦点，返回是否成功。"""
        ...

    def enable_dpi_awareness(self) -> None:
        """开启高 DPI 感知（仅 Windows 有效，其它平台空实现）。"""
        ...
