"""批量展开：对象清单由服务端自取，操作由代码逐条下发，条数不设上限。

要解决的问题只有一个：几百上千个同类操作**不能**由模型手写清单。
实测一个 `cad.add_text` 的 op ≈ 68 token，500 个就是 3.49 万 token 的输出，
还没落图就被输出上限掐断；逐个调用则是 500 次模型往返。
所以这里把「选哪些对象」交给一次取数，把「每个对象做什么」交给一个模板，
模型只发一次意图，展开与下发都在服务端。

模板只做**取值与格式化**：`{{center_x}}`、`{{index:03d}}`、`{{center_x:.2f}}`。
没有表达式、没有函数调用、没有下标——要偏移或换算请让服务端加具名参数，别在这里求值。
"""

from __future__ import annotations

import json
from typing import Any, Awaitable, Callable

from cad_mcp_server.tool_registry import BATCH_ATOMIC_TOOLS, BATCH_CAPABLE_TOOLS
from cad_mcp_server.tools.cad.entity_types import normalize_entity_type
from cad_mcp_server.tools.common import QUOTE_CHARS, unquote_keys

# 模板能取到的字段：实体自带 4 个，坐标由 bounds 摊平出 6 个，序号与总数由展开器给。
# `rank` 是 `index` 的别名：cad.list_entities 带 order 时回传的就叫 rank，
# 两边不同名的话，模型照着读到的名字写模板会被拒（真机 10:2x 那轮就白撞了一次）。
ENTITY_FIELDS = ("entity_id", "type", "layer", "name")
BOUNDS_FIELDS = ("min_x", "min_y", "max_x", "max_y", "center_x", "center_y")
RUN_FIELDS = ("index", "index0", "rank", "total")
TEMPLATE_FIELDS = ENTITY_FIELDS + BOUNDS_FIELDS + RUN_FIELDS

# 排序只认字段名，不认表达式；同值一律按 entity_id 收尾，否则编号不可复现
ORDER_FIELDS = BOUNDS_FIELDS + ENTITY_FIELDS + ("index0",)

# 每次向插件队列投多少步。**不是功能上限**：总数不设上限，分段只是为了不让一条请求
# 把主线程队列堵死——实测 ≥100 步的一条请求必然 30 秒超时且客户端什么都拿不回，
# 而插件还在继续跑，后面的读请求全排在它后面。
DEFAULT_CHUNK_SIZE = 50
MAX_CHUNK_SIZE = 500
# 单段跑到这个秒数就认定「插件堵了」：不再投下一段，把已经发生的排队说破
CHUNK_TIMEOUT_SECONDS = 20.0
# 回给模型的失败明细条数：计数一个都不省，明细只列前若干条（口径见 docs/reference/tools.md）
MAX_FAILURE_DETAILS = 20


def split_chunks(total: int, chunk_size: int) -> list[tuple[int, int]]:
    """把 N 步切成 [(起点, 长度), …]：段数由总数决定，总数不设上限。"""

    if total <= 0:
        return []
    return [(start, min(chunk_size, total - start)) for start in range(0, total, chunk_size)]


def normalize_chunk_size(raw: Any) -> int:
    if raw is None:
        return DEFAULT_CHUNK_SIZE
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ExpandError(f"chunk_size 要是整数（收到 {raw!r}）")
    if raw < 1:
        raise ExpandError("chunk_size 至少 1 条；要一次投完就写 1 以上的大数，别写 0")
    return raw


def chunk_plan(total: int, raw: Any) -> dict[str, Any]:
    """生效值 + 是否被夹：段大小是用户能改的参数，改了要能查见。"""

    requested = raw
    value = normalize_chunk_size(raw)
    clamped = value > MAX_CHUNK_SIZE
    applied = MAX_CHUNK_SIZE if clamped else value
    return {"chunk_size": applied, "chunks": len(split_chunks(total, applied)),
            "chunk_size_requested": requested, "chunk_size_clamped": clamped}
# 自取数时每页取多少条：分页是为了让 N 不设上限，不是为了少取
FETCH_PAGE_SIZE = 1000
# 翻页的安全阀：只在后端连「还有没有」都不说时才可能撞到，撞到了要报「没取完」而不是继续转
MAX_FETCH_PAGES = 200

# 允许从 `from.entities` 透传给取数接口的筛选条件，其余键一律拒收。
# `type` 是 cad.list_entities 那侧的键名：两边都认，认了哪边要说破（见 _finish_from）
FROM_ENTITY_KEYS = ("layer", "entity_type", "type", "name_regex", "space",
                    "min_x", "min_y", "max_x", "max_y")


class ExpandError(ValueError):
    """展开阶段的失败：message 说人话并点名缺哪个字段，details 给机器读的那一份。"""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


def _fmt(value: Any, spec: str) -> str:
    """只允许 str.format 的格式说明符（`:03d`、`:.2f`），不经过求值。"""

    if not spec:
        return str(value)
    try:
        return format(value, spec)
    except (TypeError, ValueError) as e:
        raise ExpandError(f"格式说明符 :{spec} 套不进这个值（{type(value).__name__}）：{e}") from e


def run_fields(item: dict[str, Any], *, index: int, total: int) -> dict[str, Any]:
    """把一条实体摊成模板能取的字段表。缺 bounds 不补默认值：坐标错一个数，整张图就错了。"""

    out: dict[str, Any] = {}
    for key in ENTITY_FIELDS:
        out[key] = item.get(key)
    bounds = item.get("bounds")
    if isinstance(bounds, dict):
        mn, mx = bounds.get("min"), bounds.get("max")
        if isinstance(mn, (list, tuple)) and len(mn) >= 2 and isinstance(mx, (list, tuple)) and len(mx) >= 2:
            out["min_x"], out["min_y"] = mn[0], mn[1]
            out["max_x"], out["max_y"] = mx[0], mx[1]
            try:
                out["center_x"] = (float(mn[0]) + float(mx[0])) / 2.0
                out["center_y"] = (float(mn[1]) + float(mx[1])) / 2.0
            except (TypeError, ValueError):
                pass
        else:
            for key in ("min_x", "min_y", "max_x", "max_y"):
                if key in bounds:
                    out[key] = bounds[key]
            if "center_x" in bounds:
                out["center_x"] = bounds["center_x"]
            if "center_y" in bounds:
                out["center_y"] = bounds["center_y"]
    out["index"] = index
    out["index0"] = index - 1
    out["rank"] = index
    out["total"] = total
    return out


def _lookup(fields: dict[str, Any], path: str) -> Any:
    name = path.strip()
    if name not in TEMPLATE_FIELDS:
        raise ExpandError(
            f"模板里的字段 {name} 不存在；能取的是：{', '.join(TEMPLATE_FIELDS)}",
            details={"field": name, "allowed": list(TEMPLATE_FIELDS)},
        )
    value = fields.get(name)
    if value is None:
        raise ExpandError(
            f"字段 {name} 在这条对象上没有值（entity_id={fields.get('entity_id')}），"
            "批量展开不替你补默认值——换个字段，或先把取不到值的对象筛掉",
            details={"field": name, "entity_id": fields.get("entity_id")},
        )
    return value


_PLACEHOLDER = "{{"
_PLACEHOLDER_END = "}}"


def render_text(text: str, fields: dict[str, Any]) -> str:
    """把字符串里的 {{字段}} 换成值；只处理取值与格式化。"""

    out: list[str] = []
    i = 0
    while True:
        start = text.find(_PLACEHOLDER, i)
        if start < 0:
            out.append(text[i:])
            break
        end = text.find(_PLACEHOLDER_END, start)
        if end < 0:
            # 半截占位符多半是模型把 JSON 拼坏了，说破比静默原样发出去强
            raise ExpandError(f"模板里有没闭合的 {{{{：{text[start:start + 40]}")
        path = text[start + 2:end]
        out.append(text[i:start])
        name, _, spec = path.partition(":")
        out.append(_fmt(_lookup(fields, name), spec))
        i = end + 2
    return "".join(out)


def render_arguments(args: dict[str, Any], fields: dict[str, Any]) -> dict[str, Any]:
    """渲染一条操作参数。占位符**独占整个值**时保留原类型（坐标得是数字，不能是字符串）。"""

    out: dict[str, Any] = {}
    for key, value in (args or {}).items():
        out[key] = _render_one(value, fields)
    return out


def _render_one(value: Any, fields: dict[str, Any]) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith(_PLACEHOLDER) and stripped.endswith(_PLACEHOLDER_END) \
                and stripped.count(_PLACEHOLDER) == 1 and _PLACEHOLDER_END not in stripped[2:-2]:
            path = stripped[2:-2]
            name, _, spec = path.partition(":")
            raw = _lookup(fields, name)
            return _fmt(raw, spec) if spec else raw
        return render_text(value, fields)
    if isinstance(value, dict):
        return {k: _render_one(v, fields) for k, v in value.items()}
    if isinstance(value, list):
        return [_render_one(v, fields) for v in value]
    return value


def order_items(items: list[dict[str, Any]], order: dict[str, Any] | None,
                *, total_hint: int) -> list[dict[str, Any]]:
    """按具名字段排序（同值按 entity_id 收尾）。不传 order 就保持取数顺序。"""

    if not order:
        return list(items)
    if not isinstance(order, dict):
        raise ExpandError(f"order 必须是对象，收到 {type(order).__name__}")
    unknown = sorted(set(order) - {"by", "desc"})
    if unknown:
        raise ExpandError(f"order 里有不认识的参数 {unknown}；能用的是 by、desc")
    by = order.get("by")
    if not isinstance(by, str) or not by.strip():
        raise ExpandError("order.by 要写一个字段名，例如 {\"by\": \"center_y\", \"desc\": true}")
    field = by.strip()
    if field not in ORDER_FIELDS:
        raise ExpandError(f"order.by 只能是这些字段：{', '.join(ORDER_FIELDS)}（收到 {field}）",
                          details={"field": field, "allowed": list(ORDER_FIELDS)})
    desc = bool(order.get("desc") or False)
    decorated: list[tuple[Any, str, dict[str, Any]]] = []
    for item in items:
        fields = run_fields(item, index=1, total=total_hint)
        value = fields.get(field)
        if value is None:
            raise ExpandError(
                f"排序字段 {field} 在 entity_id={item.get('entity_id')} 上没有值，"
                "这一批不能按它排序（换个字段，或先把这些对象排除掉）",
                details={"field": field, "entity_id": item.get("entity_id")},
            )
        decorated.append((value, str(item.get("entity_id") or ""), item))
    decorated.sort(key=lambda t: (t[0], t[1]), reverse=desc)
    return [t[2] for t in decorated]


def _finish_from(ents: dict[str, Any], notes: list[str] | None) -> dict[str, Any]:
    """把 from 的筛选收到同一套口径上：键名两边都认、类型值按 DXF 名归一，并且怎么理解都要说破。

    真机上模型写的是 `{"type": "BLOCK"}`：键名与 `cad.list_entities` 一致而与 `from.entities` 不一致，
    值又是常识名（块引用在 DXF 里叫 INSERT）——两处都对不上时服务端一声不吭，整批就取到 0 个对象。
    """

    out = dict(ents)
    if "type" in out:
        alias = out.pop("type")
        if out.get("entity_type") and str(alias or "").strip().upper() != str(out["entity_type"]).strip().upper():
            raise ExpandError(
                f"from 里 type 与 entity_type 给了两个不同值（{alias} / {out['entity_type']}）：留一个就行",
                details={"type": alias, "entity_type": out["entity_type"]},
            )
        out["entity_type"] = alias
        if notes is not None:
            notes.append("from 里的 type 按 entity_type 理解（cad.list_entities 那侧的键名就叫 type）")
    if out.get("entity_type"):
        mapped, note = normalize_entity_type(out["entity_type"])
        if mapped:
            out["entity_type"] = mapped
        if note and notes is not None:
            notes.append(f"entity_type {note}")
    return out


def validate_from(spec: Any, notes: list[str] | None = None) -> dict[str, Any]:
    """from 的形状：`{"entities": {筛选}}`，或者直接就是那个筛选对象。

    两种都收，是因为**让调用方多包一层不带来任何信息**：小模型经常少写一层，
    拒掉它只会换来一次原样重发；收下并把"按哪种形状理解的"回显出来，才是能力泛化。
    没有「点名句柄」那一种：cad.get_entity 的返回里没有 bounds，模板取不到中心点。
    """

    spec = as_object(spec, "from", notes) if spec is not None else None
    if spec is None:
        # 「要写对象，收到 NoneType」这句在小模型身上是死循环：它根本没写 from 这个键，
        # 拿不到"该写什么"就原样重发，连发三次被断路器判死整轮（真机 15:1x 那张截图）。
        raise ExpandError(
            '没给 from：from+each 这一种是"对象清单由服务端自己去取"，from 就是那份筛选条件，'
            '至少给 layer 或 entity_type，例如 {"entities": {"layer": "PP-COM", "type": "INSERT"}}；'
            "要是你打算把每个对象逐条写全，就删掉 each 只留 ops")
    ents = spec.get("entities")
    if ents is None:
        # 裸筛选形状：键必须全部是认识的筛选条件，否则就是写错了，不能猜
        bad = sorted(set(spec) - set(FROM_ENTITY_KEYS))
        if bad or not spec:
            unknown = f"里有不认识的参数 {bad}" if bad else "是空的"
            raise ExpandError(
                f"from {unknown}；要么直接写筛选条件（{', '.join(FROM_ENTITY_KEYS)}），"
                "要么包一层 entities")
        if notes is not None:
            notes.append("from 按裸筛选条件理解（没包 entities 那一层）")
        return _finish_from(dict(spec), notes)
    if ents is not None:
        ents = as_object(ents, "from.entities", notes)
    bad = sorted(set(ents) - set(FROM_ENTITY_KEYS))
    if bad:
        raise ExpandError(
            f"from.entities 里有不认识的筛选 {bad}；能用的是：{', '.join(FROM_ENTITY_KEYS)}",
            details={"unknown": bad, "allowed": list(FROM_ENTITY_KEYS)},
        )
    return _finish_from(dict(ents), notes)


def as_object(value: Any, name: str, notes: list[str] | None = None) -> dict[str, Any]:
    """对象参数有时被**整体编码成 JSON 字符串**送来（真机 22:52 那三轮 `from` 就是这样）。

    拒掉它只会换来一次原样重发；解开并把"按什么理解的"说破，才是把这条路走通。
    只在字符串明显是个 `{...}` 时才解，别的形状仍然拒——不猜。
    """

    if isinstance(value, dict):
        return unquote_keys(value, name, notes)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
            except Exception as ex:
                raise ExpandError(f"{name} 是一段解不开的 JSON 字符串：{text[:80]}（{ex}）")
            if isinstance(parsed, dict):
                if notes is not None:
                    notes.append(f"{name} 是按 JSON 字符串收到并解开的（直接写对象即可，不必再包一层引号）")
                return unquote_keys(parsed, name, notes)
        raise ExpandError(f"{name} 要写对象，收到字符串 {text[:60]}")
    raise ExpandError(f"{name} 要写对象，收到 {type(value).__name__}")


def normalize_order(order: Any, notes: list[str] | None = None) -> dict[str, Any] | None:
    """order 认三种写法：不写、`{"by": 字段, "desc": 布尔}`、字符串 `"字段"` / `"-字段"`。

    字符串带减号表示倒序是通用写法，不该逼调用方拼对象；理解成什么都要回显。
    """

    if order is None:
        return None
    if isinstance(order, str):
        text = order.strip()
        if text.startswith("{"):
            # 整体被编码成字符串的对象：先解开再按对象那条走（as_object 会把它记进 notes）
            return as_object(text, "order", notes)
        if not text:
            raise ExpandError("order 是个空字符串；要写字段名，例如 center_x 或 -center_x")
        desc = text.startswith("-")
        field = text.lstrip("-").strip()
        if not field:
            raise ExpandError("order 只写了减号，没写字段名；例如 -center_x")
        if notes is not None:
            notes.append(f"order 按字符串理解：{field} {'从大到小' if desc else '从小到大'}")
        return {"by": field, "desc": desc}
    if isinstance(order, dict):
        order = as_object(order, "order", notes)
        by = order.get("by")
        if isinstance(by, str):
            clean = by.strip().strip(QUOTE_CHARS).strip()
            desc_flag = clean.startswith("-")
            clean = clean.lstrip("-").strip()
            if clean != by or desc_flag:
                order = {**order, "by": clean}
                if notes is not None:
                    notes.append(f"order.by 按 {clean} 理解（去掉了多余的引号{'' if not desc_flag else '与开头的减号'}）")
            if desc_flag:
                order = {**order, "desc": True}
        desc = order.get("desc")
        if isinstance(desc, str):
            order = {**order, "desc": desc.strip().strip(QUOTE_CHARS).strip().lower()
                     in ("true", "1", "yes", "on", "desc")}
        return order
    raise ExpandError(f"order 要写字段名或 {{\"by\": ..., \"desc\": ...}}，收到 {type(order).__name__}")


_SCALAR_TYPES: dict[str, tuple[type, ...]] = {
    "number": (int, float),
    "integer": (int,),
    "string": (str,),
    "boolean": (bool,),
}

_WANT_CN = {"number": "数字", "integer": "整数", "string": "字符串", "boolean": "布尔值"}


def _shape(value: Any) -> str:
    """把「你给的是什么」说清楚：对象要露出内容片段，模型才知道自己写成了 schema。"""

    if isinstance(value, dict):
        return f"一个对象（{json.dumps(value, ensure_ascii=False)[:120]}）"
    if isinstance(value, list):
        return f"一个数组（{len(value)} 项）"
    return f"{type(value).__name__}（{str(value)[:60]}）"


def check_capability(tool: str, *, atomic: bool, index: int | None = None) -> None:
    """这条操作能不能整批下发——`ops` 与 `from`+`each` **共用这一个判据**。

    以前只有 from+each 这条路查过，`ops` 直接把 `atomic=true` 发下去，撞的是 C# 尾部那句
    `throw new InvalidOperationException("unsupported tool")`：模型收到一句没头没尾的运行时异常，
    读不懂就原样重发（真机 10:48 连发 6 次）。同一判据写两处，迟早分家。
    """

    where = f"第 {index + 1} 步" if isinstance(index, int) else "这一步"
    if tool not in BATCH_CAPABLE_TOOLS:
        raise ExpandError(
            f"{tool} {where}不能整批下发：插件的批量链只认 {len(BATCH_CAPABLE_TOOLS)} 类（"
            + ", ".join(sorted(BATCH_CAPABLE_TOOLS)) + "）。"
            "这一类要么单独调用，要么先在插件 CadOps.Batch.cs 的批量分派链里补上这一类",
            details={"tool": tool, "index": index, "batch_capable": sorted(BATCH_CAPABLE_TOOLS)},
        )
    if atomic and tool not in BATCH_ATOMIC_TOOLS:
        raise ExpandError(
            f"{tool} {where}不能放进原子批：它是非事务性操作（改视口/切布局），"
            f"atomic=true 的一个事务装不下它。去掉 atomic 或设为 false 即可逐项下发",
            details={"tool": tool, "index": index, "atomic_capable": sorted(BATCH_ATOMIC_TOOLS)},
        )


def check_arguments(tool: str, arguments: dict[str, Any], declared: dict[str, Any],
                    *, index: int | None = None) -> None:
    """按目标工具声明的参数类型逐个核一遍：不合规就点名拒收，不丢给后端去抛强转错误。

    真机 10:48 那一轮就是这个洞：模型把 JSON-schema 片段当参数值写了
    `{"x": {"type": "NUMBER"}}`，插件回「无法将 Dictionary…转换为 IConvertible」，
    模型读不懂这句，同一个错原样重发 6 次，每一轮还把上下文往上撑。
    `ops` 与 `each` 两条路共用这一个判据，不分两套口径。
    """

    where = f"第 {index + 1} 步" if isinstance(index, int) else "这一步"
    props = declared or {}
    unknown = sorted(k for k in arguments if k not in props)
    if unknown:
        hint = f"；能用的参数：{', '.join(sorted(props))}" if props else "；这个工具不接参数"
        raise ExpandError(
            f"{tool} {where}写了不认识的参数 {unknown[0]}{hint}",
            details={"tool": tool, "index": index, "unknown": unknown, "allowed": sorted(props)},
        )
    for key, value in arguments.items():
        want = str((props.get(key) or {}).get("type") or "")
        if want == "array":
            if not isinstance(value, list):
                raise ExpandError(f"{tool} {where}的 {key} 要是一个数组，你给的是{_shape(value)}",
                                  details={"tool": tool, "index": index, "field": key, "want": want})
            continue
        if want == "object":
            if not isinstance(value, dict):
                raise ExpandError(f"{tool} {where}的 {key} 要是一个对象，你给的是{_shape(value)}",
                                  details={"tool": tool, "index": index, "field": key, "want": want})
            continue
        allowed = _SCALAR_TYPES.get(want)
        if allowed is None:
            continue
        if isinstance(value, bool) and want in ("number", "integer"):
            raise ExpandError(f"{tool} {where}的 {key} 要是一个{_WANT_CN[want]}，你给的是 true/false",
                              details={"tool": tool, "index": index, "field": key, "want": want})
        # 与单条调用同一口径：cad.add_text 走 get_float 时 "x": "10" 本来就是拒的（expected number），
        # 而批量内层以前什么都不核、原样转给插件——那是 D1 那条老洞。两条路一套判据。
        if not isinstance(value, allowed):
            example = ("499403.86" if want in ("number", "integer")
                       else '"PP-COM"' if want == "string" else "true")
            raise ExpandError(
                f'{tool} {where}的 {key} 要写一个{_WANT_CN[want]}，你给的是{_shape(value)}；'
                f'直接写值，例如 "{key}": {example}',
                details={"tool": tool, "index": index, "field": key, "want": want,
                         "got_type": type(value).__name__},
            )
        # 声明了枚举就要核：单条调用会拒的值，批量里悄悄收下就等于两条路口径分家
        choices = (props.get(key) or {}).get("enum")
        if isinstance(choices, list) and choices and isinstance(value, str):
            allowed_vals = [str(c) for c in choices]
            if value.strip().lower() not in [a.strip().lower() for a in allowed_vals]:
                raise ExpandError(
                    f'{tool} {where}的 {key} 只认 {", ".join(allowed_vals)}，你给的是 {value}；'
                    "写法不在清单里时后端会按默认口径画，成品会和你以为的不一样",
                    details={"tool": tool, "index": index, "field": key, "allowed": allowed_vals},
                )


def validate_each(spec: Any, notes: list[str] | None = None) -> tuple[str, dict[str, Any]]:
    """each 的形状：`{"tool": ..., "arguments": {...}}`，或把参数直接平铺在 tool 旁边。

    平铺也收：多包一层 `arguments` 不带来任何信息，拒掉只换来一次原样重发。
    怎么理解的必须回显（notes），不许静默替调用方补结构。
    """

    spec = as_object(spec, "each", notes) if spec is not None else None
    if spec is None:
        raise ExpandError(
            '没给 each：each 是"每个对象做什么"那一份模板，写成 '
            '{"tool": "cad.add_text", "arguments": {"text": "ZK{{index}}", "height": 2, '
            '"on_entity_id": "{{entity_id}}"}}；坐标不必自己算，模板能取 '
            "entity_id/center_x/center_y/index/rank；要是你打算逐条写全清单，就删掉 from 只留 ops")
    tool = spec.get("tool")
    if not isinstance(tool, str) or not tool.strip():
        raise ExpandError("each.tool 要写 MCP 工具名（带点号），例如 cad.add_text")
    args = spec.get("arguments")
    if args is None:
        flat = {k: v for k, v in spec.items() if k != "tool"}
        if not flat:
            raise ExpandError("each 缺少必填参数 arguments；"
                              "要写成 {\"tool\": \"cad.add_text\", \"arguments\": {...}}")
        if notes is not None:
            notes.append("each 的参数按平铺理解（没包 arguments 那一层）")
        return tool.strip(), unquote_keys(flat, "each 的参数", notes)
    if not isinstance(args, dict):
        raise ExpandError(f"each.arguments 必须是对象，收到 {type(args).__name__}")
    junk = sorted(set(spec) - {"tool", "arguments"})
    if junk:
        # 真机取样里模型往 each 里塞过 additionalProperties：照旧收下就是静默丢参数
        raise ExpandError(f"each 里有不认识的参数 {junk}；能写的键是 tool 与 arguments",
                          details={"unknown": junk, "allowed": ["tool", "arguments"]})
    return tool.strip(), unquote_keys(args, "each.arguments", notes)


async def collect_items(*, list_entities: Callable[..., Awaitable[dict[str, Any]]],
                        entities_filter: dict[str, Any],
                        page_size: int = FETCH_PAGE_SIZE) -> tuple[list[dict[str, Any]], bool]:
    """按游标翻页把对象取完（N 不设上限）。

    返回（对象清单, 是否取完）。取不完是要说破的缺陷，不是可以悄悄少画的理由。
    """

    out: list[dict[str, Any]] = []
    offset = 0
    pages = 0
    while True:
        pages += 1
        if pages > MAX_FETCH_PAGES:
            # 后端既不说 has_more 又页页给满，这里就会一直要下去。到顶就如实报「没取完」，
            # 宁可少画并说破，也不许在这里转圈把一轮对话钉死
            return out, False
        r = await list_entities(entity_type=entities_filter.get("entity_type"),
                                layer=entities_filter.get("layer"),
                                limit=page_size, offset=offset,
                                space=entities_filter.get("space"),
                                min_x=entities_filter.get("min_x"), min_y=entities_filter.get("min_y"),
                                max_x=entities_filter.get("max_x"), max_y=entities_filter.get("max_y"),
                                name_regex=entities_filter.get("name_regex"),
                                include_props=None, include_total=None, include_stats=None)
        items, has_more, next_offset = _page_of(r)
        if _backend_failed(r):
            # CAD 没连上 / 当前文档不可用时，取回的就是空清单。把它说成「筛选条件写错」
            # 会把模型支去改条件，而不是去把 CAD 打开——错误文案要说对方向
            raise ExpandError(
                "服务端自取对象清单失败：CAD 侧没响应（"
                f"{_backend_error(r)}）。这不是筛选条件写错，先把 CAD 与插件起起来再跑这一批",
                details={"from": entities_filter, "stage": "collect_items"},
            )
        out.extend(items)
        if has_more is False:
            return out, True
        if has_more is None and len(items) < page_size:
            # 后端压根没给「还有没有」的信号：短页就是取完的证据，满页还得再要一页确认
            return out, True
        nxt = next_offset if next_offset is not None else offset + len(items)
        if not items or nxt <= offset:
            # 说还有下一页却不前进：如实报「没取完」，既不在这死循环，也不悄悄少画
            return out, False
        offset = nxt


def _backend_ok(result: Any) -> Any:
    if isinstance(result, dict):
        return result.get("ok")
    return getattr(result, "ok", None)


def _backend_failed(result: Any) -> bool:
    return _backend_ok(result) is False


def _backend_error(result: Any) -> str:
    data = getattr(result, "data", None)
    if data is None and isinstance(result, dict):
        data = result.get("data")
    if isinstance(data, dict):
        inner = data.get("data") if isinstance(data.get("data"), dict) else {}
        for source in (inner, data):
            for key in ("error", "message", "error_type"):
                value = source.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()[:160]
    return str(data or result)[:160]


def _page_of(result: Any) -> tuple[list[dict[str, Any]], bool | None, int | None]:
    """从一页取数结果里拿（对象清单, 还有没有下一页, 下一页游标）。

    `has_more` 三态：True/False 是后端说了的，None 是它压根没给信号——
    少了这一态，「没给信号的一满页」会被当成取完，批量就少画一截还不吭声。

    这条链上有三种形状，都得认：桥接层的 CadResponse.data、MCP 工具结果的 data.data 双嵌套、
    以及 mock 直接给的 dict。解析浅一层就会把「取到了」当成「一条都没有」。
    """

    data = getattr(result, "data", None)
    if data is None and isinstance(result, dict):
        data = result.get("data")
    if isinstance(data, dict) and "entities" not in data and isinstance(data.get("data"), dict):
        data = data["data"]
    if not isinstance(data, dict):
        return [], None, None
    items = data.get("entities")
    if not isinstance(items, list):
        items = data.get("items")
    clean = [i for i in (items or []) if isinstance(i, dict)]
    signals = [data[key] for key in ("has_more", "truncated") if key in data]
    has_more: bool | None = any(bool(s) for s in signals) if signals else None
    nxt = data.get("next_offset")
    return clean, has_more, (nxt if isinstance(nxt, int) and not isinstance(nxt, bool) else None)


def _failure_text(entry: dict[str, Any]) -> str:
    """一条失败步骤的人话原因：C# 把错误放在 error 或 data.error 里，两处都得看。"""

    err = entry.get("error")
    if isinstance(err, str) and err.strip():
        return err.strip()
    data = entry.get("data")
    if isinstance(data, dict):
        for key in ("error", "message"):
            v = data.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return "插件没给失败原因"


def summarize(*, planned: int, bridge_data: Any, dry_run: bool,
              samples: list[dict[str, Any]], order: dict[str, Any] | None,
              tool: str, fetched_all: bool, interpreted: list[str] | None = None,
              chunk_report: list[dict[str, Any]] | None = None,
              chunk_plan: dict[str, Any] | None = None,
              stopped_after: int | None = None, backend_error: Any = None,
              skipped: int = 0) -> dict[str, Any]:
    """把整批下发折算成模型看得懂、界面数得清的几行。

    计数一个都不省（planned/sent/succeeded/failed），失败明细只列前若干条并明说还有多少；
    插件少回了步骤数时不许把它算成成功——那是"看起来完成了"的另一条路。
    """

    out: dict[str, Any] = {
        "dispatch": "bridge_batch",
        "tool": tool,
        "dry_run": dry_run,
        "planned": planned,
        "samples": samples,
    }
    if skipped:
        # 续投时跳过了多少个必须回显：调用方要能核对「这批是从第 skip+1 个开始做的」
        out["skipped"] = skipped
    if order:
        out["order"] = order
    if interpreted:
        # 宽容收下的形状必须说破怎么理解的：静默替调用方补结构，出事时就没人知道是谁补的
        out["interpreted"] = list(interpreted)
    if chunk_plan:
        out["chunk_size"] = chunk_plan.get("chunk_size")
        out["chunks_planned"] = chunk_plan.get("chunks")
        if chunk_plan.get("chunk_size_clamped"):
            out["chunk_size_requested"] = chunk_plan.get("chunk_size_requested")
            out["chunk_size_clamped"] = True
    if dry_run:
        out.update({"sent": 0, "succeeded": 0, "failed": 0,
                    "note": "dry_run=true：只算不发，图纸一个都没动"})
        return out

    results = bridge_data.get("results") if isinstance(bridge_data, dict) else None
    if not isinstance(results, list):
        out.update({"sent": None, "succeeded": None, "failed": None,
                    "ok": False,
                    "error": {"type": "no_batch_report",
                              "message": "批量已经下发，但插件没回逐步结果，成功几条无从核对——"
                                         "用 cad.list_entities 回读实体数确认，别当成全部成功"}})
        return out

    failures = [r for r in results if isinstance(r, dict) and not r.get("ok")]
    by_tool: dict[str, dict[str, int]] = {}
    for r in results:
        # 分工具记账：手写 ops 能混好几种操作，只报一个总成功数就没法把账落到具体工具上
        # （桌面端的完成度对照正是拿「内层工具成功几次」当分母）
        if not isinstance(r, dict):
            continue
        name = str(r.get("tool") or "").strip()
        if not name:
            continue
        entry = by_tool.setdefault(name, {"succeeded": 0, "failed": 0})
        entry["succeeded" if r.get("ok") else "failed"] += 1
    created = []
    for r in results:
        if not isinstance(r, dict) or not r.get("ok"):
            continue
        data = r.get("data")
        if isinstance(data, dict):
            eid = data.get("entity_id") or data.get("handle")
            if eid:
                created.append(str(eid))
    out.update({
        "atomic": bool(bridge_data.get("atomic")) if isinstance(bridge_data.get("atomic"), bool) else None,
        "sent": len(results),
        "succeeded": len(results) - len(failures),
        "failed": len(failures),
        "failures": [{"index": r.get("index"), "tool": r.get("tool") or tool,
                      "error": _failure_text(r)} for r in failures[:MAX_FAILURE_DETAILS]],
        "failures_more": max(0, len(failures) - MAX_FAILURE_DETAILS),
        "created_entity_ids": created[:5],
        "created_total": len(created),
    })
    if by_tool:
        out["by_tool"] = by_tool
    if bridge_data.get("rolled_back"):
        # 插件报了整批回滚：逐步结果里那些 entity_id 是作废句柄，图里没有。
        # 不把 succeeded 归零、不把话说明，模型下一轮就会拿它们当"刚画好的实体"继续操作
        out["rolled_back"] = True
        out["voided_steps"] = bridge_data.get("voided_steps")
        out["succeeded"] = 0
        out["created_entity_ids"] = []
        out["created_total"] = 0
        if by_tool:
            # 记账也必须跟着作废：不然桌面端会拿「内层工具成功 500 次」去对完成度，
            # 而图上一条都没有
            out["by_tool"] = {k: {"succeeded": 0, "failed": v["succeeded"] + v["failed"]}
                              for k, v in by_tool.items()}
        out["warning"] = (f"整批已回滚：投出去的 {out.get('sent')} 步结果全部作废"
                          "（列出的 entity_id 图里不存在），这一批实际什么都没落下")
    if len(results) != planned and stopped_after is None and not bridge_data.get("rolled_back"):
        # 少回步骤 = 有一批根本没执行报告，必须点名，不能只报 succeeded。
        # 提前停手的情况另有更准的那句（还有 N 步没投），这里不再叠一条自相矛盾的
        out["not_reported"] = planned - len(results)
        out["warning"] = (f"计划 {planned} 步，插件只回了 {len(results)} 步，"
                          f"有 {planned - len(results)} 步没有执行报告，别当成已完成")
    if out["succeeded"] and not created:
        # 有些操作本来就不产生新实体（改图层、删除），有些是插件没回句柄：两种都得说破，
        # 否则界面上「成功 500 步 · 新建 0 个」会被读成什么都没发生
        out["created_note"] = ("这一步没有回句柄：可能是这类操作本来就不新建实体，"
                               "也可能是插件没带 entity_id——要确认图面上有没有变化，用 cad.list_entities 数实体")
    if chunk_report:
        out["chunk_report"] = chunk_report
        out["chunks_ran"] = len(chunk_report)
        spent = sum(int(c.get("elapsed_ms") or 0) for c in chunk_report)
        returned = sum(int(c.get("returned") or 0) for c in chunk_report)
        out["elapsed_ms"] = spent
        out["slowest_chunk_ms"] = max(int(c.get("elapsed_ms") or 0) for c in chunk_report)
        if returned:
            # 每步真实代价回显出来：下一次跑批前就知道该把 chunk_size 设多大，不用猜
            out["per_step_ms"] = round(spent / returned, 1)
    if stopped_after is not None:
        # 「没投」要按**投出去多少步**算，不是按回数：超时那一段已经投了，只是没回
        attempted = sum(int(c.get("steps") or 0) for c in (chunk_report or []))
        out["stopped_after_chunk"] = stopped_after
        out["attempted"] = attempted
        out["not_sent"] = max(0, planned - attempted)
        out["warning"] = (
            f"第 {stopped_after} 段之后停手，已经投出 {attempted} 步（插件回了 {len(results)} 步），"
            f"还有 {out['not_sent']} 步没投。原因：{str(backend_error)[:160]}。"
            "插件那一段可能还在跑——继续投只会把队列堵得更死；"
            "先读一次 cad.get_drawing_info 确认不堵了，把同一份 from+each+order 的 skip 设成已确认落图的步数"
            "（回数少于投数，中间那几步要以回读为准），再用更小的 chunk_size 接着投；"
            "别整批重发，已落图的对象会被再画一遍")
    if not fetched_all:
        out["warning"] = (out.get("warning", "") +
                          " 对象清单没取完（翻页中断），这一批只覆盖了已取回的部分").strip()
    return out
