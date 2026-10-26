"""块 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_float, get_str, get_str_list


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def list_blocks(_: dict[str, Any]) -> dict[str, Any]:
        """列出块相关逻辑。"""
        
        r = await bridge.list_blocks()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_blocks",
            description="List insertable blocks.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_blocks,
        )
    )

    async def insert_block(args: dict[str, Any]) -> dict[str, Any]:
        """执行块相关逻辑。"""
        
        block_name = get_str(args, "block_name")
        x = get_float(args, "x")
        y = get_float(args, "y")
        scale = get_float(args, "scale", required=False, positive=True)
        rotation_deg = get_float(args, "rotation_deg", required=False)
        layer = get_str(args, "layer", required=False)
        r = await bridge.insert_block(
            block_name=str(block_name),
            x=float(x),
            y=float(y),
            scale=1.0 if scale is None else float(scale),
            rotation_deg=0.0 if rotation_deg is None else float(rotation_deg),
            layer=layer,
        )
        return bridge_result(r)

    async def create_block(args: dict[str, Any]) -> dict[str, Any]:
        """执行块相关逻辑。"""
        
        block_name = get_str(args, "block_name")
        base_x = get_float(args, "base_x")
        base_y = get_float(args, "base_y")
        entity_ids = get_str_list(args, "entity_ids")
        erase_source = get_bool(args, "erase_source", required=False)
        r = await bridge.create_block(
            block_name=str(block_name),
            base_x=float(base_x),
            base_y=float(base_y),
            entity_ids=list(entity_ids or []),
            erase_source=False if erase_source is None else bool(erase_source),
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.create_block",
            description=(
                "Create a block definition from existing entities (equivalent to the BLOCK command). "
                "entity_ids are handle strings from cad.list_entities; the source entities stay in the "
                "drawing unless erase_source=true. Then use cad.insert_block to place it."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "block_name": {"type": "string", "description": "New block name; must not already exist"},
                    "base_x": {"type": "number", "description": "Base point X (block geometry is stored relative to it)"},
                    "base_y": {"type": "number", "description": "Base point Y"},
                    "entity_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Handles of the entities to put into the block",
                    },
                    "erase_source": {"type": "boolean", "description": "Erase the source entities after grouping", "default": False},
                },
                "required": ["block_name", "base_x", "base_y", "entity_ids"],
            },
            handler=validated(create_block),
        )
    )

    reg.register(
        ToolDef(
            name="cad.insert_block",
            description="Insert a block reference. Returns new entity_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "block_name": {"type": "string", "description": "Block name"},
                    "x": {"type": "number", "description": "Insert X"},
                    "y": {"type": "number", "description": "Insert Y"},
                    "scale": {"type": "number", "description": "Uniform scale", "default": 1.0},
                    "rotation_deg": {"type": "number", "description": "Rotation in degrees", "default": 0.0},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["block_name", "x", "y"],
            },
            handler=validated(insert_block),
        )
    )
