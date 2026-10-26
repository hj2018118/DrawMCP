"""块 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import annotate_truncation, bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_int, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""

    def _blocks_hint(src: dict[str, Any]) -> str:
        """块展开没有游标：一页装不下时只能说清「调大 max_entities / 降 depth」，别假装有下一页。

        `depth_capped` 是这次补的第二条：嵌套 INSERT 在 depth 用尽时被降级成普通条目输出，
        而 `truncated` 仍旧是 false——那种"看起来是完整展开"最坏。
        """

        returned = int(src.get("returned") or 0)
        cap = int(src.get("max_entities") or 0)
        parts = [f"这次只列出 {returned} 个成员，上限 {cap} 个（可到 10000）。"]
        if str(src.get("truncated_reason") or "").strip():
            parts.append(f"收手原因：{src['truncated_reason']}。")
        parts.append("这条没有游标：要取全就调大 max_entities 再来一次，别把这一页当成块的全部。")
        if src.get("depth_capped"):
            parts.append("另外 depth 已用尽，更深层的块引用被降级成普通条目列出来了（不是完整展开）。")
        return "".join(parts)

    async def get_block_definition(args: dict[str, Any]) -> dict[str, Any]:
        """获取块相关逻辑。"""
        
        try:
            block_name = get_str(args, "block_name", required=True, allow_empty=False)
            depth = get_int(args, "depth", required=False)
            include_geometry = get_bool(args, "include_geometry", required=False)
            max_entities = get_int(args, "max_entities", required=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.get_block_definition(
            block_name=block_name or "",
            depth=depth,
            include_geometry=include_geometry,
            max_entities=max_entities,
        )
        return annotate_truncation(bridge_result(r), list_key=("entities", "children"), hint=_blocks_hint)

    reg.register(
        ToolDef(
            name="cad.get_block_definition",
            description=("Get block definition entities (local geometry) with optional limited recursion. "
                         "Capped by max_entities (default 500, max 10000); the response echoes returned/max_entities/"
                         "truncated/has_more/depth_capped. There is NO cursor: to get the rest, raise max_entities."),
            input_schema={
                "type": "object",
                "properties": {
                    "block_name": {"type": "string"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 5, "default": 1},
                    "include_geometry": {"type": "boolean", "default": True},
                    "max_entities": {"type": "integer", "minimum": 1,
                                     "description": "块成员条数。不传=全部；传了才按页取"},
                },
                "required": ["block_name"],
            },
            handler=get_block_definition,
        )
    )

    async def expand_block_reference(args: dict[str, Any]) -> dict[str, Any]:
        """展开块相关逻辑。"""
        
        try:
            entity_id = get_str(args, "entity_id", required=True, allow_empty=False)
            depth = get_int(args, "depth", required=False)
            include_geometry = get_bool(args, "include_geometry", required=False)
            max_entities = get_int(args, "max_entities", required=False)
            include_local = get_bool(args, "include_local", required=False)
            include_wcs = get_bool(args, "include_wcs", required=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.expand_block_reference(
            entity_id=entity_id or "",
            depth=depth,
            include_geometry=include_geometry,
            max_entities=max_entities,
            include_local=include_local,
            include_wcs=include_wcs,
        )
        return annotate_truncation(bridge_result(r), list_key=("entities", "children"), hint=_blocks_hint)

    reg.register(
        ToolDef(
            name="cad.expand_block_reference",
            description=("Expand a block reference (INSERT) and return children entities with local+transform and WCS geometry. "
                         "Capped by max_entities (default 2000, max 10000); the response echoes returned/max_entities/"
                         "truncated/has_more/depth_capped. There is NO cursor: to get the rest, raise max_entities."),
            input_schema={
                "type": "object",
                "properties": {
                    "entity_id": {"type": "string"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 5, "default": 1},
                    "include_geometry": {"type": "boolean", "default": True},
                    "max_entities": {"type": "integer", "minimum": 1,
                                     "description": "展开成员条数。不传=全部；传了才按页取"},
                    "include_local": {"type": "boolean", "default": True},
                    "include_wcs": {"type": "boolean", "default": True},
                },
                "required": ["entity_id"],
            },
            handler=expand_block_reference,
        )
    )

