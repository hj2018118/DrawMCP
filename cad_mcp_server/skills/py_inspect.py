"""导入技能包时用 AST 读包里 .py 的信息：声明的入口在不在、参数是什么、用了哪些危险能力。

**这里绝不 import、绝不 exec**：上传面与计算信任档是两道独立的闸——
`CAD_SKILL_UPLOAD_ENABLED` 可以开着而计算档关着，那时候导入是允许的、执行是不允许的。
如果为了"看看包里有什么"就去 import 用户的 .py，等于从后门把执行面打开。
所以全部信息都来自 `ast.parse`。
"""

from __future__ import annotations

import ast
from typing import Any, Sequence

# 危险能力清单：不是黑名单拦截（拦不住，也拦错了会挡掉正常包），而是**导入时就摆给人看**，
# 让人在勾信任档之前知道这份代码会碰什么。
RISKY_ATTRS: dict[tuple[str, str], str] = {
    ("os", "system"): "调用系统命令",
    ("os", "popen"): "起子进程",
    ("os", "remove"): "删文件",
    ("os", "rmdir"): "删目录",
    ("subprocess", "run"): "起外部进程",
    ("subprocess", "Popen"): "起外部进程",
    ("subprocess", "call"): "起外部进程",
    ("shutil", "rmtree"): "递归删目录",
    ("socket", "socket"): "联网",
    ("ctypes", "CDLL"): "调原生库",
}
RISKY_NAMES: dict[str, str] = {
    "eval": "动态执行代码",
    "exec": "动态执行代码",
    "compile": "动态编译代码",
    "__import__": "动态导入模块",
    "open": "读写本机文件",
    "input": "读标准输入",
}
RISKY_MODULES: dict[str, str] = {
    "subprocess": "起外部进程",
    "socket": "联网",
    "ctypes": "调原生库",
    "multiprocessing": "起子进程",
    "threading": "起线程",
    "shutil": "文件/目录操作",
    "pathlib": "文件路径操作",
    "os": "系统调用面",
}


def _func_info(node: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any]:
    args = [a.arg for a in list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)]
    if node.args.vararg:
        args.append("*" + node.args.vararg.arg)
    if node.args.kwarg:
        args.append("**" + node.args.kwarg.arg)
    return {
        "name": node.name,
        "args": args,
        "async": isinstance(node, ast.AsyncFunctionDef),
        "doc": ast.get_docstring(node) or "",
        "lines": int(getattr(node, "lineno", 0) or 0),
    }


def _returned_keys(tree: ast.AST) -> list[str]:
    """入口函数 return 的字典字面量里有哪些键：计算模块必须回 {"ops": [...]}。

    只在 return 后面直接是 dict 字面量时才认；先把 dict 装进变量再 return 的写法认不出来，
    那种情况返回空列表，由调用方降级成提示而不是拒收。
    """

    keys: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            for k in node.value.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str):
                    keys.append(k.value)
    return sorted(set(keys))


def _risk_scan(tree: ast.AST) -> list[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in RISKY_NAMES:
                found.add(f"{fn.id}（{RISKY_NAMES[fn.id]}）")
            elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                pair = (fn.value.id, fn.attr)
                if pair in RISKY_ATTRS:
                    found.add(f"{pair[0]}.{pair[1]}（{RISKY_ATTRS[pair]}）")
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name.split(".")[0] for a in getattr(node, "names", [])] if isinstance(node, ast.Import) else [
                (node.module or "").split(".")[0]
            ]
            for m in mods:
                if m in RISKY_MODULES:
                    found.add(f"import {m}（{RISKY_MODULES[m]}）")
    return sorted(found)


def inspect_python_files(
    files: Sequence[tuple[str, str]],
    *,
    declared_module: str = "",
    declared_entry: str = "",
    on_syntax_error: str = "raise",
) -> dict[str, Any]:
    """读包里每个 .py 的信息；返回给导入响应，让界面能显示"这个包带了什么代码"。

    `on_syntax_error="report"` 给扫描面用：手工改坏的包不能让技能列表整个读不出这个包，
    把那一个文件记成 `parse_error` 就好；导入面仍用默认的 `"raise"`，语法坏的包直接拒收。
    """

    out: list[dict[str, Any]] = []
    entry_found = False
    entry_args: list[str] = []
    entry_returns_ops: "bool | None" = None
    risks: list[str] = []
    for path, text in files:
        if not path.lower().endswith(".py"):
            continue
        try:
            tree = ast.parse(str(text or ""), filename=path)
        except SyntaxError as e:
            if on_syntax_error != "report":
                raise ValueError(f"{path} 不是有效的 Python：第 {e.lineno} 行 {e.msg}") from e
            out.append({"path": path, "bytes": len(str(text or "").encode("utf-8")),
                        "functions": [], "classes": [], "module_constants": [], "risks": [],
                        "parse_error": f"第 {e.lineno} 行 {e.msg}"})
            continue
        funcs = [_func_info(n) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        top = [f for f in funcs if f["name"] != "<lambda>"]
        classes = sorted({n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)})
        consts = sorted({t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name) and t.id.isupper()})
        info: dict[str, Any] = {
            "path": path,
            "bytes": len(str(text or "").encode("utf-8")),
            "functions": [{"name": f["name"], "args": f["args"]} for f in top],
            "classes": classes,
            "module_constants": consts[:12],
            "risks": _risk_scan(tree),
        }
        risks.extend(str(r) for r in info["risks"])
        if declared_module and path.rsplit("/", 1)[-1] == declared_module.rsplit("/", 1)[-1]:
            hit = next((f for f in top if f["name"] == declared_entry), None)
            entry_found = hit is not None
            if hit is not None:
                entry_args = list(hit["args"])
                keys = _returned_keys(tree)
                entry_returns_ops = ("ops" in keys) if keys else None
            info["is_declared_compute_module"] = True
            info["declared_entry"] = declared_entry
            info["entry_found"] = entry_found
        out.append(info)
    return {
        "python_files": out,
        "python_file_count": len(out),
        "declared_module": declared_module,
        "declared_entry": declared_entry,
        "entry_found": entry_found,
        "entry_args": entry_args,
        "entry_returns_ops": entry_returns_ops,
        "risk_summary": sorted(set(risks)),
    }
