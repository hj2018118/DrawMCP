"""模块功能封装。"""

from __future__ import annotations


def is_authorized(auth_header: str | None, token: str) -> bool:
    """执行is_authorized相关逻辑。"""
    
    if not token:
        return True
    if not auth_header:
        return False
    if not auth_header.lower().startswith("bearer "):
        return False
    return auth_header[len("bearer ") :].strip() == token

