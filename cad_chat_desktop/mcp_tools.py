"""MCP 相关模块。"""

from __future__ import annotations

import typing as t

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, create_model, field_validator

from cad_chat_desktop.mcp_client import McpHttpClient


def _py_type(schema: t.Any) -> t.Any:
    """执行_py_type相关逻辑。"""
    
    if not isinstance(schema, dict):
        return t.Any
    typ = schema.get("type")
    if typ == "string":
        return str
    if typ == "integer":
        return int
    if typ == "number":
        return float
    if typ == "boolean":
        return bool
    if typ == "array":
        items = schema.get("items")
        if isinstance(items, list):
            items = items[0] if items else {}
        return list[_py_type(items or {})]  # type: ignore[misc]
    if typ == "object":
        return dict[str, t.Any]
    return t.Any

def _flatten_nested_array(value: t.Any) -> t.Any:
    """执行_flatten_nested_array相关逻辑。"""
    
    if not isinstance(value, (list, tuple)):
        return value
    out: list[t.Any] = []
    changed = False
    for item in value:
        if isinstance(item, (list, tuple)) and item and isinstance(item[0], (list, tuple)):
            out.extend(list(item))
            changed = True
        else:
            out.append(item)
    return out if changed else value

def _make_array_flatten_validator(field_name: str):
    """执行_make_array_flatten_validator相关逻辑。"""
    
    @field_validator(field_name, mode="before")
    def _v(v: t.Any) -> t.Any:
        """执行_v相关逻辑。"""
        
        return _flatten_nested_array(v)

    return _v


def build_args_model(tool_name: str, input_schema: dict) -> type[BaseModel]:
    """构建build_args_model相关逻辑。"""
    
    props = input_schema.get("properties") if isinstance(input_schema, dict) else {}
    required = set(input_schema.get("required") or []) if isinstance(input_schema, dict) else set()

    fields: dict[str, tuple[t.Any, t.Any]] = {}
    validators: dict[str, t.Any] = {}
    if isinstance(props, dict):
        for k, v in props.items():
            default = ... if k in required else None
            desc = v.get("description") if isinstance(v, dict) else None
            fields[k] = (_py_type(v if isinstance(v, dict) else {}), Field(default=default, description=desc))
            if isinstance(v, dict) and v.get("type") == "array":
                items = v.get("items")
                if isinstance(items, list):
                    items = items[0] if items else {}
                if isinstance(items, dict) and items.get("type") == "array":
                    validators[f"flatten_{k}"] = _make_array_flatten_validator(k)

    # 模型名里不能带点号：pydantic 的报错文案会把它原样抛给模型（Mcp_cad.draw_line_Args 那种噪音）
    return create_model(f"Mcp_{tool_name.replace('.', '_')}_Args", __validators__=validators, **fields)  # type: ignore[arg-type]


def to_langchain_tools(mcp: McpHttpClient, tools: list[dict]) -> list[StructuredTool]:
    """执行to_langchain_tools相关逻辑。"""
    
    lc_tools: list[StructuredTool] = []
    for tdef in tools:
        name = tdef.get("name")
        if not isinstance(name, str) or not name:
            continue
        desc = tdef.get("description") if isinstance(tdef.get("description"), str) else ""
        input_schema = tdef.get("inputSchema") if isinstance(tdef.get("inputSchema"), dict) else {}
        args_model = build_args_model(name, input_schema)

        def _call_factory(tool_name: str):
            """执行_call_factory相关逻辑。"""
            
            def _call(**kwargs: t.Any) -> t.Any:
                """执行_call相关逻辑。"""
                
                return mcp.tools_call(tool_name, kwargs)

            return _call

        lc_tools.append(
            StructuredTool.from_function(
                name=name,
                description=desc,
                func=_call_factory(name),
                args_schema=args_model,
            )
        )
    return lc_tools
