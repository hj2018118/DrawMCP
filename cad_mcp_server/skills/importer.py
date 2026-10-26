"""技能文件导入：把用户手头的 SKILL.md / TOML 收进可写的用户技能根。

这里是本服务唯一一个「把外部文本写进磁盘，之后那段文本会被注入模型系统提示词」的入口，
所以校验一律在落盘之前完成：任何一步失败都不许留下半个文件（400 却留文件是最坏的假成功）。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from cad_mcp_server.skills.models import KNOWN_REQUIRE_KINDS
from cad_mcp_server.skills.store import build_def, split_frontmatter
from cad_mcp_server.tool_registry import ToolRegistry

MAX_CONTENT_BYTES = 128 * 1024
ALLOWED_SUFFIXES = (".md", ".toml")
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


@dataclass(slots=True)
class SkillImportError(Exception):
    """带 HTTP 状态与人话原因的导入失败。"""

    status: int
    type_: str
    message: str
    details: dict[str, Any]

    def __post_init__(self) -> None:
        # slots=True 会重建类，零参 super() 绑到被丢弃的旧类上：必须显式带参调用
        Exception.__init__(self, self.message)

    def as_body(self) -> dict[str, Any]:
        return {"ok": False, "isError": True, "error": {"type": self.type_, "message": self.message, "details": self.details}}


def _check_filename(filename: str) -> str:
    name = str(filename or "").strip().replace("\\", "/")
    if not name:
        raise SkillImportError(400, "invalid_filename", "文件名为空，不知道要导入什么文件。", {"field": "filename"})
    if "/" in name:
        raise SkillImportError(
            400,
            "path_in_filename",
            f"文件名 {name!r} 里带路径分隔符；导入只接受单个技能文件，目录结构请分别导入。",
            {"field": "filename", "hint": "只传文件名本身，比如 bridge.md"},
        )
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise SkillImportError(
            400,
            "unsupported_suffix",
            f"只接受 {'、'.join(ALLOWED_SUFFIXES)} 技能文件，收到的是 {suffix or '无扩展名'}；整包 zip 不支持。",
            {"field": "filename", "allowed": list(ALLOWED_SUFFIXES)},
        )
    return name


def _parse_content(name: str, content: str) -> tuple[dict[str, Any], str, list[str]]:
    text = str(content or "")
    if not text.strip():
        raise SkillImportError(400, "empty_content", "技能文件内容是空的。", {"field": "content"})
    if name.lower().endswith(".md"):
        try:
            return split_frontmatter(text)
        except ValueError as e:
            raise SkillImportError(400, "bad_frontmatter", f"frontmatter 读不出来：{e}", {"field": "content", "hint": "SKILL.md 要以 --- 开头的一段 YAML，再以 --- 结束，之后是正文"}) from e
    import tomllib

    try:
        obj = tomllib.loads(text)
    except Exception as e:
        raise SkillImportError(400, "bad_manifest", f"TOML 解析失败：{type(e).__name__}: {e}", {"field": "content"}) from e
    if not isinstance(obj, dict):
        raise SkillImportError(400, "bad_manifest", "TOML 顶层不是键值映射。", {"field": "content"})
    return obj, "", []


def _check_id(obj: dict[str, Any], user_root: Path, builtin_roots: Sequence[Path]) -> tuple[str, Path]:
    raw_id = str(obj.get("id") or "").strip()
    if not raw_id:
        raise SkillImportError(400, "missing_id", "技能文件里没有 id 字段，无法决定它放在哪个目录。", {"field": "id"})
    if not ID_PATTERN.match(raw_id):
        raise SkillImportError(
            400,
            "invalid_id",
            f"技能 id {raw_id!r} 不合规矩：只能是大小写字母、数字、点、横线、下划线，且不许含路径分隔符或 .. （本服务会用它当目录名）。",
            {"field": "id", "pattern": ID_PATTERN.pattern},
        )
    target = (user_root / raw_id).resolve()
    root_res = user_root.resolve()
    if not target.is_relative_to(root_res):
        raise SkillImportError(400, "path_escape", f"技能 id {raw_id!r} 会写到用户技能根以外，已拒绝。", {"field": "id"})
    for builtin in builtin_roots:
        b = builtin.resolve()
        if root_res == b or root_res.is_relative_to(b) or b == root_res:
            raise SkillImportError(
                400,
                "builtin_root_read_only",
                f"用户技能根 {str(user_root)!r} 落在内置技能目录 {str(b)!r} 里面或就是它；内置根只读，导入不许改写版本树。",
                {"field": "user_skills_dir", "hint": "把 CAD_USER_SKILLS_DIR 指到与内置目录不同的位置"},
            )
    return raw_id, target


def import_skill(
    *,
    filename: str,
    content: str,
    overwrite: bool = False,
    user_root: str,
    builtin_roots: Sequence[str] = (),
    registry: ToolRegistry | None,
) -> dict[str, Any]:
    """校验并落盘一个技能文件；返回结构里照实回显 overwrote 与被忽略的键。"""

    if len(str(content or "").encode("utf-8")) > MAX_CONTENT_BYTES:
        raise SkillImportError(400, "too_large", f"技能文件超过 {MAX_CONTENT_BYTES // 1024}KB，不收。", {"field": "content", "max_bytes": MAX_CONTENT_BYTES})

    name = _check_filename(filename)
    obj, body, ignored = _parse_content(name, content)

    if not str(obj.get("name") or "").strip():
        raise SkillImportError(
            400,
            "missing_name",
            "技能文件里缺 name 字段：列表上要靠它认人，不能只给 id。",
            {"field": "name", "ignored_keys": ignored},
        )

    skill_id, target_dir = _check_id(obj, Path(user_root), [Path(p) for p in builtin_roots])

    # 清单里的 kind 必须是桌面端真的会算的那几种：收下来等于让复核阶段拿不会做的清单糊弄用户
    bad_kinds: list[str] = []
    for it in obj.get("requires") or []:
        if not isinstance(it, dict):
            bad_kinds.append("<不是对象>")
            continue
        kind = str(((it.get("expect") or {}).get("kind")) if isinstance(it.get("expect"), dict) else "") or "tool_called"
        if kind not in KNOWN_REQUIRE_KINDS:
            bad_kinds.append(f"{it.get('id') or '?'}: kind={kind}")
    if bad_kinds:
        raise SkillImportError(
            400,
            "unknown_require_kind",
            "完成清单里有桌面端不会算的判据：" + "；".join(bad_kinds) + f"。认识的是 {', '.join(KNOWN_REQUIRE_KINDS)}。",
            {"field": "requires", "known": list(KNOWN_REQUIRE_KINDS)},
        )

    # 未知 frontmatter 键不拦（社区技能文件必然带我们没有的字段），但必须在返回里照实列出被忽略了哪些
    is_md = name.lower().endswith(".md")
    tmp_target = target_dir / "SKILL.md" if is_md else Path(user_root) / f"{skill_id}.toml"

    # 最后再确认这份内容真能被 store 装配成 SkillDef（能解析 ≠ 能用），走的是 store 自己的装配路径
    probe_dir = target_dir if is_md else Path(user_root)
    probe_path = tmp_target
    pre_existed = probe_path.exists()
    probe = build_def(
        obj,
        path=probe_path,
        registry=registry,
        origin="user",
        source_kind="md" if is_md else "toml",
        body=body if is_md else "",
        ignored_keys=ignored,
    )
    if probe is None:
        raise SkillImportError(400, "unusable_manifest", f"技能 {skill_id} 解析得出但装不出来，通常是 id 不合规矩。", {"field": "id"})

    dropped = [t for t in _as_tool_list(obj.get("tools")) if registry is not None and registry.get(t) is None]
    if dropped:
        raise SkillImportError(
            400,
            "unknown_tools",
            "技能声明了注册表里不存在的工具：" + "、".join(dropped) + "。store 会静默丢掉它们，技能就少几个能力而界面看不出来。",
            {"field": "tools", "unknown": dropped},
        )

    # 内容与工具都合格了才轮到「同名怎么办」：坏文件不该被说成只是重复导入
    if tmp_target.exists() and not overwrite:
        raise SkillImportError(
            409,
            "skill_exists",
            f"技能 {skill_id} 已经存在于 {str(tmp_target)}；确认要覆盖请把 overwrite 置为 true。",
            {"field": "id", "existing_path": str(tmp_target), "hint": "overwrite=true 才会替换"},
        )

    # 校验全过才写盘，并用临时文件 + 原子改名：中途失败不许留下半成品
    probe_dir.mkdir(parents=True, exist_ok=True)
    stage = probe_path.with_name(probe_path.name + ".tmp-import")
    try:
        stage.write_text(str(content), encoding="utf-8")
        os.replace(stage, probe_path)
    except Exception as e:
        try:
            stage.unlink()
        except OSError:
            pass
        raise SkillImportError(500, "write_failed", f"技能文件写入失败：{type(e).__name__}: {e}", {"path": str(probe_path)}) from e
    if not probe_path.is_file():
        raise SkillImportError(500, "write_failed", f"写入后 {str(probe_path)} 不在，落盘没成功。", {"path": str(probe_path)})

    return {
        "ok": True,
        "skill": probe.as_summary(),
        "path": str(tmp_target),
        "overwrote": bool(pre_existed and overwrite),
        "ignored_keys": list(ignored),
        "requires_count": len(probe.requires),
        "body_chars": len(probe.body),
        "warnings": ([f"技能 id {skill_id} 覆盖了同名条目"] if pre_existed else []),
    }


def _as_tool_list(v: Any) -> list[str]:
    return [str(t).strip() for t in v if str(t).strip()] if isinstance(v, list) else []
