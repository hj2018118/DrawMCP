"""JSON-RPC 相关模块。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class JsonRpcError(Exception):
    """类型封装。"""
    
    code: int
    message: str
    data: dict[str, Any] | None = None

def jsonrpc_error(rpc_id: Any, *, code: int, message: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """执行JSON-RPC相关逻辑。"""
    
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message, "data": data or {}}}

def jsonrpc_result(rpc_id: Any, result: Any) -> dict[str, Any]:
    """执行JSON-RPC相关逻辑。"""
    
    return {"jsonrpc": "2.0", "id": rpc_id, "result": result}


def ensure_object(v: Any, *, name: str) -> dict[str, Any]:
    """执行ensure_object相关逻辑。"""
    
    if not isinstance(v, dict):
        raise JsonRpcError(code=-32602, message="Invalid params", data={"reason": f"{name} must be an object"})
    return v

