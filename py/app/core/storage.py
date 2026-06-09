"""录制脚本的存储 / 加载。"""

from __future__ import annotations

import json
import os
from typing import Optional

from .event_model import Script


def save_script(script: Script, file_path: str) -> None:
    """保存脚本为 JSON 文件。"""
    os.makedirs(os.path.dirname(os.path.abspath(file_path)) or ".", exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(script.to_dict(), f, ensure_ascii=False, indent=2)


def load_script(file_path: str) -> Script:
    """从 JSON 文件加载脚本。"""
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return Script.from_dict(data)


def default_scripts_dir() -> str:
    """默认脚本存放目录：仓库下 py/scripts/。"""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.normpath(os.path.join(here, "..", "..", "scripts"))
