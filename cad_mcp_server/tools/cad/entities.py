"""实体 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import get_float, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def delete_entity(args: dict[str, Any]) -> dict[str, Any]:
        """删除实体相关逻辑。"""
        
        entity_id = get_str(args, "entity_id")
        r = await bridge.delete_entity(entity_id=str(entity_id))
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.delete_entity",
            description="Delete an entity by entity_id (Handle string).",
            input_schema={
                "type": "object",
                "properties": {"entity_id": {"type": "string", "description": "Entity id (Handle)"}},
                "required": ["entity_id"],
            },
            handler=validated(delete_entity),
        )
    )

    async def move_entity(args: dict[str, Any]) -> dict[str, Any]:
        """执行实体相关逻辑。"""
        
        entity_id = get_str(args, "entity_id")
        dx = get_float(args, "dx")
        dy = get_float(args, "dy")
        r = await bridge.move_entity(entity_id=str(entity_id), dx=float(dx), dy=float(dy))
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.move_entity",
            description="Move an entity by delta (dx,dy).",
            input_schema={
                "type": "object",
                "properties": {
                    "entity_id": {"type": "string", "description": "Entity id (Handle)"},
                    "dx": {"type": "number", "description": "Delta X"},
                    "dy": {"type": "number", "description": "Delta Y"},
                },
                "required": ["entity_id", "dx", "dy"],
            },
            handler=validated(move_entity),
        )
    )

    async def rotate_entity(args: dict[str, Any]) -> dict[str, Any]:
        """执行实体相关逻辑。"""
        
        entity_id = get_str(args, "entity_id")
        base_x = get_float(args, "base_x")
        base_y = get_float(args, "base_y")
        angle_deg = get_float(args, "angle_deg")
        r = await bridge.rotate_entity(
            entity_id=str(entity_id),
            base_x=float(base_x),
            base_y=float(base_y),
            angle_deg=float(angle_deg),
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.rotate_entity",
            description="Rotate an entity around base point by angle (degrees, CCW).",
            input_schema={
                "type": "object",
                "properties": {
                    "entity_id": {"type": "string", "description": "Entity id (Handle)"},
                    "base_x": {"type": "number", "description": "Base X"},
                    "base_y": {"type": "number", "description": "Base Y"},
                    "angle_deg": {"type": "number", "description": "Angle in degrees"},
                },
                "required": ["entity_id", "base_x", "base_y", "angle_deg"],
            },
            handler=validated(rotate_entity),
        )
    )

    async def copy_entity(args: dict[str, Any]) -> dict[str, Any]:
        """执行实体相关逻辑。"""
        
        entity_id = get_str(args, "entity_id")
        dx = get_float(args, "dx")
        dy = get_float(args, "dy")
        r = await bridge.copy_entity(entity_id=str(entity_id), dx=float(dx), dy=float(dy))
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.copy_entity",
            description="Copy an entity by delta (dx,dy). Returns new entity_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "entity_id": {"type": "string", "description": "Entity id (Handle)"},
                    "dx": {"type": "number", "description": "Delta X"},
                    "dy": {"type": "number", "description": "Delta Y"},
                },
                "required": ["entity_id", "dx", "dy"],
            },
            handler=validated(copy_entity),
        )
    )
