"""模块功能封装。"""

from __future__ import annotations

import queue
import threading
import time
from typing import Any

from CadMcpWorkbench.server.auth import is_authorized
from CadMcpWorkbench.server.freecad_ops import (
    expand_block_reference,
    get_active_document,
    get_block_definition,
    get_document_summary,
    get_document_tree,
    get_drawing_info,
    get_entities,
    get_layout_info,
    health,
    list_blocks,
    list_dim_styles,
    list_documents,
    list_entities,
    list_linetypes,
    measure_distance,
    measure_entity,
    search_text,
    select_by_window,
    list_text_styles,
)


from CadMcpWorkbench.server.freecad_writes import (
    activate_document,
    batch,
    close_document,
    draw,
    entity_op,
    insert_block,
    new_document,
    redo,
    save_document,
    save_document_as,
    undo,
)

_DOC_LOCK = threading.RLock()

MAIN_THREAD_WAIT_S = 60.0  # 主线程迟迟不取队列时的兜底：宁可回一条看得懂的失败
_STATE_KEY = "_cadmcp_routes_state"


def _state() -> dict:
    import sys

    st = getattr(sys, _STATE_KEY, None)
    if st is None:
        st = {"drain": False, "in_flight": 0, "queue": queue.Queue()}
        setattr(sys, _STATE_KEY, st)
    return st


def loaded_copies() -> list:
    """这份 routes 在进程里被加载成了几个模块名 —— 大于 1 就是双份导入。"""

    import sys

    return sorted({m.__name__ for m in list(sys.modules.values())
                   if m is not None
                   and str(getattr(m, "__file__", "")).replace("\\", "/")
                   .endswith("CadMcpWorkbench/server/routes.py")})


def _drain_enabled() -> bool:
    return bool(_state()["drain"])


def queue_depth() -> int:
    return _state()["queue"].qsize()


def enable_main_thread_drain() -> None:
    """InitGui 装上取队列的定时器之后调用：从此请求一律交给主线程执行。"""

    _state()["drain"] = True


def busy() -> bool:
    """当前是否有请求正在动文档。读请求也算：它们同样持有 _DOC_LOCK。"""

    return _state()["in_flight"] > 0


def _run_locked(method: str, path: str, query: dict[str, Any], body: dict[str, Any] | None, auth_header: str | None, token: str) -> tuple[int, dict[str, Any]]:
    st = _state()
    st["in_flight"] += 1
    try:
        with _DOC_LOCK:
            return _handle_locked(method, path, query=query, body=body, auth_header=auth_header, token=token)
    except Exception as e:
        # 主线程里抛出未捕获的异常会连带把等待方一起挂住，所以这里必须兜住并如实回
        return 500, {"ok": False, "error": type(e).__name__, "message": str(e)}
    finally:
        st["in_flight"] -= 1


def drain(max_items: int = 8) -> int:
    """主线程定时器调用：把队列里的请求执行掉，返回处理条数。

    过期的（等待方已经超时返回 504 了）一律不补执行：非幂等的写操作补执行会变成
    "用户看到失败、图里却多了一份东西"，而失败已经报出去了、没法回滚。
    """

    q = _state()["queue"]
    done = 0
    dropped = 0
    now = time.monotonic()
    while done < max_items:
        try:
            box, ev, deadline, args = q.get_nowait()
        except queue.Empty:
            break
        done += 1
        if now > deadline:
            dropped += 1
            continue
        try:
            box["result"] = _run_locked(*args)
        finally:
            ev.set()
    if dropped:
        from CadMcpWorkbench.server import log_buffer

        log_buffer.append(
            f"主线程迟到了，{dropped} 条请求已超时返回失败，不补执行（避免图里多出用户没看到的东西）"
        )
    return done


def handle(method: str, path: str, *, query: dict[str, Any], body: dict[str, Any] | None, auth_header: str | None, token: str) -> tuple[int, dict[str, Any]]:
    """HTTP 服务是 ThreadingMixIn，而 FreeCAD 文档只认主线程：把请求交给主线程执行。"""

    if not _drain_enabled():
        return _run_locked(method, path, query, body, auth_header, token)

    box: dict[str, Any] = {}
    ev = threading.Event()
    _state()["queue"].put((box, ev, time.monotonic() + MAIN_THREAD_WAIT_S, (method, path, query, body, auth_header, token)))
    if not ev.wait(MAIN_THREAD_WAIT_S):
        return 504, {
            "ok": False,
            "error": "main_thread_timeout",
            "message": f"FreeCAD 主线程在 {MAIN_THREAD_WAIT_S:g}s 内没有取走这条请求（界面卡住或定时器没起来），本次操作未确认执行",
        }
    return box.get("result") or (500, {"ok": False, "error": "empty_result", "message": "主线程没写回结果"})


def _handle_locked(method: str, path: str, *, query: dict[str, Any], body: dict[str, Any] | None, auth_header: str | None, token: str) -> tuple[int, dict[str, Any]]:
    """执行handle相关逻辑。"""
    
    if not is_authorized(auth_header, token):
        return 401, {"ok": False, "error": "unauthorized"}
    if method == "GET" and path == "/health":
        return 200, health()
    if method == "GET" and path == "/documents":
        return 200, list_documents()
    if method == "GET" and path == "/documents/active":
        return 200, get_active_document()
    if method == "GET" and path == "/drawing/info":
        return 200, get_drawing_info()
    if method == "GET" and path == "/entities":
        return 200, list_entities(query)
    if method == "POST" and path == "/entities/get":
        return 200, get_entities(body or {})
    if method == "GET" and path == "/text/search":
        return 200, search_text(query)
    if method == "GET" and path == "/document/summary":
        return 200, get_document_summary()
    if method == "GET" and path == "/document/tree":
        return 200, get_document_tree(query)
    if method == "GET" and path == "/blocks":
        return 200, list_blocks()
    if method == "GET" and path == "/blocks/definition":
        return 200, get_block_definition(query)
    if method == "POST" and path == "/blocks/expand":
        return 200, expand_block_reference(body or {})
    if method == "POST" and path == "/selection/window":
        return 200, select_by_window(body or {})
    if method == "POST" and path == "/measure/distance":
        return 200, measure_distance(body or {})
    if method == "POST" and path == "/measure/entity":
        return 200, measure_entity(body or {})
    if method == "GET" and path == "/resources/linetypes":
        return 200, list_linetypes()
    if method == "GET" and path == "/resources/text_styles":
        return 200, list_text_styles()
    if method == "GET" and path == "/resources/dim_styles":
        return 200, list_dim_styles()
    if method == "GET" and path == "/layout/info":
        return 200, get_layout_info(query.get("name"))

    # ---- 以下为本工作台已实现的写操作；其余写请求（图层/填充/圆角/倒角/布局/缩放/PDF）
    # 不在 /health 的 capabilities 清单里，服务端会把它们从 tools/list 隐藏掉 ----
    b = body or {}
    if method == "POST" and path == "/documents/activate":
        return 200, activate_document(b.get("name"), b.get("path"))
    if method == "POST" and path == "/documents/new":
        return 200, new_document(b.get("template"))
    if method == "POST" and path == "/documents/save":
        return 200, save_document()
    if method == "POST" and path == "/documents/save_as":
        return 200, save_document_as(b.get("output_path"))
    if method == "POST" and path == "/documents/close":
        return 200, close_document(b.get("save_changes"))
    if method == "POST" and path == "/geometry/draw":
        return 200, draw(b)
    if method == "POST" and path == "/entities/op":
        return 200, entity_op(b)
    if method == "POST" and path == "/blocks/insert":
        return 200, insert_block(b)
    if method == "POST" and path == "/edit/undo":
        return 200, undo(b.get("steps"))
    if method == "POST" and path == "/edit/redo":
        return 200, redo(b.get("steps"))
    if method == "POST" and path == "/batch":
        return 200, batch(b)

    return 404, {"ok": False, "error": "not found"}
