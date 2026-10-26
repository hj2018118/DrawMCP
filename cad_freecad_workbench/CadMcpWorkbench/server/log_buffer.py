"""模块功能封装。"""

from __future__ import annotations

import queue
import time


_q: "queue.Queue[str]" = queue.Queue()


def append(message: str) -> None:
    """执行append相关逻辑。"""
    
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    _q.put(f"[{ts}] {message}")

def drain(max_items: int = 200) -> list[str]:
    """执行drain相关逻辑。"""
    
    out: list[str] = []
    for _ in range(max_items):
        try:
            out.append(_q.get_nowait())
        except queue.Empty:
            break
    return out

