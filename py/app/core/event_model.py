"""事件模型定义。

所有录制下来的事件都使用 dataclass 表达，再统一序列化为 JSON。
坐标统一使用「窗口相对坐标」存储，回放时再换算为屏幕绝对坐标。
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


# 事件 type 字段的取值
EVT_MOUSE_MOVE = "mouse_move"
EVT_MOUSE_DOWN = "mouse_down"
EVT_MOUSE_UP = "mouse_up"
EVT_MOUSE_SCROLL = "mouse_scroll"
EVT_KEY_DOWN = "key_down"
EVT_KEY_UP = "key_up"


@dataclass
class Event:
    """单条录制事件。

    字段说明：
    - t       : 距离录制开始的相对时间（毫秒），回放时按此对齐
    - type    : 事件类型，见上方常量
    - x / y   : 鼠标事件的窗口相对坐标（像素），键盘事件可为 None
    - button  : "left" / "right" / "middle"
    - key     : 键名，使用 pynput 风格字符串（如 "a"、"Key.enter"）
    - dx / dy : 滚轮事件偏移量
    """

    t: int
    type: str
    x: Optional[int] = None
    y: Optional[int] = None
    button: Optional[str] = None
    key: Optional[str] = None
    dx: Optional[int] = None
    dy: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        # 去掉值为 None 的字段，让脚本更紧凑
        return {k: v for k, v in asdict(self).items() if v is not None}

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "Event":
        return Event(
            t=int(data["t"]),
            type=str(data["type"]),
            x=data.get("x"),
            y=data.get("y"),
            button=data.get("button"),
            key=data.get("key"),
            dx=data.get("dx"),
            dy=data.get("dy"),
        )


@dataclass
class TargetWindow:
    """录制时绑定的目标窗口信息。"""

    title: str = ""
    title_pattern: str = ""        # 用于回放时按正则匹配
    process: str = ""              # 进程名，可选，作为辅助匹配条件
    size_at_record: List[int] = field(default_factory=lambda: [0, 0])  # [w, h]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "TargetWindow":
        return TargetWindow(
            title=data.get("title", ""),
            title_pattern=data.get("title_pattern", ""),
            process=data.get("process", ""),
            size_at_record=list(data.get("size_at_record", [0, 0])),
        )


@dataclass
class Script:
    """完整脚本：目标窗口 + 事件序列。"""

    version: str = "1.0"
    target: TargetWindow = field(default_factory=TargetWindow)
    events: List[Event] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": self.version,
            "target": self.target.to_dict(),
            "events": [e.to_dict() for e in self.events],
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "Script":
        return Script(
            version=data.get("version", "1.0"),
            target=TargetWindow.from_dict(data.get("target", {})),
            events=[Event.from_dict(e) for e in data.get("events", [])],
        )
