"""模块功能封装。"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass

from CadMcpWorkbench.server import log_buffer


@dataclass(slots=True)
class ServerConfig:
    """类型封装。"""
    
    host: str
    port: int
    token: str


_cfg: ServerConfig | None = None
_thread: threading.Thread | None = None
_server = None
_start_lock = threading.Lock()

def get_config() -> ServerConfig:
    """获取get_config相关逻辑。"""
    
    port = int(os.getenv("CAD_FREECAD_HTTP_PORT") or "56200")
    token = os.getenv("CAD_PLUGIN_TOKEN") or ""
    return ServerConfig(host="127.0.0.1", port=port, token=token)

def ensure_started() -> None:
    """执行ensure_started相关逻辑。"""

    # Init.py 与 InitGui.Activated 都可能调到这里；没有锁就会并发 bind 同一个端口，
    # 第二次抛 OSError 而第一次的 server 还活着，症状是"面板显示已启动但端口连不上"
    with _start_lock:
        global _cfg, _thread, _server
        if _thread and _thread.is_alive():
            return
        _cfg = get_config()
        from CadMcpWorkbench.server.http_server import start_server

        _server, _thread = start_server(host=_cfg.host, port=_cfg.port, token=_cfg.token)
        log_buffer.append(f"server started at http://{_cfg.host}:{_cfg.port}")

def is_running() -> bool:
    """执行is_running相关逻辑。"""
    
    return bool(_thread and _thread.is_alive())


def stop() -> None:
    """执行stop相关逻辑。"""
    
    global _server, _thread
    if _server is not None:
        try:
            _server.shutdown()
        except Exception:
            pass
    _server = None
    _thread = None
    log_buffer.append("server stopped")

