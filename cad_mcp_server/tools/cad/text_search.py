"""文字 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import annotate_truncation, bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_float, get_int, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""

    def _hint(src: dict[str, Any]) -> str:
        """截断了就要给出一条能立刻执行的下一步，别只留一个 true。

        口径来自真机缺陷：500+ 文字的图纸调这条只拿回 200 条，而返回体里只有一个
        `truncated: true`——没有条数、没有游标、没有出路，模型与用户都看不出少了一半。
        总数只有"整个范围扫完"或 include_total 时才给得起，所以措辞分两种：
        不许把"后面没看"说成"确定还有"。
        """

        offset = int(src.get("offset") or 0)
        returned = int(src.get("returned") or 0)
        cap = int(src.get("max_results") or 0)
        nxt = src.get("next_offset")
        total = src.get("total_matched")
        parts: list[str] = []
        if isinstance(total, int):
            parts.append(f"本次扫描范围内共匹配 {total} 条，这一页取到第 {offset + 1}–{offset + returned} 条。")
        else:
            parts.append(
                f"这一页取到第 {offset + 1}–{offset + returned} 条，单页上限 {cap} 条已到，"
                "后面的实体没有再打开，总条数未知。"
            )
        if nxt is not None:
            parts.append(f"接着往下取：再调一次 cad.search_text，把 offset 设成 {nxt}（其余参数保持不变）。")
        if not isinstance(total, int):
            parts.append("想知道总条数：加 include_total=true 再调一次，它会扫完整个范围，比只取一页慢。")
        parts.append("也可以先用 cad.list_entities 的 type/layer 过滤或用 bounds 分区把范围收窄。")
        return "".join(parts)

    async def search_text(args: dict[str, Any]) -> dict[str, Any]:
        """搜索文字相关逻辑。"""
        
        try:
            query = get_str(args, "query", required=True, allow_empty=False)
            mode = get_str(args, "mode", required=False, allow_empty=False)
            case_sensitive = get_bool(args, "case_sensitive", required=False)
            space = get_str(args, "space", required=False, allow_empty=False)
            include_blocks = get_bool(args, "include_blocks", required=False)
            max_results = get_int(args, "max_results", required=False, minimum=1)
            # 游标与总数是「截断可见且可继续」的两条腿：默认 0/false，取数上限一个字没动
            offset = get_int(args, "offset", required=False, minimum=0)
            include_total = get_bool(args, "include_total", required=False)
            bounds = args.get("bounds")
            min_x: float | None = None
            min_y: float | None = None
            max_x: float | None = None
            max_y: float | None = None
            if bounds is not None:
                if not isinstance(bounds, dict):
                    raise InvalidArguments("expected object", field="bounds")
                try:
                    min_x = get_float(bounds, "min_x")
                    min_y = get_float(bounds, "min_y")
                    max_x = get_float(bounds, "max_x")
                    max_y = get_float(bounds, "max_y")
                except InvalidArguments as e:
                    raise InvalidArguments("invalid bounds", field="bounds", details={"field": e.field, **(e.details or {})}) from e
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.search_text(
            query=query or "",
            mode=mode,
            case_sensitive=case_sensitive,
            space=space,
            include_blocks=include_blocks,
            max_results=max_results,
            offset=offset,
            include_total=include_total,
            min_x=min_x,
            min_y=min_y,
            max_x=max_x,
            max_y=max_y,
        )
        return annotate_truncation(bridge_result(r), list_key="matches", hint=_hint)

    reg.register(
        ToolDef(
            name="cad.search_text",
            description=(
                "Search text/annotations in drawing and return plain_text with position. "
                "No cap by default: omit max_results and you get every match in the searched range. "
                "When a page is requested the response says returned/has_more/next_offset — "
                "pass offset=next_offset to continue, or include_total=true for the full count."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "mode": {"type": "string", "enum": ["substring", "regex"], "default": "substring"},
                    "case_sensitive": {"type": "boolean", "default": False},
                    "space": {"type": "string", "enum": ["model", "paper", "both"], "default": "model"},
                    "include_blocks": {"type": "boolean", "default": False},
                    "max_results": {"type": "integer", "minimum": 1,
                                    "description": "单页条数。不传=全量；传了才按页取"},
                    "offset": {"type": "integer", "minimum": 0, "default": 0},
                    "include_total": {"type": "boolean", "default": False},
                    "bounds": {
                        "type": "object",
                        "properties": {
                            "min_x": {"type": "number"},
                            "min_y": {"type": "number"},
                            "max_x": {"type": "number"},
                            "max_y": {"type": "number"},
                        },
                        "required": ["min_x", "min_y", "max_x", "max_y"],
                    },
                },
                "required": ["query"],
            },
            handler=search_text,
        )
    )

