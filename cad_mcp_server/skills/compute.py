"""技能包自带的确定性计算模块：把工程参数换算成实体清单，绕开「模型手算坐标」。

为什么单独一条 HTTP 路而不是 MCP 工具：它不是 CAD 操作，只是技能包里已声明的一段算术。
注册成工具要动桥、C# 孪生体和一堆硬编码工具数的断言，而这里 tools/list 仍然是 53 个。

信任边界：内置包一直可以执行；用户导入的包默认不行——能执行代码比「正文进提示词」高一个量级的权限，
要放开必须显式设 CAD_SKILL_COMPUTE_USER_ENABLED=1，而且结果里要回显这次是按哪档信任跑的。
模块路径与入口函数名只取自包内 frontmatter，请求体里没有任何字段能指定模块或函数。
"""

from __future__ import annotations

import asyncio
import importlib.util
import logging
import sys
from pathlib import Path
from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.settings import settings
from cad_mcp_server.skills.models import SkillDef

logger = logging.getLogger("cad_mcp.skills.compute")


class ComputeError(RuntimeError):
    """计算面失败：message 要能直接给用户看。"""


_LINETYPE_TOOLS = {"cad.create_layer", "cad.set_layer_props"}
_cache: dict[str, tuple[float, Any]] = {}


def _pack_dir(skill: SkillDef) -> Path:
    src = Path(skill.source_path or "")
    return src.parent if src.is_file() or str(src) else Path("")


def load_entry(skill: SkillDef) -> Any:
    """按技能声明载入计算函数；路径锁在包目录里，越界就拒。"""

    if skill.origin != "builtin" and not settings.skill_compute_user_enabled:
        raise ComputeError(
            f"技能 {skill.skill_id} 来自用户导入，默认不执行自带代码。"
            "要放开：设环境变量 CAD_SKILL_COMPUTE_USER_ENABLED=1 后重启服务（这等于让导入包在本进程里跑任意 Python，"
            "请先确认这份代码出自你信任的人）。"
        )
    compute = skill.compute
    module_name = str(compute.get("module") or "").strip()
    entry_name = str(compute.get("entry") or "").strip()
    if not module_name or not entry_name:
        raise ComputeError(f"技能 {skill.skill_id} 没声明 compute.module / compute.entry，没有可跑的计算模块")

    base = _pack_dir(skill).resolve()
    if not str(base):
        raise ComputeError(f"技能 {skill.skill_id} 定位不到包目录，取不到计算模块")
    target = (base / module_name).resolve()
    try:
        inside = target.is_relative_to(base)
    except AttributeError:  # pragma: no cover - py<3.9
        inside = str(target).startswith(str(base))
    if not inside:
        raise ComputeError(f"技能 {skill.skill_id} 的 compute.module 指向包目录之外：{module_name}")
    if target.suffix != ".py" or not target.is_file():
        raise ComputeError(f"技能 {skill.skill_id} 的计算模块不存在或不是 .py：{module_name}")

    key = str(target)
    mtime = target.stat().st_mtime
    hit = _cache.get(key)
    if hit is not None and hit[0] == mtime:
        module = hit[1]
    else:
        mod_name = f"cad_skill_compute_{skill.skill_id.replace('.', '_')}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, target)
            if spec is None or spec.loader is None:
                raise ComputeError(f"计算模块读不进来：{module_name}")
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
        except ComputeError:
            raise
        except Exception as e:
            sys.modules.pop(mod_name, None)
            raise ComputeError(f"计算模块 {module_name} 载入失败：{type(e).__name__}: {e}") from e
        _cache[key] = (mtime, module)

    fn = getattr(module, entry_name, None)
    if not callable(fn):
        raise ComputeError(f"技能 {skill.skill_id} 的计算模块里没有可调用的 {entry_name}()")
    return fn


async def _known_linetypes(bridge: CadBridge | None) -> set[str] | None:
    """取一次图里可用的线型名；拿不到就返回 None，表示「没核过」而不是「都没有」。"""

    if bridge is None:
        return None
    try:
        r = await bridge.list_linetypes()
    except Exception as e:
        logger.warning("读取可用线型失败，线型参数按未核验处理: %s: %s", type(e).__name__, e)
        return None
    if not getattr(r, "ok", False):
        return None
    items = (getattr(r, "data", None) or {}).get("items")
    if not isinstance(items, list):
        return None
    return {str(i.get("name")) for i in items if isinstance(i, dict) and i.get("name")} or {str(i) for i in items if isinstance(i, str)}


def _apply_linetype_check(ops: list[dict[str, Any]], known: set[str] | None) -> dict[str, Any]:
    """线型不存在就把它从参数里摘掉并说破：图层还要建得出来，中心线只是暂时不成点划线。"""

    wanted = sorted({str(o["arguments"]["linetype"]) for o in ops
                     if isinstance(o.get("arguments"), dict) and o["arguments"].get("linetype")})
    if known is None:
        return {"linetype_checked": False, "linetype_unverified": wanted}

    ignored: list[str] = []
    applied: list[str] = []
    for o in ops:
        if str(o.get("tool")) not in _LINETYPE_TOOLS:
            continue
        args = o.get("arguments")
        if not isinstance(args, dict):
            continue
        lt = args.get("linetype")
        if lt is None:
            continue
        if str(lt) in known:
            applied.append(str(lt))
            continue
        args.pop("linetype", None)
        ignored.append(f"{o.get('name') or o.get('tool')}: {lt} 图中不存在，已忽略该线型")
    return {
        "linetype_checked": True,
        "linetype_applied": sorted(set(applied)),
        "linetype_ignored": ignored,
    }


async def _known_layers(bridge: CadBridge | None) -> set[str] | None:
    """取一次图里已有的图层名；拿不到返回 None，表示「没核过」而不是「都没有」。"""

    if bridge is None:
        return None
    try:
        r = await bridge.list_layers()
    except Exception as e:
        logger.warning("读取已有图层失败，图层方案按未核验处理: %s: %s", type(e).__name__, e)
        return None
    if not getattr(r, "ok", False):
        return None
    items = (getattr(r, "data", None) or {}).get("items")
    if not isinstance(items, list):
        return None
    names = {str(i.get("name")) for i in items if isinstance(i, dict) and i.get("name")}
    return names or {str(i) for i in items if isinstance(i, str)}


def _reconcile_layers(ops: list[dict[str, Any]], existing: set[str] | None) -> dict[str, Any]:
    """把图层方案与图里现状对齐，并守住一条硬约束：任何带 layer 的步骤，图层必须先存在。

    真机语义是「往不存在的图层画实体 = eKeyNotFound」，而 mock 桥不校验图层存在性，
    所以这条只能在计划层面静态查：漏一层就会连着几十步失败。
    """

    created: set[str] = set()
    kept: list[dict[str, Any]] = []
    already: list[str] = []
    for o in ops:
        if str(o.get("tool")) == "cad.create_layer":
            name = str(o.get("arguments", {}).get("name") or "")
            if existing is not None and (name in existing or name == "0"):
                already.append(name)
                continue
            # 核验过才敢让建图层失败即中止：没核验时同名图层会报错，那必须按 continue 放过
            if existing is not None:
                o["on_error"] = ""
            created.add(name)
        kept.append(o)

    available = created | (existing or set()) | {"0"}
    dangling = sorted({str(o["arguments"]["layer"]) for o in kept
                       if isinstance(o.get("arguments"), dict) and o["arguments"].get("layer")
                       and str(o["arguments"]["layer"]) not in available})
    if dangling:
        raise ComputeError(
            "计算结果里这些图层既没建出来、图里也没有：" + "、".join(dangling)
            + "。往不存在的图层画实体会被 CAD 拒掉（eKeyNotFound）。"
        )
    echo: dict[str, Any] = {"layers_created": sorted(created)}
    if existing is None:
        echo["layers_unverified"] = True
    elif already:
        echo["layers_already_present"] = already
    return {**echo, "_ops": kept}


def _validate_ops(ops: Any) -> list[dict[str, Any]]:
    if not isinstance(ops, list) or not ops:
        raise ComputeError("计算模块没吐出任何步骤（ops 为空）")
    out: list[dict[str, Any]] = []
    for i, o in enumerate(ops):
        if not isinstance(o, dict):
            raise ComputeError(f"第 {i + 1} 条计算结果不是对象，收到 {type(o).__name__}")
        tool = str(o.get("tool") or "").strip()
        if not tool:
            raise ComputeError(f"第 {i + 1} 条计算结果没有 tool")
        args = o.get("arguments")
        if args is not None and not isinstance(args, dict):
            raise ComputeError(f"第 {i + 1} 条（{tool}）的 arguments 不是对象")
        out.append({"tool": tool, "name": str(o.get("name") or ""), "arguments": args if isinstance(args, dict) else {},
                    "on_error": str(o.get("on_error") or "")})
    return out


async def run_compute(skill: SkillDef, inputs: dict[str, Any], *, bridge: CadBridge | None = None) -> dict[str, Any]:
    """跑技能声明的计算模块，返回可直接下发的 ops + 如实回显的派生量。"""

    fn = load_entry(skill)
    try:
        result = fn(inputs if isinstance(inputs, dict) else {})
    except ComputeError:
        raise
    except Exception as e:
        raise ComputeError(str(e) or f"{type(e).__name__}（计算模块参数不成立）") from e
    if not isinstance(result, dict):
        raise ComputeError(f"计算模块返回的不是对象，而是 {type(result).__name__}")
    ops = _validate_ops(result.get("ops"))
    known_lt, known_layers = await asyncio.gather(_known_linetypes(bridge), _known_layers(bridge))
    layer_echo = _reconcile_layers(ops, known_layers)
    ops = layer_echo.pop("_ops")
    payload = {k: v for k, v in result.items() if k != "ops"}
    payload["ops"] = ops
    payload["skill_id"] = skill.skill_id
    # 生效口径要如实回显：导入包的代码是被显式开关放开的，出图坏了得能一眼看出信任档
    payload["skill_origin"] = skill.origin
    payload["compute_trust"] = "builtin" if skill.origin == "builtin" else "user_enabled_switch"
    payload.update(layer_echo)
    payload.update(_apply_linetype_check(ops, known_lt))
    return payload
