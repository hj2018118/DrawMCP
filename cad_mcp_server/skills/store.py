"""模块功能封装。"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from cad_mcp_server.settings import settings
from cad_mcp_server.skills.py_inspect import inspect_python_files
from cad_mcp_server.skills.models import (
    SkillAgentPolicy,
    SkillDef,
    SkillExample,
    SkillPrompt,
    SkillRequirement,
    SkillRouting,
    SkillWorkflow,
)
from cad_mcp_server.tool_registry import ToolRegistry

logger = logging.getLogger("cad_mcp.skills")

# frontmatter 里我们认识的键。第三方（Qoder/Claude 社区）SKILL.md 一定带着我们没有的键，
# 一律忽略而不是报错——拒收等于把扩展性挡在门外；但被忽略的键要照实回显，
# 调用方不能靠猜知道自己写的那一项其实没生效。
KNOWN_MD_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "name",
        "version",
        "description",
        "tags",
        "tools",
        "prompt",
        "workflow",
        "examples",
        "requires",
        "routing",
        "agent",
        "compute",
    }
)


def _load_toml(path: Path) -> dict[str, Any]:
    """执行_load_toml相关逻辑。"""
    
    if not path.exists() or not path.is_file():
        return {}
    # utf-8-sig：带 BOM 的 manifest 以前会整份解析失败并被下面吞掉，技能包静默消失
    text = path.read_bytes().decode("utf-8-sig")
    try:
        import tomllib

        obj = tomllib.loads(text)
        return obj if isinstance(obj, dict) else {}
    except Exception as e:
        logger.error("skill manifest 解析失败: %s (%s: %s)", path, type(e).__name__, e)
        try:
            import tomli

            obj = tomli.loads(text)
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}

def _as_str_list(v: Any) -> list[str]:
    """执行_as_str_list相关逻辑。"""
    
    if not isinstance(v, list):
        return []
    out: list[str] = []
    for it in v:
        if isinstance(it, str) and it.strip():
            out.append(it.strip())
    return out

def _as_dict(v: Any) -> dict[str, Any]:
    """执行_as_dict相关逻辑。"""
    
    return v if isinstance(v, dict) else {}


def _read_text_if_exists(path: Path) -> str:
    """执行文字相关逻辑。"""
    
    if not path.exists() or not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


_MAX_PY_FILES = 16
_MAX_FUNCS_PER_FILE = 40


def _package_python_info(package_dir: Path, *, declared_module: str, declared_entry: str) -> dict[str, Any]:
    """扫包里每份 `.py` 的信息，给界面显示「这个包带了什么代码、入口是什么、碰了哪些危险能力」。

    **只读文本 + 语法树，绝不 import、绝不 exec**——与导入面同一道不变量（见 `py_inspect` 的模块说明）。
    扫描面还多一条：坏文件不许把整个包弄没，所以 `on_syntax_error="report"`。
    """

    empty = {"python_files": [], "risk_summary": [], "entry_found": None,
             "declared_module": declared_module, "declared_entry": declared_entry}
    try:
        if not package_dir.is_dir():
            return empty
        files: list[tuple[str, str]] = []
        for p in sorted(package_dir.rglob("*.py")):
            if not p.is_file() or "__pycache__" in p.parts:
                continue
            if len(files) >= _MAX_PY_FILES:
                break
            try:
                files.append((p.relative_to(package_dir).as_posix(), p.read_text(encoding="utf-8-sig")))
            except Exception:
                continue
        if not files:
            return empty
        info = inspect_python_files(files, declared_module=declared_module, declared_entry=declared_entry,
                                    on_syntax_error="report")
        for f in info.get("python_files") or []:
            funcs = f.get("functions") or []
            if len(funcs) > _MAX_FUNCS_PER_FILE:
                f["functions"] = funcs[:_MAX_FUNCS_PER_FILE]
                f["functions_truncated"] = int(len(funcs) - _MAX_FUNCS_PER_FILE)
        return info
    except Exception as e:
        logger.warning("读包内 Python 信息失败（按没有信息处理，不影响技能可用）：%s: %s", type(e).__name__, e)
        return empty


def _under_managed_dir(path: Path, base: Path) -> bool:
    """技能扫描要跳过的目录：卸载去处 .removed/ 与导入过程的暂存目录。

    这两个位置里的 SKILL.md 一旦被 rglob 读回来，卸载就只是把文件挪了个仍在扫描范围里的地方。
    """

    try:
        rel = path.relative_to(base)
    except Exception:
        rel = path
    parts = [str(p) for p in str(rel).replace("\\", "/").split("/")[:-1]]
    return any(p.startswith(".") or p.endswith((".tmp-import", ".bak-import")) for p in parts)


def _as_requirements(raw: Any) -> list[SkillRequirement]:
    """执行_as_requirements相关逻辑。"""

    if not isinstance(raw, list):
        return []
    out: list[SkillRequirement] = []
    for it in raw:
        if not isinstance(it, dict):
            continue
        rid = str(it.get("id") or "").strip()
        tool = str(it.get("tool") or "").strip()
        if not rid or not tool:
            continue
        exp = _as_dict(it.get("expect"))
        try:
            minimum = int(exp.get("min", 1))
        except Exception:
            minimum = 1
        out.append(
            SkillRequirement(
                id=rid,
                label=str(it.get("label") or rid).strip(),
                tool=tool,
                expect={"kind": str(exp.get("kind") or "tool_called"), "min": max(1, minimum)},
            )
        )
    return out


def build_def(
    obj: dict[str, Any],
    *,
    path: Path,
    registry: ToolRegistry | None,
    origin: str,
    source_kind: str,
    body: str = "",
    ignored_keys: Sequence[str] = (),
) -> SkillDef | None:
    """把一份 manifest 字典（TOML 或 SKILL.md frontmatter）装配成 SkillDef；两条路径共用，避免口径漂移。"""

    skill_id = str(obj.get("id") or "").strip()
    if not skill_id:
        logger.error("skill manifest 缺少 id，已跳过: %s", path)
        return None

    name = str(obj.get("name") or skill_id).strip() or skill_id
    version = str(obj.get("version") or "0.1.0").strip() or "0.1.0"
    description = str(obj.get("description") or "").strip()
    tags = _as_str_list(obj.get("tags"))
    tools = _as_str_list(obj.get("tools"))

    if registry is not None and tools:
        unknown = [t for t in tools if registry.get(t) is None]
        if unknown:
            logger.warning("skill %s 引用了不存在的工具，已忽略: %s", skill_id, ", ".join(unknown))
        tools = [t for t in tools if registry.get(t) is not None]

    p = _as_dict(obj.get("prompt"))
    prompt = SkillPrompt(
        system=str(p.get("system") or ""),
        notes=str(p.get("notes") or ""),
        risk=str(p.get("risk") or ""),
    )

    w = _as_dict(obj.get("workflow"))
    definition = str(w.get("definition") or "")
    definition_path = str(w.get("definition_path") or "").strip()
    if not definition and definition_path:
        definition = _read_text_if_exists((path.parent / definition_path).resolve())
    workflow = SkillWorkflow(kind=str(w.get("kind") or ""), definition=definition, definition_path=definition_path)

    examples: list[SkillExample] = []
    for it in obj.get("examples") or []:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        examples.append(SkillExample(title=title, input=_as_dict(it.get("input")), expected=_as_dict(it.get("expected"))))

    routing = SkillRouting(keywords=_as_str_list(_as_dict(obj.get("routing")).get("keywords")))

    compute = _as_dict(obj.get("compute"))
    # 「声明了」与「能跑」分开记：被信任档挡下的包，界面仍然要能显示它带 .py
    compute_declared = bool(str(compute.get("module") or "").strip())
    compute_module = str(compute.get("module") or "").strip()
    compute_entry = str(compute.get("entry") or "").strip()
    if compute and origin != "builtin" and not settings.skill_compute_user_enabled:
        # 导入包声明的计算模块一律不执行，而且要说破：静默丢掉等于让用户以为几何由代码算，
        # 实际还是模型手算坐标
        compute = {}
        ignored_keys = [*ignored_keys, "compute（导入包默认不执行自带代码；要放开请设 CAD_SKILL_COMPUTE_USER_ENABLED=1）"]

    ag = _as_dict(obj.get("agent"))

    # 只有整包形态（SKILL.md 住在自己目录里）才扫兄弟 .py：单文件形态的 parent 是 user_skills 根，
    # 拿它 rglob 会把别人的包全读进来
    python_info = (_package_python_info(path.parent, declared_module=compute_module,
                                        declared_entry=compute_entry)
                   if source_kind == "md" else {})

    def _int_or(v: Any) -> int:
        try:
            return int(v)
        except Exception:
            return 0

    agent = SkillAgentPolicy(
        review=bool(ag.get("review", True)),
        builder_max_iters=_int_or(ag.get("builder_max_iters")),
        builder_max_tool_calls=_int_or(ag.get("builder_max_tool_calls")),
    )

    return SkillDef(
        skill_id=skill_id,
        name=name,
        version=version,
        description=description,
        tags=tags,
        tools=tools,
        prompt=prompt,
        workflow=workflow,
        examples=examples,
        source_path=str(path),
        body=body,
        body_path=str(path) if source_kind == "md" and body else "",
        requires=_as_requirements(obj.get("requires")),
        routing=routing,
        agent=agent,
        origin=origin,
        source_kind=source_kind,
        compute=compute,
        compute_declared=compute_declared,
        compute_module=compute_module,
        python_info=python_info,
        ignored_keys=[str(k) for k in ignored_keys],
    )


def _parse_skill(path: Path, *, registry: ToolRegistry | None, origin: str = "builtin") -> SkillDef | None:
    """执行_parse_skill相关逻辑。"""
    
    obj = _load_toml(path)
    if not obj:
        if path.is_file() and path.stat().st_size > 0:
            logger.error("skill manifest 无有效内容，已跳过: %s", path)
        return None
    return build_def(obj, path=path, registry=registry, origin=origin, source_kind="toml")


def split_frontmatter(text: str) -> tuple[dict[str, Any], str, list[str]]:
    """拆 SKILL.md：返回 (frontmatter, 正文, 被忽略的未知键)。"""

    raw = text.lstrip("").replace("\r\n", "\n")
    if not raw.startswith("---"):
        raise ValueError("SKILL.md 必须以 --- 开头的 YAML frontmatter")
    rest = raw[3:]
    if rest.startswith("\n"):
        rest = rest[1:]
    end = rest.find("\n---")
    if end < 0:
        raise ValueError("SKILL.md 的 frontmatter 没有结束分隔线 ---")
    head = rest[:end]
    body = rest[end + len("\n---") :]
    nl = body.find("\n")
    body = body[nl + 1 :] if nl >= 0 else ""

    import yaml

    try:
        loaded = yaml.safe_load(head)
    except Exception as e:
        raise ValueError(f"frontmatter 的 YAML 读不出来：{type(e).__name__}: {e}") from e
    if not isinstance(loaded, dict):
        raise ValueError(f"frontmatter 不是键值映射（YAML 解析出的是 {type(loaded).__name__}）")
    ignored = sorted(str(k) for k in loaded.keys() if str(k) not in KNOWN_MD_KEYS)
    return loaded, body.strip(), ignored


def parse_skill_md(path: Path, *, registry: ToolRegistry | None, origin: str = "user") -> SkillDef | None:
    """执行_parse_skill_md相关逻辑。"""

    try:
        fm, body, ignored = split_frontmatter(path.read_text(encoding="utf-8-sig"))
    except Exception as e:
        logger.error("SKILL.md 解析失败，已跳过: %s (%s)", path, e)
        return None
    return build_def(fm, path=path, registry=registry, origin=origin, source_kind="md", body=body, ignored_keys=ignored)


@dataclass(slots=True)
class SkillsStore:
    """技能目录：可多个根，后载入的根同名胜出（用户导入覆盖内置）。

    停用名单来自插件状态文件：被停用的包仍然可查（界面要能把它恢复），但不出现在 list() 里，
    因此模型侧的关键词匹配与技能明细都拿不到它——停用必须真的停用，不能只是界面打个标记。
    """
    
    skills_dir: str
    _skills: dict[str, SkillDef]
    skills_dirs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    state_path: str = ""
    disabled_ids: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, skills_dir: "str | Sequence[str]", *, registry: ToolRegistry | None, state_path: str = "") -> "SkillsStore":
        """执行load相关逻辑。

        单个目录或目录列表都行；列表按后载入者胜出，所以用户导入的根要排在内置根之后。
        """

        roots = [str(skills_dir)] if isinstance(skills_dir, str) else [str(r) for r in (skills_dir or [])]
        roots = [r for r in roots if r.strip()]
        store = cls(skills_dir=roots[0] if roots else "", _skills={}, skills_dirs=roots, warnings=[], state_path=str(state_path or ""))
        store.reload(registry=registry)
        return store

    def list(self) -> list[SkillDef]:
        """当前可用的技能（停用的不在里面）。"""
        
        return sorted((s for s in self._skills.values() if s.enabled), key=lambda s: s.skill_id)

    def list_all(self) -> list[SkillDef]:
        """含停用项的全量列表：技能页要能选中一个停用的包把它恢复回来。"""

        return sorted(self._skills.values(), key=lambda s: s.skill_id)

    def get(self, skill_id: str) -> SkillDef | None:
        """执行get相关逻辑。"""
        
        return self._skills.get(skill_id)

    def reload(self, *, registry: ToolRegistry | None, roots: "Sequence[str] | None" = None, state_path: "str | None" = None) -> None:
        """执行reload相关逻辑。"""
        
        if roots is not None:
            self.skills_dirs = [str(r) for r in roots if str(r).strip()]
            self.skills_dir = self.skills_dirs[0] if self.skills_dirs else ""
        else:
            self.skills_dirs = list(self.skills_dirs) or ([self.skills_dir] if self.skills_dir else [])
        if state_path is not None:
            self.state_path = str(state_path or "")
        from cad_mcp_server.skills.lifecycle import read_disabled

        disabled = set(read_disabled(self.state_path))
        self.disabled_ids = sorted(disabled)
        builtin = str(Path(self.skills_dir).resolve()) if self.skills_dir else ""
        skills: dict[str, SkillDef] = {}
        warns: list[str] = []
        for d in self.skills_dirs:
            base = Path(d).resolve()
            if not base.exists() or not base.is_dir():
                continue
            origin = "builtin" if str(base) == builtin else "user"
            found: list[tuple[Path, str]] = [(p, "toml") for p in sorted(base.glob("*.toml"))]
            found += [(p, "md") for p in sorted(base.rglob("SKILL.md"))]
            for path, kind in found:
                if _under_managed_dir(path, base):
                    # .removed/ 与导入过程中的暂存目录不是技能：把它们读回来等于卸载没生效
                    continue
                s = parse_skill_md(path, registry=registry, origin=origin) if kind == "md" else _parse_skill(path, registry=registry, origin=origin)
                if s is None:
                    continue
                s.enabled = s.skill_id not in disabled
                if s.skill_id in skills:
                    warns.append(f"技能 id {s.skill_id} 重复：{path} 覆盖了 {skills[s.skill_id].source_path}")
                skills[s.skill_id] = s
        missing = sorted(sid for sid in disabled if sid not in skills)
        if missing:
            warns.append("停用名单里有已经不存在的技能：" + "、".join(missing) + "（不影响加载，可忽略）")
        self._skills = skills
        self.warnings = warns
