"""模块功能封装。"""

from __future__ import annotations

import sys


def ensure_python_supported() -> tuple[bool, str]:
    """执行ensure_python_supported相关逻辑。"""
    
    v = sys.version_info
    if v.major == 3 and v.minor in (12, 13):
        return True, ""
    return False, f"当前 Python 版本为 {v.major}.{v.minor}.{v.micro}，桌面 GUI 需要 Python 3.12 或 3.13。"
