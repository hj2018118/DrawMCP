"""桌面端侧的技能包管理辅助：把本地目录或 zip 读成整包导入要发的形状。

读盘全部在后台线程里做（门 B2 锁的就是 GUI 线程不发 HTTP/不读大文件这一类）。
这里只做「读成什么」，不收什么一律交给服务端判定：桌面端猜一套、服务端猜另一套，
最后用户看到的是本地能选、导入被拒。
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

PACKAGE_SUFFIXES = (".md", ".toml", ".json", ".py")
MAX_FILES = 64
MAX_FILE_BYTES = 512 * 1024
SKIP_DIR_PREFIXES = (".", "__pycache__")


def _skippable_dir(name: str) -> bool:
    return name.startswith(SKIP_DIR_PREFIXES) or name.endswith((".tmp-import", ".bak-import"))


def find_pack_root(path: Path) -> Path | None:
    """技能包根：选的这个目录里就有 SKILL.md；只有一层子目录时按那一层算。"""

    p = Path(path)
    if (p / "SKILL.md").is_file():
        return p
    subs = [c for c in p.iterdir() if c.is_dir() and not _skippable_dir(c.name) and (c / "SKILL.md").is_file()] if p.is_dir() else []
    return subs[0] if len(subs) == 1 else None


def read_package(path: str) -> dict[str, Any]:
    """读成 /skills/import 的请求体片段：目录给 files，zip 给 base64。

    返回里带上 `label`（包名）与 `pack_root`（按哪个目录算相对路径），
    好让 SKILL.md 不在所选目录正里层时也能把 workflow.json、geo.py 这些同级文件一起带上。
    """

    p = Path(str(path or ""))
    if not p.exists():
        raise FileNotFoundError(f"路径不存在：{p}")
    if p.is_file() and p.suffix.lower() == ".zip":
        blob = p.read_bytes()
        return {"zip": base64.b64encode(blob).decode("ascii"), "files": [], "label": p.name}

    root = find_pack_root(p)
    if root is None:
        raise ValueError(
            f"{str(p)} 里找不到位于根目录的 SKILL.md：它才是技能包的入口。"
            "请把 SKILL.md、workflow.json 与计算模块放在同一个目录下再选那个目录。"
        )
    files: list[dict[str, str]] = []
    for item in sorted(root.rglob("*")):
        if not item.is_file():
            continue
        if any(_skippable_dir(part) for part in item.relative_to(root).parts[:-1]):
            continue
        if item.suffix.lower() not in PACKAGE_SUFFIXES:
            continue
        rel = str(item.relative_to(root)).replace("\\", "/")
        text = item.read_text(encoding="utf-8-sig", errors="replace")
        if len(text.encode("utf-8")) > MAX_FILE_BYTES:
            raise ValueError(f"包里 {rel} 超过 {MAX_FILE_BYTES // 1024}KB，服务端不会收。")
        files.append({"path": rel, "content": text})
        if len(files) > MAX_FILES:
            raise ValueError(f"一个技能包最多 {MAX_FILES} 个文件，{root.name} 里更多。")
    if not any(f["path"] == "SKILL.md" for f in files):
        raise ValueError(f"{str(root)} 里没有 SKILL.md，无法作为技能包导入。")
    return {"zip": "", "files": files, "label": root.name, "pack_root": str(root)}
