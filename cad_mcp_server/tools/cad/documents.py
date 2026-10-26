"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def get_active_document(_: dict[str, Any]) -> dict[str, Any]:
        """获取文档相关逻辑。"""
        
        r = await bridge.get_active_document()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.get_active_document",
            description="Get active CAD document info.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=get_active_document,
        )
    )

    async def activate_document(args: dict[str, Any]) -> dict[str, Any]:
        """执行文档相关逻辑。"""
        
        try:
            name = get_str(args, "name", required=False, allow_empty=False)
            path = get_str(args, "path", required=False, allow_empty=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        if not name and not path:
            return text_result(
                "name or path required",
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": "name or path required", "details": {"field": "name|path"}},
            )
        r = await bridge.activate_document(name=name, path=path)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.activate_document",
            description="Activate a CAD document by name or full path.",
            input_schema={
                "type": "object",
                "properties": {"name": {"type": "string"}, "path": {"type": "string"}},
                "required": [],
            },
            handler=activate_document,
        )
    )

    async def new_document(args: dict[str, Any]) -> dict[str, Any]:
        """执行文档相关逻辑。"""
        
        try:
            template = get_str(args, "template", required=False, allow_empty=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.new_document(template=template)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.new_document",
            description="Create a new CAD document (template optional).",
            input_schema={"type": "object", "properties": {"template": {"type": "string"}}, "required": []},
            handler=new_document,
        )
    )

    async def save_document(_: dict[str, Any]) -> dict[str, Any]:
        """保存文档相关逻辑。"""
        
        r = await bridge.save_document()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.save_document",
            description="Save active CAD document.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=save_document,
        )
    )

    async def save_document_as(args: dict[str, Any]) -> dict[str, Any]:
        """保存文档相关逻辑。"""
        
        try:
            output_path = get_str(args, "output_path")
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.save_document_as(output_path=output_path or "")
        return bridge_result(r)
    reg.register(
        ToolDef(
            name="cad.save_document_as",
            description="Save active CAD document as a new file (path whitelist enforced in plugin).",
            input_schema={"type": "object", "properties": {"output_path": {"type": "string"}}, "required": ["output_path"]},
            handler=save_document_as,
        )
    )

    async def close_document(args: dict[str, Any]) -> dict[str, Any]:
        """执行文档相关逻辑。"""
        
        try:
            save_changes = get_bool(args, "save_changes", required=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.close_document(save_changes=save_changes)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.close_document",
            description="Close active CAD document.",
            input_schema={"type": "object", "properties": {"save_changes": {"type": "boolean"}}, "required": []},
            handler=close_document,
        )
    )

    async def list_layouts(_: dict[str, Any]) -> dict[str, Any]:
        """列出list_layouts相关逻辑。"""
        
        r = await bridge.list_layouts()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_layouts",
            description="List layouts in active document.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_layouts,
        )
    )

    async def set_current_layout(args: dict[str, Any]) -> dict[str, Any]:
        """设置set_current_layout相关逻辑。"""
        
        try:
            name = get_str(args, "name")
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.set_current_layout(name=name or "")
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.set_current_layout",
            description="Set current layout by name.",
            input_schema={"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
            handler=set_current_layout,
        )
    )

