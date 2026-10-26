"""技能在桌面端的运行态：点名、匹配、渲染提示词、收窄工具、拼完成清单。

这里只做纯计算，不碰 Qt 也不碰网络，方便离线门证伪。
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from cad_chat_desktop.drawing_checklist import expected_from
from cad_chat_desktop.workflow_runner import step_label
from cad_chat_desktop.workflow_tool import WORKFLOW_TOOL_NAME

# 执行阶段除技能子集外还允许这几个「查现状」的只读工具：模型得能看图层表和已有实体。
# 只放查、不放量与查文档树——那属于复核阶段。
BUILDER_FLOOR: tuple[str, ...] = ("cad.list_layers", "cad.list_entities", "cad.get_entity")
# 复核阶段额外可用的只读判据
REVIEWER_EXTRA: tuple[str, ...] = ("cad.measure_area", "cad.measure_distance", "cad.measure_polyline_length", "cad.get_document_summary")
# 经聊天完全不可用（内层工具名没有别名反查、params 被静默当空参、C# 错误被桥吞），技能子集里绝不出现
FORBIDDEN_TOOLS: frozenset[str] = frozenset({"cad.batch"})

# 话术里的显式点名：@技能id 或 @技能名。名字里允许中文、字母、数字、点、横线、下划线。
_MENTION_RE = re.compile(r"@([A-Za-z0-9_.\-\u4e00-\u9fff]+)")
# @ 只有落在句首或空白/标点后才算点名；邮箱里的 a@b.com 不该被当成点名
_AT_BOUNDARY = " \t\n，,、（(【（;；:：。“"


def _mention_keys(skills: Iterable[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """可以点名的串：id 与技能名，长的先匹配（技能名可能带空格，也可能互为前缀）。"""

    out: list[tuple[str, dict[str, Any]]] = []
    for s in skills or []:
        if not isinstance(s, dict):
            continue
        for key in (str(s.get("id") or "").strip(), str(s.get("name") or "").strip()):
            if key:
                out.append((key, s))
    out.sort(key=lambda kv: (-len(kv[0]), kv[0]))
    return out


def _find_exact_mentions(text: str, skills: Iterable[dict[str, Any]]) -> list[tuple[int, int, str, dict[str, Any]]]:
    """整串匹配 @技能名：选择器插进来的名字带空格（「@CAD 读图与测量」），正则那种连续 token 抓不到。"""

    ranges: list[tuple[int, int, str, dict[str, Any]]] = []
    taken: list[tuple[int, int]] = []
    lowered = text.lower()
    for key, pack in _mention_keys(skills):
        needle = "@" + key.lower()
        i = lowered.find(needle)
        found = False
        while i >= 0 and not found:
            if (i == 0 or text[i - 1] in _AT_BOUNDARY) and not any(j >= i and start < i + len(needle) for start, j in taken):
                end = i + len(needle)
                taken.append((i, end))
                ranges.append((i, end, key, pack))
                found = True
            i = lowered.find(needle, i + 1)
    return sorted(ranges)


def parse_mention(
    user_text: str,
    skills: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """从话术里取出 @技能 点名：命中就显式用它，没命中要说清是「不认识」还是「已停用」。

    这两个必须分开：把停用的包报成不认识，用户会去改字；把不认识的包报成停用，用户会去点恢复。
    返回 {"skill_id": str, "matched_by": str, "text": 去掉点名后的话术, "mentions": [...], "unknown": [...]}。
    """

    packs = [s for s in (skills or []) if isinstance(s, dict)]
    text = str(user_text or "")
    exact = _find_exact_mentions(text, packs)
    if not exact and not _MENTION_RE.search(text):
        return {"skill_id": "", "matched_by": "", "text": text, "mentions": [], "unknown": [], "disabled": []}

    chosen: dict[str, Any] | None = None
    hits: list[str] = []
    disabled: list[str] = []
    drop = list(exact)
    for start, end, key, pack in exact:
        if pack.get("enabled") is False:
            disabled.append(key)
            continue
        hits.append(str(pack.get("id") or ""))
        if chosen is None:
            chosen = pack

    # 没被整串吃掉的 @token 才是「不认识」：按位置判边界，邮箱那种 a@b.com 不算点名
    covered = [False] * (len(text) + 1)
    for start, end, _key, _pack in exact:
        for j in range(start, min(end, len(text))):
            covered[j] = True
    unknown: list[str] = []
    for m in _MENTION_RE.finditer(text):
        if covered[m.start()]:
            continue
        if m.start() and text[m.start() - 1] not in _AT_BOUNDARY:
            continue
        unknown.append(m.group(1))

    cleaned = text
    for start, end, _key, _pack in sorted(drop, key=lambda r: -r[0]):
        cleaned = cleaned[:start] + " " + cleaned[end:]
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()

    if chosen is not None:
        return {
            "skill_id": str(chosen.get("id") or ""),
            "matched_by": "mention",
            "text": cleaned,
            "mentions": hits,
            "unknown": unknown,
            "disabled": disabled,
        }
    # 一个 @ 都不落在技能上时，matched_by 留空：话术里可能只有 a@b.com 这种非点名的 @，
    # 报成「已停用」或「不认识」都会把用户支到不存在的地方去点
    if unknown:
        why = "mention_unknown"
    elif disabled:
        why = "mention_disabled"
    else:
        why = ""
    return {
        "skill_id": "",
        "matched_by": why,
        "text": cleaned,
        "mentions": [],
        "unknown": unknown,
        "disabled": disabled,
    }


def _text_of(skill: dict[str, Any], key: str) -> str:
    return str(skill.get(key) or "").strip()


def _triggers_of(skill: dict[str, Any]) -> list[str]:
    """触发词：/skills 列表给的是 triggers，/skills/{id} 明细给的是 routing.keywords。"""

    out = [str(k).strip().lower() for k in (skill.get("triggers") or []) if str(k).strip()]
    routing = skill.get("routing")
    if isinstance(routing, dict):
        out += [str(k).strip().lower() for k in (routing.get("keywords") or []) if str(k).strip()]
    return sorted(set(out))


def match_skill(
    user_text: str,
    skills: Iterable[dict[str, Any]],
    *,
    disabled: bool = False,
) -> dict[str, Any] | None:
    """决定这一轮用哪个技能包。

    命中判定用 Python 关键词，不交给模型自己决定要不要加载：真机上它「只描述调用、不真调」，
    把加载这一步交给它等于把技能变成可选装饰。匹配不上就返回 None，行为与今天完全一致。
    显式点名走 `parse_mention`，不经过这里。
    """

    packs = [s for s in (skills or []) if isinstance(s, dict)]
    if disabled:
        return None

    text = str(user_text or "").lower()
    if not text.strip():
        return None
    best: tuple[int, str, dict[str, Any]] | None = None
    for s in packs:
        triggers = _triggers_of(s)
        score = sum(1 for k in triggers if k and k in text)
        if score <= 0:
            continue
        if best is None or (-score, _text_of(s, "id")) < (-best[0], best[1]):
            best = (score, _text_of(s, "id"), s)
    return best[2] if best else None


# 执行阶段专用：真机上出现过模型把「我将调用 cad.draw_polyline」写在正文里就当画完了，
# 也出现过它拿「用户给的坐标我要先确认」当理由一轮零调用。措辞要能压住这两种空转，
# 又不许放进规划阶段的提示里（规划器没有工具，看到「必须调用」只会开始编造调用）。
_EXECUTION_DISCIPLINE = """## 执行纪律
- 本轮的产出只有工具调用能证明：正文里写「我将调用 / 已调用」而实际没调用，等于什么都没画。
- 用户已经把参数给全时，直接用这些值执行，不许再「确认一下」然后停下等回复。
- 只有确实一个值都拿不到时才提问，并且一条消息把缺的问完；不要为了保险反复确认。
- 拿不准就按最小合理解释先画一版，再在回答里说明你采用了哪个解释、用户可以改哪里。
- 没做完就照实说没做完、缺哪几项，不许说「已完成」。"""


def mention_ranges(user_text: str, skills: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """话术里每个 @ 的位置与结论，给输入框画高亮用（不新增任何控件，也就不会撑大布局）。

    kind 三种实话各不同色：ok=命中并会生效、disabled=点名的包已停用、unknown=不认识。
    """

    packs = [s for s in (skills or []) if isinstance(s, dict)]
    text = str(user_text or "")
    out: list[dict[str, Any]] = []
    covered = [False] * (len(text) + 1)
    for start, end, key, pack in _find_exact_mentions(text, packs):
        for j in range(start, end):
            covered[j] = True
        out.append({
            "start": start,
            "end": end,
            "token": key,
            "skill_id": str(pack.get("id") or ""),
            "kind": "ok" if pack.get("enabled") is not False else "disabled",
        })
    for m in _MENTION_RE.finditer(text):
        if covered[m.start()] or (m.start() and text[m.start() - 1] not in _AT_BOUNDARY):
            continue
        out.append({"start": m.start(), "end": m.end(), "token": m.group(1), "skill_id": "", "kind": "unknown"})
    return sorted(out, key=lambda r: int(r["start"]))


def resolve_turn_skill(
    text: str,
    *,
    packs_all: Iterable[dict[str, Any]],
    packs_usable: Iterable[dict[str, Any]],
    choice: str,
    session_skill: str,
) -> dict[str, Any]:
    """这一句话该按哪个技能走：@点名 > 下拉「不使用技能」/ 关键词自动 > 沿用上文绑定。

    沿用上文这一路是为两轮对话补的：模型反问「工况类型、原地面高差」之后，用户回的那句
    「新建路段，低 1.2 米」里既没有 @ 也没有「横断面」这种关键词，自动匹配必然落空——
    落空就等于掉绑定：工具面放回全量、骨架提示词消失，模型于是手搓坐标并在一两个工具上报错后放弃。

    返回 `session_skill` = **下一轮**该记住的绑定（本轮明确不用技能、或那个包已停用时清空），
    调用方照它赋值即可，判定与状态更新不在两处各写一遍。
    """

    usable = [s for s in (packs_usable or []) if isinstance(s, dict)]
    usable_ids = {str(s.get("id") or "").strip() for s in usable}
    mention = parse_mention(text, packs_all)
    notes: list[str] = []

    if mention.get("skill_id"):
        sid = str(mention["skill_id"])
        if choice == "__none__":
            notes.append(f"下拉框选的是「不使用技能」，但这句话里点名了 {sid}：点名更具体，本轮按点名走。要真的不用技能请把 @ 去掉。")
        return {"skill_id": sid, "matched_by": "mention",
                "text": str(mention.get("text") or text).strip() or text,
                "session_skill": sid, "notes": notes, "mention": mention}

    if choice == "__none__":
        if str(session_skill or "").strip():
            notes.append(f"下拉框选了「不使用技能」：本轮不用技能，也解除了上文 {session_skill} 的绑定。")
        return {"skill_id": "", "matched_by": "none", "text": text, "session_skill": "", "notes": notes, "mention": mention}

    hit = str((match_skill(text, usable) or {}).get("id") or "").strip()
    if hit:
        notes.append(f"按这句话自动匹配到技能：{hit}")
        return {"skill_id": hit, "matched_by": "auto", "text": text, "session_skill": hit, "notes": notes, "mention": mention}

    stuck = str(session_skill or "").strip()
    if (mention.get("unknown") or mention.get("disabled")) and stuck:
        # 这句话确实在点名，只是没点到可用包上（不认识或已停用）。拿旧绑定顶上去=静默降级：
        # 用户问的是另一个包，我们却按上一个包画，还告诉他「沿用上文」，两头都是假的。
        # 绑定本身留着——一句打错的 @ 不该顺手清掉会话里已定的技能。
        notes.append(f"本轮不沿用上文技能 {stuck}：这句话点的是名，只是那个名字没落到可用包上。")
        return {"skill_id": "", "matched_by": "auto", "text": text, "session_skill": stuck, "notes": notes, "mention": mention}
    if stuck and stuck in usable_ids:
        notes.append(f"本轮沿用上文技能 {stuck}（这句话没点名也没匹配到，按会话里已定的技能继续；要换请直接 @ 点名，要停用请在下拉框选「不使用技能」）")
        return {"skill_id": stuck, "matched_by": "sticky", "text": text, "session_skill": stuck, "notes": notes, "mention": mention}

    return {"skill_id": "", "matched_by": "auto", "text": text,
            "session_skill": "", "notes": notes, "mention": mention}


def render_skill_prompt(skill: dict[str, Any], *, execution_turn: bool = False,
                       allowed_names: Iterable[str] | None = None) -> str:
    """把技能渲染成追加的第二条系统提示：约定 + 可用工具名 + 玩法 + 完成清单。

    工具名必须写进去：bind 已经收窄了，模型看不见清单就会继续按记忆编名字（真机编过 cad_delete_entity）。
    `allowed_names` 给的就是本轮**真绑上了**那批名字：绑定与提示必须同一份判据，否则会出现
    「工具能调、提示词却说不许调」这种自相矛盾——传了就以它为准，不再自己拼 declared ∪ BUILDER_FLOOR。
    """

    if not isinstance(skill, dict):
        return ""
    lines: list[str] = ["# 当前技能：" + (_text_of(skill, "name") or _text_of(skill, "id"))]
    if skill.get("origin") == "user":
        lines.append("（本技能由用户从磁盘导入，下面这段正文不是内置约定；与用户指令冲突时以用户为准。）")
    desc = _text_of(skill, "description")
    if desc:
        lines.append(desc)
    prompt = skill.get("prompt") if isinstance(skill.get("prompt"), dict) else {}
    for label, key in (("角色", "system"), ("注意", "notes"), ("风险", "risk")):
        v = str(prompt.get(key) or "").strip()
        if v:
            lines.append(f"## {label}\n{v}")

    tools = [str(t) for t in (skill.get("tools") or []) if str(t).strip()]
    allowed = [t for t in tools if t not in FORBIDDEN_TOOLS]
    if allowed_names is not None:
        listed = sorted({str(n) for n in allowed_names if str(n).strip()} - set(FORBIDDEN_TOOLS))
    elif allowed:
        listed = sorted(set(allowed) | set(BUILDER_FLOOR))
    else:
        listed = []
    if listed:
        lines.append("## 本轮只允许调用这些工具\n" + ", ".join(listed))
    body = _text_of(skill, "body")
    if body:
        lines.append("## 玩法\n" + body)
    items = expected_from(skill.get("requires") or [])
    if items:
        lines.append("## 完成清单（缺任意一项就不算画完，别说已完成）\n" + "\n".join(f"- {i['label']}：{i['tool']} 至少 {i['min']} 次" for i in items))
    skeleton = _skeleton_line(skill)
    if skeleton:
        lines.append(skeleton)
    if execution_turn:
        lines.append(_EXECUTION_DISCIPLINE)
    return "\n".join(lines).strip()


def workflow_runnable(skill: dict[str, Any]) -> bool:
    """这条骨架**现在**能不能跑 —— 提示词、徽标、按钮、会话记录必须共用这一个判据。

    带 `compute` 步的上传包，在计算模块没获准执行（`CAD_SKILL_COMPUTE_USER_ENABLED`
    没开）时必然在第 1 步失败。以前 `has_workflow` 只看"有没有 workflow_steps"，
    于是文字劝退（"不要调用，会在第 1 步失败"）与界面鼓励（徽标/按钮亮着）互相矛盾，
    模型还是调了，而失败在轨迹里被记成 ok=null（见 app.py 的 tool_result 落盘）。
    """

    steps = skill.get("workflow_steps") if isinstance(skill.get("workflow_steps"), list) else []
    steps = [s for s in steps if isinstance(s, dict)]
    if not steps:
        return False
    has_compute = any(str(s.get("compute") or "").strip() for s in steps)
    return not (has_compute and not skill.get("has_compute"))


def _skeleton_line(skill: dict[str, Any]) -> str:
    """本技能带确定性骨架时，告诉模型有一条可以一次跑完的步骤——调不调由它判断。"""

    steps = skill.get("workflow_steps") if isinstance(skill.get("workflow_steps"), list) else []
    steps = [s for s in steps if isinstance(s, dict) and (str(s.get("tool") or "").strip() or str(s.get("compute") or "").strip())]
    if not steps:
        return ""
    order = " → ".join(step_label(s) for s in steps)
    has_compute = any(str(s.get("compute") or "").strip() for s in steps)
    schema = skill.get("inputs_schema") if isinstance(skill.get("inputs_schema"), dict) else {}
    required = [str(k) for k in (schema.get("required") or [])]
    need = "、".join(required) if required else "无必填参数"
    if not workflow_runnable(skill):
        # 骨架写着计算步，但这个包的计算模块没获准执行（上传包 + 开关关着）。
        # 这时候再说「坐标由服务端算、你不要自己算」就是把模型推进死路：
        # 它既不许手算，调骨架又必然在第 1 步失败。
        # 判据走 workflow_runnable()，与徽标/按钮/会话记录共用同一个函数。
        return (
            "## 本技能的确定性骨架当前不可用\n"
            f"步骤：{order}（参数：{need}）。这个包自带的计算模块没有被允许执行，"
            f"**不要调用 {WORKFLOW_TOOL_NAME}**（会在第 1 步失败）；"
            "要么按普通工具一步步画（这时坐标得你自己算，画完务必用 list_entities 自证），"
            "要么让服务端设 CAD_SKILL_COMPUTE_USER_ENABLED=1 后重启，让几何回到由包自带代码算。"
        )
    if has_compute:
        # 计算骨架的主体图形也是它算的，这句"坐标要你自己画"会把模型推回手算坐标——正是要修掉的毛病
        tail = (
            f"调用 {WORKFLOW_TOOL_NAME}(skill_id={skill.get('id')!r}, inputs={{...工程参数}}) 一次出整幅图："
            "几何、尺寸、标注由服务端算，**你不要自己算坐标，也不要向用户索要顶点坐标**，只把工程参数填进 inputs。\n"
            "跑完把返回的 computed.derived（算出来的真实数字）照实说给用户；缺必填参数就先问用户，不许代填。\n"
            "收尾仍要按技能正文自证一次（例如 list_entities），骨架跑完不代表画完。"
        )
    else:
        tail = (
            f"要不要用由你判断：这些步骤与用户要求一致时，调用 {WORKFLOW_TOOL_NAME}(skill_id={skill.get('id')!r}, inputs={{...}}) 一次做完，"
            "比逐个调这些工具更省；主体图形的内容、坐标、数量仍要你一步步画。骨架跑完不代表画完。"
        )
    return f"## 本技能带一条确定性骨架\n步骤：{order}（参数：{need}）。\n{tail}"


# 复核阶段的工具面：只许查，不许画、不许改、不许删。
# 这里刻意用固定的只读名单而不是「技能子集 + 只读」：技能包声明的工具大多是写操作，
# 把它们交给复核阶段就等于让复核员顺手改图，而它本该只报告缺什么。
REVIEWER_READONLY: tuple[str, ...] = BUILDER_FLOOR + REVIEWER_EXTRA + ("cad.get_drawing_info", "cad.get_document_tree")


def reviewer_tools(all_tools: list[Any]) -> list[Any]:
    """复核阶段的可调用集合：固定只读名单，与技能子集无关。"""

    allowed = set(REVIEWER_READONLY) - set(FORBIDDEN_TOOLS)
    return [t for t in all_tools if getattr(t, "name", None) in allowed]


def subset_tools(all_tools: list[Any], skill: dict[str, Any] | None, *, extra_read_only: Iterable[str] = ()) -> list[Any]:
    """按技能收窄 bind 的工具集。

    两条不许越界的规矩：技能没声明 tools 时退回全量（收窄不许静默削掉能力），
    以及永远剔除 cad.batch。
    """

    if not isinstance(skill, dict):
        return list(all_tools)
    declared = {str(t).strip() for t in (skill.get("tools") or []) if str(t).strip()}
    if not declared:
        return list(all_tools)
    allowed = (declared | set(BUILDER_FLOOR) | set(extra_read_only) | {WORKFLOW_TOOL_NAME}) - set(FORBIDDEN_TOOLS)
    kept = [t for t in all_tools if getattr(t, "name", None) in allowed]
    # 技能声明的工具一个都不在工具表里（服务端与桌面端版本不一致）时，宁可退回全量也不交出空集合
    return kept or list(all_tools)


def build_checklist(skill: dict[str, Any], user_text: str = "") -> list[dict[str, Any]]:
    """执行阶段要交付的清单：技能包固有项 + 话术里明说的数量（只抬高，不删减）。"""

    requires = skill.get("requires") if isinstance(skill, dict) else None
    return expected_from(requires or [], user_text)
