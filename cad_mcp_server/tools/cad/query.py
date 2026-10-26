"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.cad.batch_expand import (
    ExpandError,
    collect_items,
    normalize_order,
    order_items,
)
from cad_mcp_server.tools.cad.entity_types import normalize_entity_type
from cad_mcp_server.tools.common import annotate_truncation, bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_float, get_int, get_str

# 一批对象到了这个数，就该让服务端自己取，而不是让调用方把这页清单搬回去逐条写操作。
# 与 cad.batch 的分段默认值取同一个数，免得两处门限各说各话。
BATCH_ROUTE_MIN_ROWS = 50
BATCH_ROUTE_TEXT = ("要把同一件事做到这批对象上，用 cad.batch 的 from+each：对象由服务端自取，"
                    "模板能写 entity_id/center_x/center_y/index/rank，文字定位给 on_entity_id 就行"
                    "（中心由 CAD 算）——不必把这页清单搬回来逐条写，更不必自己算坐标")


def append_route(payload: dict[str, Any], returned: Any) -> dict[str, Any]:
    """取回一大页时，把「别搬清单」这条出路写进正文那句。

    正文才是模型必读的那一句。真机 13:5x 那一轮 `cad.list_entities` 回了 500 条而正文只写着
    字面量 ok：模型读完就在自己这边开 calc.map 逐行算中心，20 分钟一个字都没落图。
    """

    if not isinstance(returned, int) or returned < BATCH_ROUTE_MIN_ROWS:
        return payload
    for item in payload.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            base = str(item.get("text") or "").strip()
            if not base or base == "ok":
                base = f"取到 {returned} 个对象"
            item["text"] = f"{base}。{BATCH_ROUTE_TEXT}"
            break
    return payload


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""

    def _list_hint(src: dict[str, Any]) -> str:
        """一页取不完时，说清取到第几条、下一条从哪接、总条数怎么才能拿到。

        `limit` 已经没有硬顶了：不传就是全量，传了才按页取。
        所以 `truncated` 只可能是"你自己要了一页"，不再是后端偷偷夹。
        """

        offset = int(src.get("offset") or 0)
        returned = int(src.get("returned") or 0)
        cap = int(src.get("limit") or 0)
        total = src.get("total_matched")
        if not isinstance(total, int):
            total = src.get("total")
        parts: list[str] = []
        if isinstance(total, int):
            parts.append(f"这一页取到第 {offset + 1}–{offset + returned} 条，过滤后范围内共 {total} 条。")
        else:
            parts.append(
                f"这一页取到第 {offset + 1}–{offset + returned} 条（你设的单页 {cap} 条），"
                "后面的实体没有再打开，总条数未知——想知道就加 include_total=true。"
            )
        nxt = src.get("next_offset")
        if nxt is not None:
            parts.append(f"接着往下取：把 offset 设成 {nxt}（其余参数保持不变）。")
        parts.append("也可以按 layer/type 过滤或用 bounds 分区，让一页就装得下。")
        return "".join(parts)

    async def get_drawing_info(_: dict[str, Any]) -> dict[str, Any]:
        """获取get_drawing_info相关逻辑。"""
        
        r = await bridge.get_drawing_info()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.get_drawing_info",
            description="Get drawing info (units/layout/UCS scale hints).",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=get_drawing_info,
        )
    )

    async def list_entities(args: dict[str, Any]) -> dict[str, Any]:
        """列出实体相关逻辑。"""
        
        try:
            entity_type = get_str(args, "type", required=False, allow_empty=False)
            # cad.list_entities 的键叫 type，cad.batch 的 from.entities 里叫 entity_type——
            # 同一个筛选项两个名字，模型照着另一边写就会静默取空。两条都认，认了哪条要说破。
            alias_type = get_str(args, "entity_type", required=False, allow_empty=False)
            if entity_type and alias_type and entity_type.strip().upper() != alias_type.strip().upper():
                raise InvalidArguments(
                    f"type 与 entity_type 给了两个不同值（{entity_type} / {alias_type}），只留一个",
                    field="entity_type",
                )
            entity_type = entity_type or alias_type
            type_note = ""
            if entity_type:
                entity_type, type_note = normalize_entity_type(entity_type)
            layer = get_str(args, "layer", required=False, allow_empty=False)
            limit = get_int(args, "limit", required=False)
            offset = get_int(args, "offset", required=False)
            space = get_str(args, "space", required=False, allow_empty=False)
            name_regex = get_str(args, "name_regex", required=False, allow_empty=False)
            include_props = get_bool(args, "include_props", required=False)
            include_total = get_bool(args, "include_total", required=False)
            include_stats = get_bool(args, "include_stats", required=False)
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
        # 要排序就把排序交给代码：真机 00:27 那一轮模型拿到 500 条未排序的清单后，
        # 按句柄顺序往下编号（ZK3 与 ZK5 还配了同一个对象），"从 x 最大的开始"根本没成立。
        # 这里复用 cad.batch 那一份取数与排序实现，两条路对"第几名"的口径不会分家。
        order_arg = args.get("order")
        if order_arg is not None:
            notes: list[str] = []
            try:
                order = normalize_order(order_arg, notes)
                if order is None:
                    raise ExpandError("order 没给出可排序的字段；可取的字段："
                                      "entity_id、type、layer、name、min_x、min_y、max_x、max_y、center_x、center_y")
                items, fetched_all = await collect_items(
                    list_entities=bridge.list_entities,
                    entities_filter={"layer": layer, "entity_type": entity_type, "space": space,
                                     "name_regex": name_regex, "min_x": min_x, "min_y": min_y,
                                     "max_x": max_x, "max_y": max_y})
                ordered = order_items(items, order, total_hint=len(items))
            except ExpandError as ex:
                return text_result(ex.message, is_error=True, ok=False,
                                   error={"type": "invalid_arguments", "message": ex.message,
                                          "details": getattr(ex, "details", {}) or {}})
            for i, it in enumerate(ordered):
                # rank 是「排序后的第几名」，从 1 开始：编号直接拿它拼，别再自己数
                it["rank"] = i + 1
            off = int(offset) if offset and int(offset) > 0 else 0
            cap = int(limit) if limit and int(limit) > 0 else len(ordered)
            page = ordered[off:off + cap]
            has_more = (off + len(page)) < len(ordered)
            out_data: dict[str, Any] = {
                "entities": page,
                "returned": len(page),
                "total": len(ordered),
                "limit": limit,
                "offset": off,
                "truncated": has_more,
                "has_more": has_more,
                "next_offset": off + len(page) if has_more else None,
                "ordered_by": order,
                "rank_note": "rank 是排序后的第几名（从 1 开始）。编号/配对请直接用 rank，不要自己数清单顺序",
            }
            if notes:
                out_data["interpreted"] = notes
            if not fetched_all:
                out_data["warning"] = ("对象没取完（翻页中断），这份排序和 rank 只覆盖已取回的部分，"
                                       "别当成全图排好了")
            return append_route(text_result(
                f"取到 {len(page)} 个对象（排序后共 {len(ordered)} 个，rank 从 1 开始）",
                is_error=False, ok=True, data=out_data), len(page))

        r = await bridge.list_entities(
            entity_type=entity_type,
            layer=layer,
            limit=limit,
            offset=offset,
            space=space,
            min_x=min_x,
            min_y=min_y,
            max_x=max_x,
            max_y=max_y,
            name_regex=name_regex,
            include_props=include_props,
            include_total=include_total,
            include_stats=include_stats,
        )
        out = annotate_truncation(bridge_result(r), list_key="entities", hint=_list_hint,
                                  requested={"limit": limit})
        data = out.get("data") if isinstance(out.get("data"), dict) else {}
        inner = data.get("data") if isinstance(data.get("data"), dict) else data
        if type_note and entity_type:
            data["type_applied"] = entity_type
            data["type_note"] = type_note
        n = inner.get("returned")
        if out.get("ok") is True and isinstance(n, int) and n == 0 and (entity_type or layer):
            # 空结果 + 带筛选 = 最容易被读成"图上没有"的那一类。补一次不带类型过滤的同图层统计，
            # 把这个图层上实际有什么摊出来（只在空结果这一条分支上多读一次，插件那边统计走全程扫描）
            want = []
            if entity_type:
                want.append(f"type={entity_type}")
            if layer:
                want.append(f"layer={layer}")
            by_type: Any = None
            try:
                probe = await bridge.list_entities(entity_type=None, layer=layer, limit=1, offset=None,
                                                   space=space, min_x=None, min_y=None, max_x=None,
                                                   max_y=None, name_regex=None, include_props=None,
                                                   include_total=None, include_stats=True)
                pd = getattr(probe, "data", None)
                if isinstance(pd, dict):
                    pinner = pd.get("data") if isinstance(pd.get("data"), dict) else pd
                    st = pinner.get("stats")
                    if isinstance(st, dict):
                        by_type = st.get("by_type")
            except Exception:
                by_type = None
            data["empty_filter"] = {"filters": want, "layer_has": by_type if isinstance(by_type, dict) else {}}
            if not str(data.get("hint") or "").strip():
                got = ("、".join(f"{k} {v} 个" for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])[:8])
                       if isinstance(by_type, dict) and by_type else "（这一层上一个实体都没取到）")
                data["hint"] = (f"按 {' 与 '.join(want)} 筛出来是 0 条，但这不代表图上没有你要的东西。"
                                f"{('图层 ' + layer + ' 上实际的类型分布：') if layer else '整图的类型分布：'}{got}。"
                                "对不上就把 type 换成上面列出的 DXF 名（块引用叫 INSERT，不叫 BLOCK），"
                                "或者去掉这层筛选再看一次")
        out["data"] = data
        return append_route(out, n)

    reg.register(
        ToolDef(
            name="cad.list_entities",
            description=("List entities with optional filters (type/layer/space) and paging (limit/offset). "
                         "No cap by default: omit limit and you get everything the filters match. "
                         "When a page is requested the response echoes returned/limit/offset/truncated/has_more/"
                         "next_offset (plus limit_requested when the caller asked for more than a page), "
                         "and total is given only when the whole range was scanned. Pass offset=next_offset to continue."),
            input_schema={
                "type": "object",
                "properties": {
                    "type": {"type": "string",
                             "description": "DXF 类型名，如 INSERT（块引用）、LWPOLYLINE、TEXT、MTEXT、CIRCLE、LINE、HATCH、DIMENSION。"
                                            "块引用不叫 BLOCK"},
                    "entity_type": {"type": "string",
                                    "description": "type 的别名（cad.batch 的 from.entities 里用的就是这个键名），两边都认"},
                    "layer": {"type": "string"},
                    "space": {"type": "string", "enum": ["model", "paper"]},
                    "limit": {"type": "integer", "minimum": 1,
                              "description": "单页条数。不传=全量；传了才按页取"},
                    "offset": {"type": "integer", "minimum": 0},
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
                    "name_regex": {"type": "string"},
                    "order": {"type": ["object", "string"],
                              "description": "要按某个字段排序时用它：{\"by\": \"center_x\", \"desc\": true}，"
                                             "或字符串 \"-center_x\"（前缀减号=从大到小）。"
                                             "给了 order 就把筛选出的对象先取完再排，每行带回 rank（排序后的第几名，从 1 开始）"
                                             "——编号和配对直接用 rank，别自己数清单顺序"},
                    "include_props": {"type": "boolean"},
                    "include_total": {"type": "boolean"},
                    "include_stats": {"type": "boolean"},
                },
                "required": [],
            },
            handler=list_entities,
        )
    )

    async def get_entity(args: dict[str, Any]) -> dict[str, Any]:
        """获取实体相关逻辑。"""
        
        try:
            entity_id = get_str(args, "entity_id")
            include_geometry = get_bool(args, "include_geometry", required=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.get_entity(entity_id=entity_id or "", include_geometry=bool(include_geometry) if include_geometry is not None else True)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.get_entity",
            description="Get a single entity detailed properties by id.",
            input_schema={
                "type": "object",
                "properties": {"entity_id": {"type": "string"}, "include_geometry": {"type": "boolean"}},
                "required": ["entity_id"],
            },
            handler=get_entity,
        )
    )

    async def select_by_window(args: dict[str, Any]) -> dict[str, Any]:
        """执行select_by_window相关逻辑。"""
        
        try:
            x1 = get_float(args, "x1")
            y1 = get_float(args, "y1")
            x2 = get_float(args, "x2")
            y2 = get_float(args, "y2")
            mode = get_str(args, "mode", required=False, allow_empty=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.select_by_window(x1=float(x1 or 0), y1=float(y1 or 0), x2=float(x2 or 0), y2=float(y2 or 0), mode=mode)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.select_by_window",
            description="Select entities by a rectangle window or crossing mode.",
            input_schema={
                "type": "object",
                "properties": {
                    "x1": {"type": "number"},
                    "y1": {"type": "number"},
                    "x2": {"type": "number"},
                    "y2": {"type": "number"},
                    "mode": {"type": "string", "enum": ["window", "crossing"]},
                },
                "required": ["x1", "y1", "x2", "y2"],
            },
            handler=select_by_window,
        )
    )
