"""回答与取数的对照：程序只把自己知道的那份数摆出来，不替模型判断谁对谁错。

真机上出现过：工具 `returned=500`，回答写「共计 230 个」并逐条列了 118 行后被输出上限掐断。
直接判它"数错了"是冤枉——它可能只数了其中的块实体，口径本来就不同。
所以这里只做两件事：把**客观数**并列出来；以及在明明被截断却用"所有/全部"收尾时说破这层矛盾。
"""

from __future__ import annotations

import re
from typing import Any

from cad_chat_desktop.drawing_checklist import count_claims

# 声称"数清了"的措辞：宁可漏报也不误报，所以只收这几个明确的词
_TOTAL_CLAIM = re.compile(r"(共计|总共|总计|合计|一共|共有)\s*约?\s*(\d+)\s*(个|条|行|块|处|种)")
# 声称"这一轮画了第 a 到第 b 条"：真机上出现过 3 次调用答「序号 1 - 10」、下一轮 0 次调用答「序号 11 - 20」
_SEQ_CLAIM = re.compile(r"序号\s*([0-9]{1,5})\s*[—–\-~～至到]\s*([0-9]{1,5})")
# 带前缀的编号区间：真机 09:46 那轮写的是「(ZK1 - ZK20)」，上面那条要求出现"序号"两字，抓不到。
# 前缀字母是必须的——不然「2010-2020 年」这种年份区间会被当成做了 11 件。
_PREFIXED_RANGE = re.compile(r"[A-Za-z]{1,6}\s*([0-9]{1,5})\s*[—–\-~～至到]\s*[A-Za-z]{0,6}\s*([0-9]{1,5})")
# 「正在处理前 20 个」「已完成前 10 个」：动词 + 前 N 个 才算自称做了 N 件。
# 只写"前 5 条样例"不算——那是提示词第 10 条让它做的摘要，抓它会天天误伤。
_PROGRESS_CLAIM = re.compile(r"(正在处理|已开始|已经开始|已处理|已完成|绘制了|添加了|标注了|做了)"
                             r"\s*(?:第\s*)?(?:前|头)?\s*([0-9]{1,5})\s*(?:个|条|行|块|处|张|步)")
# 承诺式收尾：本轮已经收口了，"请稍候，我将开始执行"之后不会再有任何动作
_PENDING_PROMISE = ("请稍候", "我将开始", "接下来我将", "马上开始执行", "我将陆续", "我会持续")
# 声称"一个不落全做完了"的措辞：audit_answer 拿它对照 truncated/has_more，
# completion_gap_note 拿它对照写操作数——同一个说法一份表，不留两条近义元组各自漂移
_CLAIMS_ALL = ("所有", "全部", "全都", "每一个", "均已", "无遗漏", "都已完成")


def _authoritative(points: list[dict[str, Any]]) -> dict[str, Any] | None:
    """本轮"最有底气"的那个数：优先总条数，其次最大的一页。"""

    best: dict[str, Any] | None = None
    for p in points or []:
        if not isinstance(p, dict):
            continue
        got = p.get("returned")
        if not isinstance(got, int) or isinstance(got, bool):
            continue
        if best is None or got > int(best.get("returned") or 0):
            best = p
    return best


def audit_answer(text: str, points: list[dict[str, Any]]) -> str:
    """返回一句对照说明；没有可对照的事实就返回空串。"""

    answer = str(text or "")
    if not answer:
        return ""
    best = _authoritative(points)
    if best is None:
        return ""
    got = int(best.get("returned") or 0)
    tool = str(best.get("tool") or "取数工具")
    cut = bool(best.get("truncated") or best.get("has_more"))
    exact = best.get("total")
    if not isinstance(exact, int):
        exact = best.get("total_matched")
    parts: list[str] = []

    claim = _TOTAL_CLAIM.search(answer)
    if claim:
        n = int(claim.group(2))
        if n != got and not (isinstance(exact, int) and n == exact):
            basis = f"范围内共 {exact} 条" if isinstance(exact, int) else f"这一页返回 {got} 条"
            parts.append(
                f"口径对照：回答写「{claim.group(0)}」，而本轮 {tool} {basis}。"
                "两个数口径不同不代表谁错（它可能只数了其中一类），请核对后再用。"
            )

    if cut and any(w in answer for w in _CLAIMS_ALL):
        more = f"next_offset={best.get('next_offset')}" if best.get("next_offset") is not None else "没给游标"
        clamped = ""
        if best.get("cap_clamped"):
            clamped = f"，且请求的 {best.get('cap_requested')} 被后端夹到 {best.get('cap_applied')}"
        parts.append(
            f"⚠ 回答用了「所有/全部」这类收尾，但 {tool} 这一页**没取完**"
            f"（truncated=true{clamped}，{more}）：结论只覆盖了已取回的部分。"
        )

    return "\n".join(parts)


def record_write_call(counts: dict[str, int], name: str, result: dict[str, Any],
                      write_tools: set[str]) -> None:
    """给本轮的写操作记账：完成度对照要有个不掺水的分母。

    一次 `cad.batch` 成功 500 步就算 500 次——不分这一步，批量这条路会被自己的护栏
    判成「只调了一次工具却声称画了 500 个」。判据与确认卡同源（tools/list 的 annotations）。
    """

    if not isinstance(result, dict) or result.get("ok") is not True:
        return
    if name not in write_tools:
        return
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    if name == "cad.batch":
        by_tool = data.get("by_tool")
        if isinstance(by_tool, dict) and by_tool:
            # 手写 ops 的批量能混几种操作，账要落到各自头上；整批回滚时服务端已把 succeeded 归零
            for inner, tally in by_tool.items():
                if isinstance(tally, dict) and isinstance(tally.get("succeeded"), int):
                    key = str(inner)
                    counts[key] = counts.get(key, 0) + int(tally["succeeded"])
            return
        if isinstance(data.get("succeeded"), int) and isinstance(data.get("tool"), str):
            inner = str(data["tool"])
            counts[inner] = counts.get(inner, 0) + int(data["succeeded"])
            return
    counts[name] = counts.get(name, 0) + 1


# 必须配一个"动手"的动词才算自称做完了：只说"都已列出"是读类摘要，不该拿写操作数去比
_ACTION_DONE = ("完成", "标注", "绘制", "画完", "添加", "插入", "改好", "设置", "删除", "做完")


def _objects_read(points: list[dict[str, Any]] | None) -> int:
    """本轮取数事实里最大的那个对象数（total 优先，其次 returned）。"""

    best = 0
    for p in points or []:
        if not isinstance(p, dict):
            continue
        for key in ("total", "returned", "total_matched"):
            value = p.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value > best:
                best = value
    return best


def completion_gap_note(answer: str, writes: dict[str, int] | None,
                        points: list[dict[str, Any]] | None = None) -> str:
    """回答声称做了多少件事，与本轮真发出去的写操作做差。数不出来就不说话。

    零调用那条护栏管不到这种：轮次里**有**真调用，只是数量对不上。
    真机实测「3 次 add_text 答已完成序号 1-10」「0 次调用答第 2 批序号 11-20 已完成」，
    两句都长得像正常汇报，只有拿调用记录当分母才看得出差多少个。
    """

    text = str(answer or "")
    if not text:
        return ""
    counts = {str(k): int(v or 0) for k, v in (writes or {}).items()}
    total = sum(counts.values())
    parts: list[str] = []

    # 汇总型声称：跟"本轮一共真发了几次写操作"比。
    # 一句话里常有两种写法（「正在处理前 20 个」+「ZK1 - ZK20」），只按最大的那一个说一句，
    # 三条重复的红字会把真正那条信息淹掉
    best: tuple[str, int] | None = None
    for pat in (_SEQ_CLAIM, _PREFIXED_RANGE):
        for m in pat.finditer(text):
            first, last = int(m.group(1)), int(m.group(2))
            if last >= first:
                label, claimed = m.group(0).strip(), last - first + 1
                if best is None or claimed > best[1]:
                    best = (label, claimed)
    prog = _PROGRESS_CLAIM.search(text)
    if prog and (best is None or int(prog.group(2)) > best[1]):
        best = (prog.group(0).strip(), int(prog.group(2)))

    if best and best[1] > total:
        parts.append(
            f"口径对照：回答称本轮做了「{best[0]}」共 {best[1]} 件，"
            f"而本轮真正发出去的写操作只有 {total} 次。差的那些图面上没有；"
            "要确认用 cad.list_entities 回读数一遍再用。"
        )

    # 「所有 500 个块都已完成标注」：声称的是**对象数**，不是操作数，上面几种写法都抓不到。
    # 对象数取本轮取数事实里最大的那个（total 优先），比抠中文数量词可靠
    objects = _objects_read(points)
    if not parts and objects and 0 < total < objects \
            and any(w in text for w in _CLAIMS_ALL) \
            and any(v in text for v in _ACTION_DONE):
        parts.append(
            f"口径对照：回答称「所有/全部…已完成」，本轮取到的对象有 {objects} 个，"
            f"而本轮真正发出去的写操作只有 {total} 次——至少还差 {objects - total} 件没做。"
            "对象几十上百时用 cad.batch 一次整批下发，不要逐个发调用。"
        )

    # 汇总那条已经说破了，就不再按工具重复一遍：同一轮里两句红字讲的是同一件事，
    # 用户只会读第一句
    if not parts:
        for tool, n in count_claims(text).items():
            got = counts.get(tool, 0)
            if n > got:
                parts.append(
                    f"口径对照：回答里说「{n} 个」（按说法算给 {tool}），本轮该工具成功的调用是 {got} 次。"
                    "两个数不一致，以回读为准。"
                )

    if parts and any(w in text for w in _PENDING_PROMISE):
        # 「请稍候，我将开始执行」是这一类里最坑人的一句：回合已经收口，之后不会再有任何动作
        parts.append("⚠ 回答以「请稍候/我将开始」收尾，但本轮已经结束了——不会再有下一步，"
                     "要么让它接着做，要么让它一次整批下发。")

    return "\n".join(parts)


# 判"坐标是编的"要够多的读到的点当参照，也要够多次写才像一批标注：
# 一次在原点画个十字不该被念，50 次逐个发才谈得上"抄数抄成了等差数列"
_MIN_READ_POINTS = 20
_MIN_WRITES = 5
# 两两配对的上限：500 读 × 500 写就是 25 万次开方，界面上会卡
_MAX_PAIRS = 300_000


def _pt(x: Any, y: Any) -> tuple[float, float] | None:
    """执行_pt相关逻辑。"""

    try:
        return float(x), float(y)
    except (TypeError, ValueError):
        return None


def _center_from_item(item: Any) -> tuple[float, float] | None:
    """一条实体记录的中心：插件给 bounds{min,max}，别处也可能给扁平 min_x/max_x，两种都认。"""

    if not isinstance(item, dict):
        return None
    b = item.get("bounds")
    if isinstance(b, dict):
        mn, mx = b.get("min"), b.get("max")
        if isinstance(mn, (list, tuple)) and len(mn) >= 2 and isinstance(mx, (list, tuple)) and len(mx) >= 2:
            return _pt((float(mn[0]) + float(mx[0])) / 2.0, (float(mn[1]) + float(mx[1])) / 2.0)
        if all(k in b for k in ("min_x", "min_y", "max_x", "max_y")):
            return _pt((float(b["min_x"]) + float(b["max_x"])) / 2.0,
                       (float(b["min_y"]) + float(b["max_y"])) / 2.0)
    return None


def read_positions(result: Any) -> list[tuple[float, float]]:
    """从一次读类结果里抠出对象中心（桌面端不 import 服务端，所以这份解析自己写）。"""

    if not isinstance(result, dict):
        return []
    data = result.get("data")
    if isinstance(data, dict) and "entities" not in data and isinstance(data.get("data"), dict):
        data = data["data"]
    if not isinstance(data, dict):
        return []
    out: list[tuple[float, float]] = []
    for key in ("entities", "items", "points"):
        rows = data.get(key)
        if not isinstance(rows, list):
            continue
        for item in rows:
            c = _center_from_item(item)
            if c is not None:
                out.append(c)
        if out:
            break
    return out


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _median(values: list[float]) -> float:
    """执行_median相关逻辑。"""

    v = sorted(values)
    n = len(v)
    if not n:
        return 0.0
    mid = n // 2
    return v[mid] if n % 2 else (v[mid - 1] + v[mid]) / 2.0


def _spacing(points: list[tuple[float, float]]) -> float:
    """点与点之间的典型间距：拿「每个点到别的点的最近距离」的中位数，比拿总范围除以条数稳。"""

    step = max(1, int((len(points) / 60.0) ** 0.5))
    picked = points[::step]
    nearest: list[float] = []
    for i, p in enumerate(picked):
        best = min((_dist(p, q) for j, q in enumerate(points) if j != i), default=0.0)
        if best > 0:
            nearest.append(best)
    return _median(nearest)


def fabricated_positions(read_pts: list[tuple[float, float]],
                         write_pts: list[tuple[float, float]]) -> str:
    """写下去的落点与本轮读到的对象对不上时说破——真机实测：模型抄 500 个中心坐标抄成了等差数列。

    判据是两条一起：没有一个落点与读到的任何对象重合，且中位距离比对象间距还远。
    只中一条不响：故意偏移的引线标注会中第二条，单发几条会中第一条。
    话术也留了退路（"有意的就忽略"），这条是提醒不是拦截。
    """

    if len(read_pts) < _MIN_READ_POINTS or len(write_pts) < _MIN_WRITES:
        return ""
    if len(read_pts) * len(write_pts) > _MAX_PAIRS:
        keep = max(_MIN_WRITES, _MAX_PAIRS // len(read_pts))
        write_pts = write_pts[:keep]
    spacing = _spacing(read_pts)
    if spacing <= 0:
        return ""
    tol = max(1e-6, spacing * 0.001)
    nearest = [min(_dist(w, r) for r in read_pts) for w in write_pts]
    hits = sum(1 for d in nearest if d <= tol)
    med = _median(nearest)
    if hits:
        return ""
    if med > spacing:
        return (f"口径对照：本轮写下去的 {len(write_pts)} 个落点，没有一个与读到的对象中心重合，"
                f"离最近对象的中位距离 {med:.2f} 已经大于对象间距 {spacing:.2f}"
                "——这些坐标不像从读到的数据里取的。要标到对象中心就别自己算：单发用 cad.add_text 的 "
                "on_entity_id（中心由 CAD 按该对象算），整批用 cad.batch 的 from+each（坐标由服务端填）。"
                "若这是有意的偏移（比如引线标注），忽略本条。")
    # 真机 18:47 那一轮钻的就是这条缝：30 个落点没有一个与块中心逐位相等（中位差 2.68），
    # 但都落在块附近，所以只按"大于间距"判就一声不响。逐位相等这件事本身就有信息量——
    # 从读到的数据里抄来的中心应该一模一样，差一点就说明是它自己算的。
    return (f"口径对照：本轮写下去的 {len(write_pts)} 个落点，**没有一个**与读到的对象中心逐位相等"
            f"（最近的也在 {min(nearest):.2f} 单位外）。从数据里取的坐标应当一模一样，"
            f"差一点就说明这几个数是算出来的——标到对象中心请用 cad.add_text 的 on_entity_id，"
            "整批用 cad.batch 的 from+each。有意的偏移（引线标注等）忽略本条。")

