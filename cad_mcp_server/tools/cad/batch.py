"""模块功能封装。"""

from __future__ import annotations

import json
import time
from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.cad.batch_expand import (ExpandError, check_arguments, check_capability,
                                                   chunk_plan, collect_items, normalize_order,
                                                   order_items, render_arguments, run_fields, split_chunks,
                                                   summarize, validate_each, validate_from)
from cad_mcp_server.tools.common import bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_int, get_str


def _resolve_tool_name(reg: ToolRegistry, raw: str) -> str | None:
    """把批量步骤里的工具名归一到注册表里的真名。

    OpenAI 兼容层的函数名不允许带点号，模型写批量时于是给成 cad_draw_line。
    顶层调用有这层反查，批量内层以前没有 —— 原样转发给插件就换回 "unsupported tool"。
    """

    names = {str(t.get("name")) for t in reg.list()}
    if raw in names:
        return raw
    lowered = raw.lower()
    for n in names:
        if n.replace(".", "_").lower() == lowered:
            return n
    return None


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""

    def _expand_error(e: ExpandError) -> dict[str, Any]:
        """展开失败统一按 invalid_arguments 回：message 是人话，details 给机器读的那一份。"""

        return text_result(
            e.message,
            is_error=True,
            ok=False,
            error={"type": "invalid_arguments", "message": e.message, "details": e.details},
        )

    async def _dispatch(ops: list[dict[str, Any]], *, atomic: bool, tool: str,
                        order: dict[str, Any] | None, samples: list[dict[str, Any]],
                        fetched_all: bool, notes: list[str], chunk_size_arg: Any,
                        skipped: int = 0) -> dict[str, Any]:
        """两条批量链共用的下发那一段：分段、一停就收手、把账算成人话。

        一条请求装 N 步会把插件的主线程队列堵死：实测 ≥100 步必然 30 秒超时、客户端一步结果
        都拿不回，而插件还在继续跑，后面的读请求全排在它后面。以前只有 from+each 分段，
        手写 ops 那条路照样能一次投 500 步——同一条禁令只贴在半个入口上等于没贴。
        """

        plan = chunk_plan(len(ops), chunk_size_arg)
        if atomic and plan["chunks"] > 1:
            # 分段与整批原子不能同时成立：一段一个事务，第 2 段失败时第 1 段早就提交了。
            # 以前这里照样报 atomic=true，等于把「回滚范围」这件事骗过去。
            why = (f"atomic=true 不能分 {plan['chunks']} 段投：每段是插件里的一个独立事务，"
                   f"后面那段失败不会撤销前面那段已经落图的 {plan['chunk_size']} 步。"
                   f"要么把这次的范围收到 {plan['chunk_size']} 步以内（各自原子，分几次投），"
                   "要么把 atomic 设为 false（逐项下发，坏哪几条点哪几条，已落图的不回滚）")
            return text_result(
                why,
                is_error=True, ok=False,
                error={"type": "atomic_needs_single_chunk", "message": why,
                       "details": {"chunks": plan["chunks"], "chunk_size": plan["chunk_size"],
                                   "steps": len(ops)}})
        merged: list[Any] = []
        chunk_report: list[dict[str, Any]] = []
        stopped_after: int | None = None
        backend_error: Any = None
        request_id: Any = None
        for ci, (start, length) in enumerate(split_chunks(len(ops), plan["chunk_size"]), start=1):
            t0 = time.perf_counter()
            r = await bridge.batch(atomic=atomic, ops=ops[start:start + length])
            took_ms = int((time.perf_counter() - t0) * 1000)
            data = getattr(r, "data", None)
            inner = data.get("data") if isinstance(data, dict) and isinstance(data.get("data"), dict) else data
            results = inner.get("results") if isinstance(inner, dict) else None
            returned = len(results) if isinstance(results, list) else 0
            ok = bool(getattr(r, "ok", False))
            chunk_report.append({"chunk": ci, "of": plan["chunks"], "steps": length,
                                 "elapsed_ms": took_ms, "ok": ok, "returned": returned})
            if isinstance(results, list):
                # 段内 index 要换算回全局序号，否则「第 37 步失败」指不到是哪一条操作
                merged.extend({**item, "index": item["index"] + start} if isinstance(item, dict)
                              and isinstance(item.get("index"), int) else item for item in results)
            request_id = getattr(r, "request_id", None) or request_id
            if not ok:
                stopped_after = ci
                # 插件给的是 {"error": "batch_deadline", "data": {"note": "…"}}：
                # 原样贴字典会让模型看不懂该干什么，这里拼成一句带出路的话
                detail = data if isinstance(data, dict) else {}
                inner_err = str(detail.get("error") or detail.get("message") or "bridge 没回原因")
                # 人话在前、错误码在括号里：只留人话就没法按码检索排障，只留码模型读不懂
                code = str(detail.get("error_type") or "")
                if code and code not in inner_err:
                    inner_err = f"{inner_err}（{code}）"
                inner_note = ""
                if isinstance(detail.get("data"), dict):
                    inner_note = str(detail["data"].get("note") or "")
                backend_error = f"{inner_err}。{inner_note}".strip("。")
                break
            if returned < length:
                stopped_after = ci
                backend_error = f"这一段回了 {returned} 步，少于投出去的 {length} 步"
                break
        summary = summarize(planned=len(ops), bridge_data={"atomic": atomic, "results": merged},
                            dry_run=False, samples=samples, order=order, tool=tool,
                            fetched_all=fetched_all, interpreted=notes, chunk_report=chunk_report,
                            chunk_plan=plan, stopped_after=stopped_after, backend_error=backend_error,
                            skipped=skipped)
        if stopped_after is not None:
            summary["backend_ok"] = False
            # 出路必须写在模型必读的那句话里，不能只躺在 data.warning：真机见过「插件让位 →
            # 模型只读到一句失败 → 本轮直接收尾，剩下几百步再没人提」
            resume = ""
            if summary.get("not_sent"):
                resume = (f"还有 {summary['not_sent']} 步没投（已投 {summary.get('attempted')} 步，"
                          f"插件回了 {summary.get('sent')} 步）。别整批重发——已落图的对象会被再画一遍："
                          "先用 cad.list_entities 回读现状，把 skip 设成已确认落图的步数"
                          "（from+each 就是同一份条件加 skip），"
                          + (f"chunk_size 照实测每步 {summary.get('per_step_ms')}ms 往小里调，"
                             if summary.get("per_step_ms") else "chunk_size 往小里调，")
                          + "先 cad.get_drawing_info 确认 CAD 不堵了再投下一批")
            return text_result(f"批量在第 {stopped_after}/{plan['chunks']} 段之后停手：{backend_error}。{resume}".strip("。"),
                               is_error=True, ok=False, data=summary, request_id=request_id)
        failed = int(summary.get("failed") or 0)
        return text_result(
            f"批量下发：计划 {summary.get('planned')} 步，成功 {summary.get('succeeded')} 步，失败 {failed} 步"
            f"（分 {plan['chunks']} 段，每段 {plan['chunk_size']} 步）",
            is_error=failed > 0, ok=failed == 0 and summary.get("sent") is not None,
            data=summary, request_id=request_id)

    async def _batch_from(args: dict[str, Any]) -> dict[str, Any]:
        """from + each：对象清单由服务端自取，展开成 N 步**整批**交给插件。

        模型在这里只发一次意图，不发清单。逐条下发在这条链上是死路：
        单次往返实测 227~725ms（中位 357ms），500 条就是 175 秒，而两端 HTTP 超时都是 30 秒。
        """

        unknown = sorted(set(args) - {"from", "each", "order", "atomic", "dry_run", "chunk_size", "skip", "ops"})
        if unknown:
            return _expand_error(ExpandError(
                f"批量里有不认识的参数 {unknown}；from/each 这一种能用的是 "
                "from、each、order、atomic、dry_run、chunk_size、skip"))
        notes: list[str] = []
        # 真机 12:4x：模型把同一个意图拆成两半发——from+order 齐、each 只剩 {text:...}（没有 tool），
        # 完整那一条操作躺在 ops 里。判"二选一"把它拒死是错的：残缺的那一半不是一次竞争意图。
        # ops 里恰好一条完整操作时，它就是模板：并进 each，理解过程回显到 interpreted。
        ops_given = args.get("ops")
        if ops_given is not None and not isinstance(ops_given, list):
            return _expand_error(ExpandError(
                f"ops 要写成数组（收到 {type(ops_given).__name__}）；"
                "用 from+each 时不需要 ops，直接删掉这个键"))
        ops_items = [o for o in ops_given if isinstance(o, dict) and str(o.get("tool") or "").strip()] \
            if ops_given else []
        each_arg = args.get("each")
        each_has_tool = isinstance(each_arg, dict) and str(each_arg.get("tool") or "").strip()
        if not each_has_tool and isinstance(each_arg, dict) and len(ops_items) == 1:
            one = ops_items[0]
            merged_args = {**(one.get("arguments") if isinstance(one.get("arguments"), dict) else {}),
                           **{k: v for k, v in (each_arg or {}).items() if k != "tool"}}
            # null 就是"没填"：桌面端那层会把可选键回填成 null，插件按缺席理解才对
            args = {**args, "ops": None,
                    "each": {"tool": str(one.get("tool")).strip(),
                             "arguments": {k: v for k, v in merged_args.items() if v is not None}}}
            notes.append("each 没带 tool：按 ops 里那一条完整操作合并理解（from+order 那半是意图，"
                         "ops 只当模板用；arguments 里值为 null 的键按没填处理）")
        elif ops_items:
            return _expand_error(ExpandError(
                "from/each 与 ops 二选一：from 让服务端自己取对象，ops 是调用方把清单写全，"
                "两个都给就不知道听谁的。用 from+each 时请把 ops 整个去掉"))
        elif ops_given:
            notes.append("ops 里的项都没有 tool，按没给清单处理")
        try:
            entities_filter = validate_from(args.get("from"), notes)
            raw_tool, template = validate_each(args.get("each"), notes)
            order = normalize_order(args.get("order"), notes)
            dry_run = bool(get_bool(args, "dry_run", required=False))
            atomic_v = get_bool(args, "atomic", required=False)
            # 批量默认逐项下发（非原子）：500 步里坏了 3 步，要的是「哪 3 步」，不是整批回滚
            atomic = False if atomic_v is None else bool(atomic_v)
            # skip 是给「中途停手之后接着投」用的：同一份 from+each+order 重跑，
            # 跳过排序后前 N 个——不重画已落图的，也不把编号从头编一遍
            skip = int(get_int(args, "skip", required=False, minimum=0) or 0)
        except (ExpandError, InvalidArguments) as e:
            message = str(getattr(e, "message", "") or e)
            details = getattr(e, "details", {}) or {}
            return text_result(message, is_error=True, ok=False,
                               error={"type": "invalid_arguments", "message": message, "details": details})
        resolved = _resolve_tool_name(reg, raw_tool)
        if resolved is None:
            return _expand_error(ExpandError(
                f"each.tool 里的工具不存在：{raw_tool}；要用 MCP 工具名（带点号），例如 cad.add_text"))
        if order is None and "{{rank" in json.dumps(template, ensure_ascii=False):
            # 真机 12:2x：模型三次写 order 都被自己的引号键名挡掉，最后放弃 order、改用 {{rank}}。
            # 名次不是取数顺序的别名——没有 order 就没有名次，这里必须响，
            # 不能悄悄按句柄顺序编号（那会把"想排序"变成一次不报错的静默错）
            return _expand_error(ExpandError(
                "模板用了 {{rank}}（排序后的第几名），但这次没写 order：没有排序就没有名次。"
                "要么加 order 说明按哪个字段排（如 center_x，升降序用 desc），要么改用 {{index}}（按取数顺序）"))
        try:
            check_capability(resolved, atomic=atomic)
        except ExpandError as e:
            return _expand_error(e)
        try:
            items, fetched_all = await collect_items(list_entities=bridge.list_entities,
                                                     entities_filter=entities_filter)
        except ExpandError as e:
            return _expand_error(e)
        if not items:
            return _expand_error(ExpandError(
                "按 from.entities 的条件一个对象都没取到："
                f"{json.dumps(entities_filter, ensure_ascii=False)}；"
                "先用 cad.list_entities 核对筛选条件（图层名与实体类型的大小写都要对上）",
                details={"from": entities_filter}))
        try:
            ordered = order_items(items, order, total_hint=len(items))
            total = len(ordered)
            if skip >= total:
                return text_result(
                    f"skip={skip} 已经把排序后的 {total} 个对象全跳过了：这一批没有要投的了。"
                    "要重做就把 skip 调小（或改 from 的条件），别把它当失败",
                    is_error=False, ok=True,
                    data=summarize(planned=0, bridge_data={"atomic": atomic, "results": []}, dry_run=False,
                                   samples=[], order=order, tool=resolved, fetched_all=fetched_all,
                                   interpreted=notes, skipped=skip))
            if skip:
                ordered = ordered[skip:]
            known = reg.get(resolved)
            declared = ((known.input_schema if known else None) or {}).get("properties") or {}
            ops: list[dict[str, Any]] = []
            for i, item in enumerate(ordered):
                # 序号接着 skip 之前那段往下数：{{index}} 是对象在排序表里的排名，
                # 不是「这一批的第几个」，否则续投会把已画过的编号重排一遍
                fields = run_fields(item, index=skip + i + 1, total=total)
                rendered = render_arguments(template, fields)
                # 模板渲染完再核一遍：占位符可能替出字符串塞进数字位，也可能整个值就是对象
                check_arguments(resolved, rendered, declared, index=i)
                ops.append({"tool": resolved, "arguments": rendered})
        except ExpandError as e:
            return _expand_error(e)
        samples = [{"index": skip + i + 1, "arguments": ops[i]["arguments"]} for i in range(min(2, len(ops)))]
        if dry_run:
            return text_result(
                f"dry_run：这一批计划 {len(ops)} 步，一条都没下发"
                + (f"（已跳过排序后的前 {skip} 个对象）" if skip else ""),
                is_error=False, ok=True,
                data=summarize(planned=len(ops), bridge_data=None, dry_run=True, samples=samples,
                               order=order, tool=resolved, fetched_all=fetched_all,
                               interpreted=notes, skipped=skip))
        return await _dispatch(ops, atomic=atomic, tool=resolved, order=order, samples=samples,
                               fetched_all=fetched_all, notes=notes,
                               chunk_size_arg=args.get("chunk_size"), skipped=skip)

    async def batch(args: dict[str, Any]) -> dict[str, Any]:
        """执行batch相关逻辑。"""

        # 判"给没给"要看**值**，不能看键在不在：桌面端把参数过一遍 pydantic 模型，
        # 没填的可选键会被回填成 None，于是只写 ops 的合法批量也会被认成「from/each 与 ops 都给」，
        # 连拒三次被断路器判死整轮（真机 00:5x 那张确认卡就是这么来的）。
        if args.get("from") is not None or args.get("each") is not None:
            return await _batch_from(args)
        atomic = True
        ops_raw = args.get("ops")
        try:
            atomic_v = get_bool(args, "atomic", required=False)
            if atomic_v is not None:
                atomic = bool(atomic_v)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )

        if not isinstance(ops_raw, list) or not ops_raw:
            return text_result(
                "ops required",
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": "ops required", "details": {"field": "ops"}},
            )

        ops: list[dict[str, Any]] = []
        for i, it in enumerate(ops_raw):
            if not isinstance(it, dict):
                return text_result(
                    "invalid ops item",
                    is_error=True,
                    ok=False,
                    error={"type": "invalid_arguments", "message": "invalid ops item", "details": {"field": "ops", "index": i}},
                )
            tool = it.get("tool")
            if not isinstance(tool, str) or not tool.strip():
                return text_result(
                    "tool required",
                    is_error=True,
                    ok=False,
                    error={"type": "invalid_arguments", "message": "tool required", "details": {"field": "ops.tool", "index": i}},
                )
            raw_tool = tool.strip()
            # 模型经 OpenAI 兼容层看到的函数名不能带点号，于是它回批量时会把内层工具名写成
            # cad_draw_line。顶层有这层反查，内层以前没有 —— 结果就是原样转发给插件换回
            # "unsupported tool"，整条 batch 永远跑不通。
            resolved = _resolve_tool_name(reg, raw_tool)
            if resolved is None:
                msg = f"批量步骤里的工具不存在：{raw_tool}；要用 MCP 工具名（点号形式），例如 cad.draw_line"
                return text_result(
                    msg,
                    is_error=True,
                    ok=False,
                    error={"type": "invalid_arguments", "message": msg, "details": {"field": "ops.tool", "index": i}},
                )
            try:
                # 与 from+each 同一个判据：以前 ops 这条路不查，atomic=true 直接撞 C# 的运行时 throw
                check_capability(resolved, atomic=atomic, index=i)
            except ExpandError as e:
                return _expand_error(e)
            if "arguments" not in it:
                wrong = next((k for k in ("params", "args", "input", "data") if k in it), None)
                if wrong:
                    msg = f"批量步骤的参数键必须叫 arguments，收到 {wrong}（工具 {resolved}）"
                    return text_result(
                        msg,
                        is_error=True,
                        ok=False,
                        error={"type": "invalid_arguments", "message": msg,
                               "details": {"field": "ops.arguments", "index": i, "got": wrong}},
                    )
            arguments = it.get("arguments") or {}
            if not isinstance(arguments, dict):
                return text_result(
                    "arguments must be object",
                    is_error=True,
                    ok=False,
                    error={
                        "type": "invalid_arguments",
                        "message": "arguments must be object",
                        "details": {"field": "ops.arguments", "index": i},
                    },
                )
            ops.append({"tool": resolved, "arguments": arguments})

            known = reg.get(resolved)
            declared = ((known.input_schema if known else None) or {}).get("properties") or {}
            try:
                # 参数键与参数值形状一起在这里核掉：以前只查不认识的键，值写成 schema 片段
                # 就会一路透传到插件，换回一句 .NET 强转异常，模型读不懂只能原样重发
                check_arguments(resolved, arguments, declared, index=i)
            except ExpandError as e:
                return text_result(
                    e.message,
                    is_error=True,
                    ok=False,
                    error={"type": "invalid_arguments", "message": e.message, "details": e.details},
                )

        # 手写清单这条路以前一次全投、也不记账：500 步照样把插件主线程堵死，
        # 而桌面端只看得见「cad.batch 成功 1 次」。判据与 from+each 那条共用一套。
        try:
            dry_run = bool(get_bool(args, "dry_run", required=False))
            skip_v = int(get_int(args, "skip", required=False, minimum=0) or 0)
        except InvalidArguments as e:
            return text_result(
                e.message, is_error=True, ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        if skip_v:
            # skip 在这条路上没有对应物（清单是调用方写全的），静默当 0 处理就是"你以为跳过了其实没跳"
            why = (f"skip 只对 from+each 有意义（那是「排序后跳过前 N 个对象」）；ops 是你自己写全的清单，"
                   "要接着投剩下的就把已落图那几条从 ops 里删掉")
            return text_result(
                why, is_error=True, ok=False,
                error={"type": "invalid_arguments", "message": why,
                       "details": {"field": "skip", "got": skip_v}},
            )
        distinct = {o["tool"] for o in ops}
        one_tool = next(iter(distinct)) if len(distinct) == 1 else ""
        op_samples = [{"index": i + 1, "arguments": ops[i]["arguments"]} for i in range(min(2, len(ops)))]
        if dry_run:
            # dry_run 写在工具说明里对**两种形状**都成立：以前只有 from+each 那条读它，
            # ops + dry_run=true 会照样落图（真机 15:2x 实测——「先看一眼计划」变成真画了一遍）
            return text_result(
                f"dry_run：这一批计划 {len(ops)} 步，一条都没下发",
                is_error=False, ok=True,
                data=summarize(planned=len(ops), bridge_data=None, dry_run=True, samples=op_samples,
                               order=None, tool=one_tool, fetched_all=True, interpreted=[]))

        return await _dispatch(ops, atomic=atomic, tool=one_tool, order=None,
                               samples=op_samples,
                               fetched_all=True, notes=[], chunk_size_arg=args.get("chunk_size"))

    reg.register(
        ToolDef(
            name="cad.batch",
            description=(
                "一次下发一批同类操作。对象多时用 from+each：服务端自己取对象、按模板展开、整批下发，"
                "调用方只写一次意图；对象少且已经算得清才用 ops。"
                "from.entities 支持的筛选：layer、entity_type、name_regex、space、min_x/min_y/max_x/max_y。"
                "each.arguments 里用 {{center_x}}、{{center_y}}、{{name}}、{{index}} 取值，"
                "可带格式说明符（{{index:03d}}、{{center_x:.2f}}）；没有表达式与函数。"
                "order 按字段名排序（如 {\"by\": \"center_y\", \"desc\": true}）。"
                "dry_run=true 只算不发，先看计划步数与样例。from+each 默认逐项下发（atomic 为 false）。"
                "中途停手时返回里会写明已投几步、还剩几步；接着做用 skip=已确认落图的步数重发同一份条件，"
                "别整批重发（已落图的对象会被再画一遍）。"
                "批量能下发的操作类型受插件限制，见返回里的 error.details.batch_capable；"
                "要 atomic=true 另有一份更窄的清单，见 error.details.atomic_capable。"
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "atomic": {"type": "boolean",
                               "description": "true=这一批在一个事务里，坏一条整批回滚；只能一段投完，步数多到要分段时会被拒"},
                    "dry_run": {"type": "boolean", "description": "true=只算不发：回计划步数与前两条样例，图纸不动"},
                    "chunk_size": {"type": "integer", "minimum": 1, "maximum": 500,
                                   "description": "每次向 CAD 投多少步（默认 50）。总步数不设上限，分段只为不把 CAD 主线程队列堵死"},
                    "skip": {"type": "integer", "minimum": 0,
                             "description": "断点续投：同一份 from+each+order 重跑时跳过排序后的前 N 个对象，"
                                            "编号（{{index}}）接着原来的排名往下数，不从头重编"},
                    "from": {
                        "type": ["object", "string"],
                        "description": "对象清单由服务端自取，与 ops 二选一",
                        "properties": {
                            "entities": {
                                "type": "object",
                                "description": "cad.list_entities 的筛选条件，服务端按游标翻页取完",
                                "properties": {
                                    "layer": {"type": "string"},
                                    "entity_type": {"type": "string", "description": "如 INSERT、TEXT、LWPOLYLINE"},
                                    "name_regex": {"type": "string"},
                                    "space": {"type": "string"},
                                    "min_x": {"type": "number"},
                                    "min_y": {"type": "number"},
                                    "max_x": {"type": "number"},
                                    "max_y": {"type": "number"},
                                },
                            },
                        },
                    },
                    "each": {
                        "type": ["object", "string"],
                        "description": "对每个对象做什么；参数值可以是 {{字段}} 占位符",
                        "properties": {
                            "tool": {"type": "string"},
                            "arguments": {"type": "object"},
                        },
                        "required": ["tool", "arguments"],
                    },
                    "order": {
                        "type": ["object", "string"],
                        "description": "只认字段名：{\"by\": \"center_y\", \"desc\": true}，"
                                       "或字符串 \"center_y\" / \"-center_y\"（减号=从大到小）；不写就按取数顺序",
                        "properties": {"by": {"type": "string"}, "desc": {"type": "boolean"}},
                    },
                    "ops": {
                        "type": "array",
                        "description": (
                            "步骤数组，每项必须写成 {\"tool\": \"cad.draw_line\", \"arguments\": {...}}；"
                            "tool 用 MCP 工具名（带点号），参数键必须叫 arguments"
                        ),
                        "items": {
                            "type": "object",
                            "properties": {"tool": {"type": "string"}, "arguments": {"type": "object"}},
                            "required": ["tool", "arguments"],
                        },
                    },
                },
                "required": [],
            },
            handler=batch,
        )
    )

    async def undo(args: dict[str, Any]) -> dict[str, Any]:
        """执行undo相关逻辑。"""
        
        try:
            steps = get_int(args, "steps", required=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.undo(steps=steps)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.undo",
            description="Undo last operations (steps optional).",
            input_schema={"type": "object", "properties": {"steps": {"type": "integer", "minimum": 1, "maximum": 100}}, "required": []},
            handler=undo,
        )
    )

    async def redo(args: dict[str, Any]) -> dict[str, Any]:
        """执行redo相关逻辑。"""
        
        try:
            steps = get_int(args, "steps", required=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.redo(steps=steps)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.redo",
            description="Redo last undone operations (steps optional).",
            input_schema={"type": "object", "properties": {"steps": {"type": "integer", "minimum": 1, "maximum": 100}}, "required": []},
            handler=redo,
        )
    )

