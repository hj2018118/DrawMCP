"""整包导入：把一个技能目录（SKILL.md + workflow.json + 自带计算模块）收进用户技能根。

单文件导入只能带一份 SKILL.md，而真正的独立技能包靠工作流和计算模块才成其为包，
所以这里收 files 或 zip，并把三件事当成硬约束：
1. 校验全部通过之前一个字节都不许写进用户根（拒了却留文件是最坏的假成功）；
2. 包内出现的每个文件都要被认识，不认识的文件要说出来而不是静默丢掉；
3. 覆盖同名包走「旧的先改名、新的再改名」，第二步失败就把旧的改回来，不许出现两边都没了。
"""

from __future__ import annotations

import base64
import io
import json
import os
import shutil
import time
import zipfile
from pathlib import Path
from typing import Any, Sequence

from cad_mcp_server.skills.importer import SkillImportError, _check_id, _as_tool_list
from cad_mcp_server.skills.models import KNOWN_REQUIRE_KINDS
from cad_mcp_server.skills.store import build_def, split_frontmatter
from cad_mcp_server.tool_registry import ToolRegistry

MAX_PACKAGE_BYTES = 4 * 1024 * 1024
MAX_FILE_BYTES = 512 * 1024
MAX_FILE_COUNT = 64
ALLOWED_PACKAGE_SUFFIXES = (".md", ".toml", ".json", ".py")
STAGE_SUFFIX = ".tmp-import"
BACKUP_SUFFIX = ".bak-import"
# 打包时常见的伴生文件：不是技能内容，静默跳过但不能装作收下了
IGNORED_ENTRY_NAMES = ("__macosx/", ".ds_store", "__pycache__/", "thumbs.db", ".git/")


def _replace_retry(src: Path, dst: Path) -> None:
    last: Exception | None = None
    for i in range(8):
        try:
            os.replace(src, dst)
            return
        except OSError as e:
            last = e
            if getattr(e, "winerror", None) not in (5, 32):
                raise
        time.sleep(0.03 * (i + 1))
    if last is not None:
        raise last


def _norm_rel(path: str) -> str:
    raw = str(path or "").strip().replace("\\", "/").lstrip("./")
    if not raw:
        raise SkillImportError(400, "bad_entry_path", "包里有空路径的条目，不知道它是什么文件。", {"field": "files"})
    parts = raw.split("/")
    for p in parts:
        if p in ("", "..", ".") or (len(p) > 1 and p[1] == ":"):
            raise SkillImportError(
                400,
                "path_in_entry",
                f"条目路径 {raw!r} 带 .. 或绝对路径；整包里的每个文件都必须留在包目录内。",
                {"field": "files", "entry": raw},
            )
    return "/".join(parts)


def _check_suffix(rel: str) -> None:
    suffix = Path(rel).suffix.lower()
    if suffix not in ALLOWED_PACKAGE_SUFFIXES:
        raise SkillImportError(
            400,
            "unsupported_file_type",
            f"包里 {rel} 是 {suffix or '无扩展名'}，只收 {'、'.join(ALLOWED_PACKAGE_SUFFIXES)}；"
            "可执行文件与脚本以外的资源一律不进技能包。",
            {"field": "files", "entry": rel, "allowed": list(ALLOWED_PACKAGE_SUFFIXES)},
        )


def _entries_from_files(files: Any) -> list[tuple[str, str]]:
    if not isinstance(files, list) or not files:
        raise SkillImportError(
            400,
            "empty_package",
            "整包导入需要 files 数组（每项含 path 与 content），收到的不是数组或是空的。",
            {"field": "files", "hint": "files=[{\"path\": \"SKILL.md\", \"content\": \"---\\nid: ...\"}, ...]"},
        )
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            raise SkillImportError(400, "bad_package_item", f"files 里有一项不是对象，收到 {type(item).__name__}。", {"field": "files"})
        rel = _norm_rel(str(item.get("path") or ""))
        if rel in seen:
            raise SkillImportError(400, "duplicate_entry", f"包里 {rel} 出现了两次，后一份会覆盖前一份，不收。", {"field": "files", "entry": rel})
        seen.add(rel)
        _check_suffix(rel)
        content = item.get("content")
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False, indent=2)
        text = str(content if content is not None else "")
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise SkillImportError(400, "too_large", f"包里 {rel} 超过 {MAX_FILE_BYTES // 1024}KB，不收。", {"field": "files", "entry": rel})
        out.append((rel, text))
    if len(out) > MAX_FILE_COUNT:
        raise SkillImportError(400, "too_many_files", f"一个技能包最多 {MAX_FILE_COUNT} 个文件，收到 {len(out)} 个。", {"field": "files"})
    return out


def _entries_from_zip(zip_b64: str) -> list[tuple[str, str]]:
    raw = str(zip_b64 or "")
    try:
        blob = base64.b64decode(raw, validate=False)
    except Exception as e:
        raise SkillImportError(400, "bad_zip", f"zip 内容 base64 解不开：{type(e).__name__}: {e}", {"field": "zip"}) from e
    if len(blob) > MAX_PACKAGE_BYTES:
        raise SkillImportError(400, "too_large", f"zip 超过 {MAX_PACKAGE_BYTES // 1024}KB，不收。", {"field": "zip", "max_bytes": MAX_PACKAGE_BYTES})
    try:
        zf = zipfile.ZipFile(io.BytesIO(blob))
    except Exception as e:
        raise SkillImportError(400, "bad_zip", f"这不是有效的 zip：{type(e).__name__}: {e}", {"field": "zip"}) from e
    entries: list[tuple[str, str]] = []
    total = 0
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILE_COUNT:
            raise SkillImportError(400, "too_many_files", f"zip 里有 {len(infos)} 个文件，超过 {MAX_FILE_COUNT} 个上限。", {"field": "zip"})
        for info in infos:
            rel = str(info.filename or "").replace("\\", "/")
            low = rel.lower()
            if any(low.startswith(p) or f"/{p}" in low for p in IGNORED_ENTRY_NAMES):
                continue
            if low.endswith(".pyc"):
                continue
            names = _norm_rel(rel).split("/")
            suffix = Path(names[-1]).suffix.lower()
            if suffix not in ALLOWED_PACKAGE_SUFFIXES:
                raise SkillImportError(
                    400,
                    "unsupported_file_type",
                    f"zip 里 {rel} 是 {suffix or '无扩展名'}，只收 {'、'.join(ALLOWED_PACKAGE_SUFFIXES)}。",
                    {"field": "zip", "entry": rel, "allowed": list(ALLOWED_PACKAGE_SUFFIXES)},
                )
            total += int(info.file_size or 0)
            if total > MAX_PACKAGE_BYTES:
                raise SkillImportError(400, "too_large", f"zip 解开后有 {total} 字节，超过 {MAX_PACKAGE_BYTES} 上限（解压炸弹防护）。", {"field": "zip"})
            try:
                text = zf.read(info).decode("utf-8-sig")
            except Exception as e:
                raise SkillImportError(400, "bad_zip_entry", f"zip 里 {rel} 读不成 UTF-8 文本：{type(e).__name__}: {e}", {"field": "zip", "entry": rel}) from e
            entries.append((_norm_rel(rel), text))

    # 打整个文件夹进 zip 会带一层目录：内容都在同一层目录下时把这层剥掉
    prefixes = {e[0].split("/")[0] for e in entries if "/" in e[0]}
    if entries and len(prefixes) == 1 and all("/" in e[0] for e in entries):
        top = next(iter(prefixes))
        stripped = [(e[0][len(top) + 1 :], e[1]) for e in entries]
        if any("/" not in e[0] for e in stripped):
            return stripped
    return entries


def _collect_entries(body: dict[str, Any]) -> tuple[list[tuple[str, str]], str]:
    files = body.get("files")
    zip_b64 = body.get("zip")
    if files and zip_b64:
        raise SkillImportError(400, "two_package_forms", "files 与 zip 只能给一种，这里两个都给了。", {"field": "files"})
    if zip_b64:
        return _entries_from_zip(str(zip_b64)), "zip"
    if isinstance(files, list) and files:
        return _entries_from_files(files), "files"
    raise SkillImportError(
        400,
        "empty_package",
        "整包导入需要 files 数组或 zip（base64）其中之一。",
        {"field": "files", "hint": "files=[{\"path\": \"SKILL.md\", \"content\": \"...\"}] 或 zip=\"<base64>\""},
    )


def _find_manifests(entries: Sequence[tuple[str, str]]) -> tuple[str, str]:
    """返回 (SKILL.md 路径, 正文)；包里必须恰好有一份根级 SKILL.md。"""

    roots = [e for e in entries if e[0] == "SKILL.md"]
    nested = [e[0] for e in entries if e[0].endswith("/SKILL.md")]
    if not roots:
        raise SkillImportError(
            400,
            "missing_skill_md",
            "包根目录里没有 SKILL.md"
            + (f"（只在子目录里找到 {nested[0]}；SKILL.md 必须位于包根）" if nested else "")
            + "。整包导入以 SKILL.md 为入口，只有 .toml 的技能请走单文件导入。",
            {"field": "files", "found": [e[0] for e in entries][:12], "hint": "把 SKILL.md 放在 zip 的第一层"},
        )
    if len(roots) > 1:
        raise SkillImportError(400, "duplicate_manifest", "包里有多份根级 SKILL.md，无法确定哪个是本技能。", {"field": "files"})
    return roots[0]


def _validate_workflow(fm: dict[str, Any], entries: Sequence[tuple[str, str]], registry: ToolRegistry | None) -> dict[str, Any]:
    """工作流形状与工具存在性在这里查到底：store 读不到 definition_path 只会静默给出一个没工作流的技能。

    返回里的 definition 是把 definition_path 那份内容就地带上，探针要在「包还没落盘」的阶段
    就装配出真实形状，否则导入响应会说这个包没有工作流，而列表页下一次刷新又说有。
    """

    wf = fm.get("workflow") if isinstance(fm.get("workflow"), dict) else {}
    kind = str(wf.get("kind") or "").strip()
    if kind and kind != "sequence":
        raise SkillImportError(
            400,
            "unknown_workflow_kind",
            f"workflow.kind={kind!r} 桌面端不会执行，认识的是 sequence。",
            {"field": "workflow.kind", "known": ["sequence"]},
        )
    definition = str(wf.get("definition") or "").strip()
    definition_path = str(wf.get("definition_path") or "").strip()
    doc: dict[str, Any] = {}
    used_text = definition
    if definition:
        try:
            doc = json.loads(definition)
        except Exception as e:
            raise SkillImportError(400, "bad_workflow_json", f"workflow.definition 不是有效 JSON：{type(e).__name__}: {e}", {"field": "workflow.definition"}) from e
    elif definition_path:
        hit = next((e for e in entries if e[0] == definition_path), None)
        if hit is None:
            raise SkillImportError(
                400,
                "workflow_file_missing",
                f"workflow.definition_path 指向 {definition_path!r}，但包里没有这个文件；技能会被装成「没有工作流」，界面与骨架都落空。",
                {"field": "workflow.definition_path", "found": [e[0] for e in entries][:12]},
            )
        used_text = hit[1]
        try:
            doc = json.loads(hit[1])
        except Exception as e:
            raise SkillImportError(400, "bad_workflow_json", f"{definition_path} 不是有效 JSON：{type(e).__name__}: {e}", {"field": "workflow.definition_path", "entry": definition_path}) from e
    else:
        return {"steps": 0, "inputs": [], "definition": ""}

    if not isinstance(doc, dict):
        raise SkillImportError(400, "bad_workflow_shape", "工作流顶层必须是 JSON 对象（含 steps 与 inputs_schema）。", {"field": "workflow"})
    steps = doc.get("steps")
    if steps is None:
        return {"steps": 0, "inputs": sorted(str(k) for k in ((doc.get("inputs_schema") or {}).get("properties") or {})) if isinstance(doc.get("inputs_schema"), dict) else [], "definition": used_text}
    if not isinstance(steps, list) or not steps:
        raise SkillImportError(400, "bad_workflow_shape", "workflow steps 必须是非空数组。", {"field": "workflow.steps"})
    bad: list[str] = []
    unknown_tools: list[str] = []
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            bad.append(f"第 {i + 1} 步不是对象")
            continue
        tool = str(step.get("tool") or "").strip()
        compute = str(step.get("compute") or "").strip()
        if not tool and not compute:
            bad.append(f"第 {i + 1} 步既没有 tool 也没有 compute")
        if tool and registry is not None and registry.get(tool) is None:
            unknown_tools.append(f"第 {i + 1} 步: {tool}")
    if bad:
        raise SkillImportError(400, "bad_workflow_shape", "工作流步骤形状不对：" + "；".join(bad[:5]), {"field": "workflow.steps"})
    if unknown_tools:
        raise SkillImportError(
            400,
            "unknown_tools",
            "工作流里这些工具在注册表里不存在：" + "；".join(unknown_tools[:6]) + "。骨架跑到这一步会失败，而现场只看到一条未知工具。",
            {"field": "workflow.steps", "unknown": unknown_tools},
        )
    schema = doc.get("inputs_schema")
    if schema is not None and not isinstance(schema, dict):
        raise SkillImportError(400, "bad_workflow_shape", "inputs_schema 必须是 JSON 对象。", {"field": "workflow.inputs_schema"})
    return {
        "steps": len(steps),
        "inputs": sorted(str(k) for k in ((schema or {}).get("properties") or {})) if isinstance(schema, dict) else [],
        "definition": used_text,
    }


def _validate_compute(fm: dict[str, Any], entries: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """计算模块必须真在包里：frontmatter 写了个不存在的 .py，运行时会以「模块不存在」中止骨架。"""

    compute = fm.get("compute") if isinstance(fm.get("compute"), dict) else {}
    module = str(compute.get("module") or "").strip()
    entry = str(compute.get("entry") or "").strip()
    if not module:
        return {"declared": False}
    rel = _norm_rel(module)
    if Path(rel).suffix.lower() != ".py":
        raise SkillImportError(400, "bad_compute_module", f"compute.module={module!r} 不是 .py 文件。", {"field": "compute.module"})
    if not any(e[0] == rel for e in entries):
        raise SkillImportError(
            400,
            "compute_file_missing",
            f"frontmatter 声明的计算模块 {rel} 不在包里，骨架跑到这一步会停。",
            {"field": "compute.module", "found": [e[0] for e in entries][:12]},
        )
    if not entry:
        raise SkillImportError(400, "bad_compute_module", f"compute.module={rel} 有，但没写 compute.entry（要调用的函数名）。", {"field": "compute.entry"})
    return {"declared": True, "module": rel, "entry": entry}


def import_package(
    *,
    body: dict[str, Any],
    user_root: str,
    builtin_roots: Sequence[str] = (),
    registry: ToolRegistry | None,
) -> dict[str, Any]:
    """校验并落盘一个技能包；返回结构照实回显写入了哪些文件、覆盖了没有、哪些键被忽略。"""

    root = Path(str(user_root or ""))
    if not str(user_root or "").strip():
        raise SkillImportError(500, "user_root_missing", "用户技能根没配置，整包导入没地方写。", {"switch": "CAD_USER_SKILLS_DIR"})

    entries, form = _collect_entries(body)
    overwrite = bool(body.get("overwrite") is True)

    manifest_path, manifest_text = _find_manifests(entries)
    try:
        fm, text_body, ignored = split_frontmatter(manifest_text)
    except ValueError as e:
        raise SkillImportError(400, "bad_frontmatter", f"SKILL.md 的 frontmatter 读不出来：{e}", {"field": "files", "entry": "SKILL.md"}) from e

    if not str(fm.get("name") or "").strip():
        raise SkillImportError(400, "missing_name", "SKILL.md 里缺 name 字段：列表上要靠它认人，不能只给 id。", {"field": "name"})

    skill_id, target_dir = _check_id(fm, root, [Path(p) for p in builtin_roots])

    bad_kinds = []
    for it in fm.get("requires") or []:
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

    dropped = [t for t in _as_tool_list(fm.get("tools")) if registry is not None and registry.get(t) is None]
    if dropped:
        raise SkillImportError(
            400,
            "unknown_tools",
            "技能声明了注册表里不存在的工具：" + "、".join(dropped) + "。store 会静默丢掉它们，技能就少几个能力而界面看不出来。",
            {"field": "tools", "unknown": dropped},
        )

    workflow_echo = _validate_workflow(fm, entries, registry)
    compute_echo = _validate_compute(fm, entries)
    # 包里的 .py 用 AST 读信息（绝不 import：上传面与计算信任档是两道独立的闸）
    from cad_mcp_server.skills.py_inspect import inspect_python_files

    try:
        py_info = inspect_python_files(
            entries,
            declared_module=str(compute_echo.get("module") or ""),
            declared_entry=str(compute_echo.get("entry") or ""),
        )
    except ValueError as e:
        raise SkillImportError(400, "bad_python_syntax", f"包里的 Python 读不出语法树：{e}", {"field": "files"}) from e
    if compute_echo.get("declared") and not py_info.get("entry_found"):
        mod = next((f for f in py_info["python_files"] if f.get("is_declared_compute_module")), None)
        have = "、".join(str(f["name"]) for f in (mod or {}).get("functions", [])[:8]) or "（一个函数都没有）"
        raise SkillImportError(
            400,
            "compute_entry_missing",
            f"frontmatter 说计算入口是 {compute_echo.get('entry')!r}，但 {compute_echo.get('module')} 里没有这个顶层函数；"
            f"它定义的函数有：{have}。骨架跑到那一步只会报「没有可调用入口」。",
            {"field": "compute.entry", "module": compute_echo.get("module"), "functions": [f["name"] for f in (mod or {}).get("functions", [])]},
        )
    if py_info.get("entry_returns_ops") is False:
        raise SkillImportError(
            400,
            "compute_entry_shape",
            f"计算入口 {compute_echo.get('entry')}() 返回的字典里没有 ops 键——骨架靠 ops 逐条落图，"
            "没有它等于算完什么也不画。",
            {"field": "compute.entry", "module": compute_echo.get("module")},
        )

    # 用 store 自己的装配路径证明这份包能用。探针把包里那份工作流正文就地塞进 frontmatter：
    # 这时 target_dir 还没落盘，按 definition_path 读文件只会读到一个空工作流，
    # 于是导入响应会说「这个包没有工作流」，而刷新后的列表又说有——同一份包两个口径。
    fm_probe = dict(fm)
    if workflow_echo.get("definition"):
        wf_probe = dict(fm.get("workflow") if isinstance(fm.get("workflow"), dict) else {})
        wf_probe["definition"] = workflow_echo["definition"]
        fm_probe["workflow"] = wf_probe
    md_path = target_dir / "SKILL.md"
    probe = build_def(fm_probe, path=md_path, registry=registry, origin="user", source_kind="md", body=text_body, ignored_keys=ignored)
    if probe is None:
        raise SkillImportError(400, "unusable_manifest", f"技能 {skill_id} 解析得出但装不出来，通常是 id 不合规矩。", {"field": "id"})

    pre_existed = target_dir.exists()
    if pre_existed and not overwrite:
        raise SkillImportError(
            409,
            "skill_exists",
            f"技能 {skill_id} 已经存在于 {str(target_dir)}；确认要用这份包覆盖它请把 overwrite 置为 true。",
            {"field": "id", "existing_path": str(target_dir), "hint": "overwrite=true 才会替换"},
        )

    written = _write_package(root, skill_id, entries, overwrite=overwrite)
    overwrote = bool(pre_existed and overwrite)

    return {
        "ok": True,
        "skill": probe.as_summary(),
        "mode": "package",
        "package_form": form,
        "path": str(root / skill_id),
        "files_written": written,
        "overwrote": overwrote,
        # 这里要的是 store 装配后真正被忽略的键，导入包被关掉的 compute 也在这条口径里
        "ignored_keys": list(probe.ignored_keys),
        "requires_count": len(probe.requires),
        "body_chars": len(probe.body),
        "workflow_steps": workflow_echo.get("steps", 0),
        "workflow_inputs": workflow_echo.get("inputs", []),
        "compute": compute_echo,
        # 包内 Python 清单：文件、函数与参数、危险能力面（导入时就摆给人看）
        "python": py_info,
        # 这份包的代码到底能不能跑，由信任档决定，必须说破：否则用户以为几何由代码算，实际模型在手算
        "compute_executable": bool(probe.compute.get("module")),
        "warnings": ([f"技能 id {skill_id} 覆盖了同名技能包"] if overwrote else [])
        + ([f"包内 Python 用到了这些能力，勾信任档前先确认：{r}" for r in py_info.get("risk_summary") or []]),
    }


def _write_package(root: Path, skill_id: str, entries: Sequence[tuple[str, str]], *, overwrite: bool) -> list[str]:
    """先写暂存目录再改名：中途失败不留半成品，也不会把旧包和新书一起弄没。"""

    target = root / skill_id
    stage = root / f"{skill_id}{STAGE_SUFFIX}"
    backup = root / f"{skill_id}{BACKUP_SUFFIX}"
    _rmtree_quiet(stage)
    _rmtree_quiet(backup)
    written: list[str] = []
    try:
        for rel, text in entries:
            dest = (stage / rel).resolve()
            try:
                inside = dest.is_relative_to(stage.resolve())
            except AttributeError:  # pragma: no cover - py<3.9
                inside = str(dest).startswith(str(stage.resolve()))
            if not inside:
                raise SkillImportError(400, "path_escape", f"条目 {rel} 会写到暂存目录以外，已拒绝。", {"field": "files", "entry": rel})
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(str(text), encoding="utf-8")
            written.append(rel)
        if target.exists():
            _replace_retry(target, backup)
        try:
            _replace_retry(stage, target)
        except Exception:
            if backup.exists():
                _replace_retry(backup, target)
            raise
    except SkillImportError:
        _rmtree_quiet(stage)
        _rmtree_quiet(backup)
        raise
    except Exception as e:
        _rmtree_quiet(stage)
        _rmtree_quiet(backup)
        raise SkillImportError(500, "write_failed", f"技能包写入失败：{type(e).__name__}: {e}", {"path": str(target)}) from e
    if not (target / "SKILL.md").is_file():
        raise SkillImportError(500, "write_failed", f"写入后 {str(target / 'SKILL.md')} 不在，落盘没成功。", {"path": str(target)})
    if backup.exists():
        _rmtree_quiet(backup)
    return written


def _rmtree_quiet(path: Path) -> None:
    try:
        if path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    except OSError:
        pass
