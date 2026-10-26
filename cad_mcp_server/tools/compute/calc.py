"""通用计算工具（不碰 CAD）：`calc.evaluate` 算一条式子，`calc.map` 对一批行同算一条式子。

给语言模型用的理由很直接：让它照几百个对象的边界框算中心，它会写成等差数列（实测 0/50 命中）。
把算术挪到这里，它只需要**说清要算什么**，数值由确定性代码出。
"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import text_result, unquote_keys, validated
from cad_mcp_server.tools.compute.safe_math import (
    CONSTS,
    FUNCS,
    CalcError,
    evaluate,
    parse_expression,
)
from cad_mcp_server.tools.validation import get_str

MAX_ROWS = 2000
MAX_ROW_ERROR_DETAILS = 5


def _numbered(row: Any) -> dict[str, Any]:
    """一行的可用变量：只收数字，其余键跳过（模型常把 name/entity_id 一起塞进 row）。"""

    out: dict[str, Any] = {}
    if isinstance(row, dict):
        for k, v in row.items():
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                continue
            out[str(k)] = float(v)
    return out


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""

    async def calc_evaluate(args: dict[str, Any]) -> dict[str, Any]:
        """执行calc_evaluate相关逻辑。"""

        expression = get_str(args, "expression", allow_empty=False)
        values_arg = args.get("values")
        if values_arg is None:
            values_arg = {}
        if not isinstance(values_arg, dict):
            return text_result(
                "values 要写成一个对象，例如 {\"min_x\": 10, \"max_x\": 20}",
                is_error=True, ok=False,
                error={"type": "invalid_arguments", "message": "values must be object",
                       "details": {"field": "values"}},
            )
        cleaned_values = unquote_keys(values_arg, "values")
        names = _numbered(cleaned_values)
        dropped = sorted(str(k) for k, v in cleaned_values.items() if k not in names)
        try:
            result = evaluate(expression, names)
        except CalcError as ex:
            return text_result(
                ex.message, is_error=True, ok=False,
                error={"type": "calc_error", "message": ex.message,
                       "details": {**ex.details, "available": sorted(names), "constants": sorted(CONSTS)}},
            )
        data: dict[str, Any] = {
            "result": result,
            "expression": str(expression).strip(),
            "names_used": sorted(names),
            "functions": sorted(FUNCS),
        }
        if dropped:
            # 非数字的键不参与计算，但也不能装作没看见
            data["values_ignored"] = dropped
        # 三角函数按弧度这条必须进正文：真机 T49 用 `sin(360/6)` 求正六边形面积 ⇒ -3.6577、
        # T95 求椭圆周长时式子多除一个 2 ⇒ 真值的一半，两次都静默通过（数错但调用成功）。
        trig = next((f for f in ("sin", "cos", "tan", "asin", "acos", "atan", "atan2")
                     if f"{f}(" in data["expression"]), None)
        if trig:
            data["angle_unit_note"] = ("sin/cos/tan 的自变量按**弧度**（不是度）："
                                       "要按度算就写 sin(radians(60))，反三角出来的是度请用 degrees(...)")
            head = f"calc.evaluate：{data['expression']} = {result}（三角函数按弧度，不是度）"
        else:
            head = f"calc.evaluate：{data['expression']} = {result}"
        # 算出来的数写进正文：模型常常只读那一句，`ok` 对它等于没回
        return text_result(head,
                           is_error=False, ok=True, data=data)

    reg.register(
        ToolDef(
            name="calc.evaluate",
            description=("Deterministic arithmetic for one expression on numbers you already have. "
                         "Use it instead of doing math yourself for midpoints, offsets, spacing, sums, "
                         "unit conversions. When the question is geometric or survey (polygon, grid, fit, "
                         "intersections, tangents, station/offset, traverse, curve parameters), call the "
                         "dedicated calc.* tool for it instead: this one knows no geometry, and its trig "
                         "functions take radians. "
                         "expression supports numbers, the names given in values, + - * / // % ** , "
                         "parentheses and these functions only: "
                         + ", ".join(sorted(FUNCS)) + ". Constants: pi, e. "
                         "Anything else (attributes, subscripts, comprehensions, strings) is refused by name."),
            input_schema={
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "例如 (min_x + max_x) / 2"},
                    "values": {"type": "object", "description": "这条式子要用的数字，键是变量名"},
                },
                "required": ["expression"],
            },
            handler=validated(calc_evaluate),
        )
    )

    async def calc_map(args: dict[str, Any]) -> dict[str, Any]:
        """执行calc_map相关逻辑。"""

        expression = get_str(args, "expression", allow_empty=False)
        rows_arg = args.get("rows")
        if not isinstance(rows_arg, list) or not rows_arg:
            return text_result(
                "rows 要写成对象数组，例如 [{\"min_x\": 0, \"max_x\": 10}, {\"min_x\": 4, \"max_x\": 8}]",
                is_error=True, ok=False,
                error={"type": "invalid_arguments", "message": "rows must be a non-empty array of objects",
                       "details": {"field": "rows"}},
            )
        if len(rows_arg) > MAX_ROWS:
            return text_result(
                f"rows 一次最多 {MAX_ROWS} 行（这次给了 {len(rows_arg)} 行）。"
                "要给几百个对象做同一件事，用 cad.batch 的 from+each，别把清单搬到这里",
                is_error=True, ok=False,
                error={"type": "invalid_arguments", "message": "too many rows",
                       "details": {"field": "rows", "max": MAX_ROWS, "got": len(rows_arg)}},
            )
        # 式子本身先拦一次：一条写错的算式不该被几百行各报一遍同一个错，
        # 而那句「N 行一行都没算出来」会把模型的注意力带到 rows 上（真机 13:5x 它照着文案连改了三轮 rows）
        try:
            parse_expression(expression)
        except CalcError as ex:
            return text_result(
                ex.message, is_error=True, ok=False,
                error={"type": "calc_error", "message": ex.message,
                       "details": {**ex.details, "field": "expression"}},
            )
        results: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        row_notes: list[str] = []
        for i, raw_row in enumerate(rows_arg):
            # 键名带引号是纯形状问题（真机 13:5x 那两发整列都是 "min_x" 这种键）：
            # 与批量展开同一份判据剥掉再算，并在 interpreted 里说破，别拒三次让模型换路
            row = unquote_keys(raw_row, "rows 里这一行", row_notes) if isinstance(raw_row, dict) else raw_row
            names = _numbered(row)
            try:
                value = evaluate(expression, names)
            except CalcError as ex:
                if len(failures) < MAX_ROW_ERROR_DETAILS:
                    failures.append({"index": i + 1, "error": ex.message, "row_names": sorted(names)})
                continue
            entry: dict[str, Any] = {"index": i + 1, "value": value}
            if isinstance(row, dict) and row.get("entity_id") is not None:
                # 带上句柄才能把算出来的数配回对象——只回一串数字，下一轮就又变成凭记忆配对
                entry["entity_id"] = str(row["entity_id"])
            results.append(entry)
        interpreted = list(dict.fromkeys(row_notes))
        data: dict[str, Any] = {
            "expression": str(expression).strip(),
            "count": len(results),
            "rows": len(rows_arg),
            "failed": len(rows_arg) - len(results),
            "results": results,
        }
        if interpreted:
            data["interpreted"] = interpreted
        if failures:
            data["row_errors"] = failures
            data["failed"] = len(rows_arg) - len(results)
        if data["failed"]:
            data["warning"] = (f"{len(rows_arg)} 行里有 {data['failed']} 行没算出来，"
                               "上面只列了前几条原因，别把这份结果当成全算完了")
        # 正文必须自己说清成败：真机 12:0x 那发全行失败而正文写着字面量 "ok"，
        # 模型看到的就是一句「失败：ok」，没有任何可纠正的信息
        if data["count"] == 0:
            why = str(failures[0]["error"]) if failures else "没有一行算得出来"
            head = (f"calc.map：{len(rows_arg)} 行**一行都没算出来**。第一条原因：{why}。"
                    "rows 要写成 {\"entity_id\": \"2238\", \"min_x\": 499402.21, ...} 这种"
                    "「键是名字、值是数字」的对象——键名不要带引号嵌套，数字不要包成数组")
        elif data["failed"]:
            head = (f"calc.map：{len(rows_arg)} 行算出 {data['count']} 行，"
                    f"{data['failed']} 行没算出来（原因见 row_errors）")
        else:
            # 「全部算出」不算把得数交回去：逐行的值要摆进正文（真机 T63 两行都对，卡面上却只有 10 与 4 来自模型转述）
            vals = "、".join(f"第 {r['index']} 行 {r['value']}" for r in results[:8])
            more = f"…共 {len(results)} 行" if len(results) > 8 else ""
            head = f"calc.map：{len(rows_arg)} 行全部算出（{vals}{more}）"
        return text_result(head, is_error=data["count"] == 0, ok=data["count"] > 0, data=data)

    reg.register(
        ToolDef(
            name="calc.map",
            description=("Apply ONE expression to many rows of numbers and get the results back, "
                         "so you never compute a column yourself. Each row is an object of numbers; "
                         "keep entity_id in the row and it is echoed next to its value. "
                         "Same expression rules as calc.evaluate. For hundreds of drawing objects prefer "
                         "cad.batch with from+each (the server fetches the rows) — this tool is for "
                         "numbers you already have in hand."),
            input_schema={
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "例如 (min_y + max_y) / 2"},
                    "rows": {"type": "array", "description": f"数字对象数组，一次最多 {MAX_ROWS} 行",
                             "items": {"type": "object"}},
                },
                "required": ["expression", "rows"],
            },
            handler=validated(calc_map),
        )
    )
