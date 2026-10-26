r"""写操作之后把视图刷新排回 FreeCAD 的主线程。

HTTP 路由跑在各自的 socket 线程上（FreeCAD 文档不是线程安全的，所以全部排在
routes 的那一把 RLock 上），而 FreeCAD 的 3D 视图只认主线程的事件循环。
结果是：recompute() 之后对象确实进了库、查询接口全部报成功，
但画面上要等用户点一下 FreeCAD 窗口才出现 —— "接口成功"与"用户看见"是两件事。

所以写入侧只打一个脏标记，真正的 updateGui() 由 InitGui 挂在主线程上的定时器来跑。
"""

from __future__ import annotations

import threading

_lock = threading.Lock()
_dirty = False
_last_error = ""


def mark_dirty() -> None:
    """告诉主线程"图里有改动，需要重画"。可在任意线程调用。"""

    global _dirty
    with _lock:
        _dirty = True


def consume() -> bool:
    """取走脏标记：只有把 True 换成 False 的那一次调用会拿到 True。"""

    global _dirty
    with _lock:
        if not _dirty:
            return False
        _dirty = False
        return True


def is_dirty() -> bool:
    with _lock:
        return _dirty


def commit(doc) -> None:
    """写操作统一收口：重算文档 + 挂上重画标记。

    写路径一律走这里而不是各自 doc.recompute()，否则"忘了标脏"就又是一次
    接口报成功、画面没变化的静默不一致。
    """

    doc.recompute()
    mark_dirty()


def last_error() -> str:
    return _last_error


def pump() -> bool:
    """主线程定时器调用：有脏标记且**没有请求在动文档**时才走一次 GUI 更新。

    busy 的判断必须排在 consume 之前：先取走脏标记再看忙，这一轮的改动就永远没人重画了
    （下一次标脏才会带起来），等于把挂死换成了"偶发不刷新"。
    """

    global _last_error
    from CadMcpWorkbench.server import routes

    if routes.busy():
        # 让脏标记留着，150ms 后再来
        return False
    if not consume():
        return False
    try:
        import FreeCADGui as Gui
    except Exception as e:
        _last_error = f"{type(e).__name__}: {e}"
        return False
    if Gui is None:
        return False
    try:
        Gui.updateGui()
        _last_error = ""
        return True
    except Exception as e:
        _last_error = f"{type(e).__name__}: {e}"
        from CadMcpWorkbench.server import log_buffer

        log_buffer.append(f"视图刷新失败：{_last_error}")
        return False
