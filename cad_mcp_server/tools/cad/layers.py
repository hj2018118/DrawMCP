"""图层 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import get_int, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def list_layers(_: dict[str, Any]) -> dict[str, Any]:
        """列出图层相关逻辑。"""
        
        r = await bridge.list_layers()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_layers",
            description="List layers.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_layers,
        )
    )

    async def create_layer(args: dict[str, Any]) -> dict[str, Any]:
        """创建图层相关逻辑。"""
        
        name = get_str(args, "name")
        color_aci = get_int(args, "color_aci", required=False, minimum=0, maximum=256)
        linetype = get_str(args, "linetype", required=False)
        r = await bridge.create_layer(name=str(name), color_aci=color_aci, linetype=linetype)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.create_layer",
            description="Create a layer (and optionally set color/linetype).",
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Layer name"},
                    "color_aci": {"type": "integer", "description": "ACI color index (0-256)"},
                    "linetype": {"type": "string", "description": "Linetype name (must exist in drawing)"},
                },
                "required": ["name"],
            },
            handler=validated(create_layer),
        )
    )

    async def set_current_layer(args: dict[str, Any]) -> dict[str, Any]:
        """设置图层相关逻辑。"""
        
        name = get_str(args, "name")
        r = await bridge.set_current_layer(name=str(name))
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.set_current_layer",
            description="Set current layer.",
            input_schema={
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Layer name"}},
                "required": ["name"],
            },
            handler=validated(set_current_layer),
        )
    )

    async def set_layer_props(args: dict[str, Any]) -> dict[str, Any]:
        """设置图层相关逻辑。"""
        
        name = get_str(args, "name")
        color_aci = get_int(args, "color_aci", required=False, minimum=0, maximum=256)
        linetype = get_str(args, "linetype", required=False)
        r = await bridge.set_layer_props(name=str(name), color_aci=color_aci, linetype=linetype)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.set_layer_props",
            description="Set layer properties (color/linetype).",
            input_schema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Layer name"},
                    "color_aci": {"type": "integer", "description": "ACI color index (0-256)"},
                    "linetype": {"type": "string", "description": "Linetype name (must exist in drawing)"},
                },
                "required": ["name"],
            },
            handler=validated(set_layer_props),
        )
    )

    async def set_entity_layer(args: dict[str, Any]) -> dict[str, Any]:
        """设置实体、图层相关逻辑。"""
        
        entity_id = get_str(args, "entity_id")
        layer = get_str(args, "layer")
        r = await bridge.set_entity_layer(entity_id=str(entity_id), layer=str(layer))
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.set_entity_layer",
            description="Change an entity's layer.",
            input_schema={
                "type": "object",
                "properties": {
                    "entity_id": {"type": "string", "description": "Entity id (Handle)"},
                    "layer": {"type": "string", "description": "Target layer name"},
                },
                "required": ["entity_id", "layer"],
            },
            handler=validated(set_entity_layer),
        )
    )
