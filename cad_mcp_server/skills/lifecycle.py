"""技能包按插件管理：卸载、停用、恢复，以及这份状态存在哪。

两条口径决定了这里的形状：
1. 导入包可以真删文件，内置包不行——内置包在版本树里，删掉就再也拿不回来（本仓没有 git）。
   所以内置包的「卸载」= 停用：不进列表、不参与匹配、不能跑，但随时可恢复。
2. 状态只有「停用名单」这一件事，而且必须每次跟着 settings.user_skills_dir 的当前值走：
   自检门把用户根换到临时目录时，停用状态也得落到那个临时目录，不能污染真实安装。
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("cad_mcp.skills.lifecycle")

STATE_VERSION = 1
REMOVED_DIRNAME = ".removed"


class SkillLifecycleError(Exception):
    """带 HTTP 状态与人话原因的插件管理失败。"""

    def __init__(self, status: int, type_: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = int(status)
        self.type_ = str(type_)
        self.message = str(message)
        self.details = dict(details or {})

    def as_body(self) -> dict[str, Any]:
        return {"ok": False, "isError": True, "error": {"type": self.type_, "message": self.message, "details": self.details}}


def read_state(state_path: str) -> dict[str, Any]:
    """读插件状态文件；不存在或读坏了都按「没人改过」处理，但要说出来。"""

    p = Path(str(state_path or ""))
    if not str(state_path or "").strip() or not p.is_file():
        return {}
    try:
        obj = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as e:
        logger.warning("技能状态文件读不出来，按无状态处理: %s: %s", type(e).__name__, e)
        return {}
    return obj if isinstance(obj, dict) else {}


def read_disabled(state_path: str) -> list[str]:
    """读停用名单。"""

    raw = read_state(state_path).get("disabled")
    return sorted({str(v).strip() for v in raw if str(v).strip()}) if isinstance(raw, list) else []


def read_compute_trust(state_path: str) -> "bool | None":
    """人工在桌面端开过的「允许上传包执行自带代码」；没改过返回 None，交给环境变量。"""

    v = read_state(state_path).get("compute_user_enabled")
    return bool(v) if isinstance(v, bool) else None


def _write_state(state_path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """原子写：临时文件改名，坏在中间不会留下半个状态文件。"""

    p = Path(str(state_path or ""))
    if not str(state_path or "").strip():
        raise SkillLifecycleError(500, "state_path_missing", "技能状态文件路径为空，状态没地方存。", {"switch": "CAD_SKILL_STATE_PATH"})
    p.parent.mkdir(parents=True, exist_ok=True)
    stage = p.with_name(p.name + ".tmp-state")
    try:
        stage.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(stage, p)
    except Exception as e:
        try:
            stage.unlink()
        except OSError:
            pass
        raise SkillLifecycleError(500, "state_write_failed", f"技能状态写入失败：{type(e).__name__}: {e}", {"path": str(p)}) from e
    return payload


def write_disabled(state_path: str, disabled: Any) -> dict[str, Any]:
    """写停用名单：只改 disabled 这一个键，别的状态（计算信任档）必须原样留着。"""

    ids = sorted({str(v).strip() for v in (disabled or []) if str(v).strip()})
    payload = {**read_state(state_path), "version": STATE_VERSION, "disabled": ids}
    return _write_state(state_path, payload)


def set_compute_trust(state_path: str, enabled: bool) -> dict[str, Any]:
    """把「上传包能不能执行自带 Python」这道人工开关写进状态文件。"""

    payload = {**read_state(state_path), "version": STATE_VERSION, "compute_user_enabled": bool(enabled)}
    return _write_state(state_path, payload)


def set_disabled(state_path: str, skill_id: str, *, disabled: bool) -> dict[str, Any]:
    """把一个 id 加进/移出停用名单，返回写后的状态。"""

    sid = str(skill_id or "").strip()
    if not sid:
        raise SkillLifecycleError(400, "missing_skill_id", "没有技能 id，不知道该停用谁。", {"field": "skill_id"})
    current = set(read_disabled(state_path))
    if disabled:
        current.add(sid)
    else:
        current.discard(sid)
    return write_disabled(state_path, current)


def _inside_user_root(candidate: Path, user_root: Path) -> bool:
    try:
        return candidate.is_relative_to(user_root)
    except AttributeError:  # pragma: no cover - py<3.9
        return str(candidate).startswith(str(user_root))


def removed_root(user_root: str) -> Path:
    """卸载导入包时的去处：藏在用户根下的 .removed/，扫描侧会跳过点开头的目录。"""

    return Path(str(user_root)) / REMOVED_DIRNAME


def uninstall(*, skill_id: str, source_path: str, origin: str, user_root: str) -> dict[str, Any]:
    """卸载一个技能包。

    返回里的 mode 是给用户看的实话：deleted 是文件被移走了，disabled 是只从运行时摘掉、
    文件仍在内置目录里（内置包属于版本树，删了就恢复不了）。
    """

    sid = str(skill_id or "").strip()
    if not sid:
        raise SkillLifecycleError(400, "missing_skill_id", "没有技能 id，不知道该卸载谁。", {"field": "skill_id"})

    if str(origin or "").strip() != "user":
        raise SkillLifecycleError(
            409,
            "builtin_not_deletable",
            f"技能 {sid} 来自内置技能目录，不在这台机器上属于用户数据，删文件等于改版本树且无法恢复；"
            "内置包请按插件的「停用」处理，随时可以恢复。",
            {"skill_id": sid, "origin": str(origin or ""), "hint": "改用 POST /skills/{id}/disable"},
        )

    src = Path(str(source_path or ""))
    root = Path(str(user_root or ""))
    if not str(source_path or "").strip() or not root.is_dir():
        raise SkillLifecycleError(500, "source_unknown", f"技能 {sid} 定位不到它在磁盘上的位置，不敢删。", {"source_path": str(source_path or ""), "user_skills_dir": str(user_root or "")})
    src_res, root_res = src.resolve(), root.resolve()
    if not _inside_user_root(src_res, root_res):
        raise SkillLifecycleError(
            400,
            "outside_user_root",
            f"技能 {sid} 的源文件 {str(src_res)} 不在用户技能根 {str(root_res)} 里，删除被拒。",
            {"source_path": str(src_res), "user_skills_dir": str(root_res)},
        )

    # 目录式包（SKILL.md + workflow.json + 计算模块）整个移走；单文件包只移那一个文件
    target = src_res.parent if src_res.name == "SKILL.md" else src_res
    if not _inside_user_root(target, root_res) or target == root_res:
        raise SkillLifecycleError(400, "outside_user_root", f"技能 {sid} 要移除的位置 {str(target)} 不合规矩，删除被拒。", {"target": str(target)})

    dest_root = removed_root(str(root_res))
    dest_root.mkdir(parents=True, exist_ok=True)
    dest = dest_root / f"{_safe_part(sid)}_{time.strftime('%Y%m%d%H%M%S', time.gmtime())}"
    try:
        shutil.move(str(target), str(dest))
    except Exception as e:
        raise SkillLifecycleError(500, "remove_failed", f"技能 {sid} 没能从磁盘上移走：{type(e).__name__}: {e}", {"target": str(target)}) from e

    return {
        "ok": True,
        "skill_id": sid,
        "mode": "removed",
        "removed_from": str(target),
        "removed_to": str(dest),
        # 说清去处：移走不等于粉碎，用户要真清理得知道在哪
        "note": f"文件已移到 {str(dest)}（不在技能列表里了，但也没被粉碎）。要彻底清理请删除该目录。",
    }


def _safe_part(text: str) -> str:
    keep = [c if (c.isalnum() or c in "._-") else "_" for c in str(text or "skill")]
    return "".join(keep)[:64] or "skill"
