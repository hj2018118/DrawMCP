"""多会话存储：一个会话一份 jsonl，index.json 只记标题/时间/条数。

消息本体仍由 chat_history.py 读写，这里只管会话这一层，避免两套 jsonl 实现。
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from cad_chat_desktop.chat_history import append_record, load_records

INDEX_NAME = "index.json"
_TITLE_MAX = 24
# 单引号定界：串里要含 ASCII 双引号，用双引号定界就会把字符串截断
_TRAILING_PUNCT = '，。、！？；：,.;:!?（(【[“"'
_SID_RE = re.compile(r"^[0-9a-f]{8,64}$")


def sessions_root_for(history_path: Path) -> Path:
    """会话目录跟着历史文件走：改历史路径时界面与会话不会各说各话。"""
    
    return Path(str(history_path).strip() or "chat_history.jsonl").resolve().parent / "sessions"


def _safe_title(text: str, fallback: str) -> str:
    """执行_safe_title相关逻辑。"""
    
    s = " ".join(str(text or "").split())
    if not s:
        return fallback
    if len(s) <= _TITLE_MAX:
        return s
    # 截断要落在字上，别留一个「画一个 10000x8000 的房子平面，」这种半截逗号
    cut = s[:_TITLE_MAX].rstrip(_TRAILING_PUNCT)
    return (cut or s[:_TITLE_MAX]) + "…"


class SessionStore:
    """会话列表与落盘。"""
    
    def __init__(self, root: Path) -> None:
        """初始化对象。"""
        
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _index_path(self) -> Path:
        """执行_index_path相关逻辑。"""
        
        return self.root / INDEX_NAME

    def _read_index(self) -> list[dict[str, Any]]:
        """索引坏了不能让整个会话栏空白：退回扫描目录重建可见会话。"""
        
        p = self._index_path()
        if p.exists():
            try:
                obj = json.loads(p.read_text(encoding="utf-8") or "[]")
            except Exception:
                obj = None
            if isinstance(obj, list):
                out = [d for d in obj if isinstance(d, dict) and str(d.get("id") or "")]
                if out:
                    return out
        rows: list[dict[str, Any]] = []
        for f in sorted(self.root.glob("*.jsonl")):
            rows.append(
                {
                    "id": f.stem,
                    "title": "恢复的会话",
                    "created_at": f.stat().st_mtime,
                    "updated_at": f.stat().st_mtime,
                    "message_count": 0,
                }
            )
        return rows

    def _write_index(self, rows: list[dict[str, Any]]) -> None:
        """原子替换：写一半失败不能把会话清单清空。同 id 只保留最近的一条。"""
        
        dedup: dict[str, dict[str, Any]] = {}
        for d in rows:
            sid = str(d.get("id") or "")
            if not sid:
                continue
            prev = dedup.get(sid)
            if prev is None or float(d.get("updated_at") or 0) >= float(prev.get("updated_at") or 0):
                dedup[sid] = d
        tmp = self._index_path().with_name(self._index_path().name + ".tmp")
        tmp.write_text(json.dumps(list(dedup.values()), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._index_path())

    def sessions(self) -> list[dict[str, Any]]:
        """按最近使用排序。"""
        
        return sorted(self._read_index(), key=lambda d: float(d.get("updated_at") or 0), reverse=True)

    def _find(self, sid: str) -> dict[str, Any] | None:
        """执行_find相关逻辑。"""
        
        for d in self._read_index():
            if str(d.get("id") or "") == sid:
                return d
        return None

    def record_path(self, sid: str) -> Path:
        """会话 id 只允许十六进制，防止把路径片段当 id 传进来写到目录外面。"""
        
        s = str(sid or "").strip().lower()
        if not _SID_RE.match(s):
            raise ValueError(f"非法会话 id: {sid!r}")
        return self.root / f"{s}.jsonl"

    def create(self, title: str = "新会话") -> dict[str, Any]:
        """执行create相关逻辑。"""
        
        now = time.time()
        row = {
            "id": uuid.uuid4().hex[:16],
            "title": _safe_title(title, "新会话"),
            "created_at": now,
            "updated_at": now,
            "message_count": 0,
        }
        # 先登记索引再建空文件：反过来会让 _read_index 的扫目录兜底把同一个 id 数两遍
        rows = [d for d in self._read_index() if str(d.get("id") or "") != row["id"]]
        rows.append(row)
        self._write_index(rows)
        self.record_path(row["id"]).touch()
        return row

    def ensure_first(self) -> dict[str, Any]:
        """执行ensure_first相关逻辑。"""
        
        rows = self.sessions()
        if rows:
            return rows[0]
        return self.create("新会话")

    def rename(self, sid: str, title: str) -> None:
        """执行rename相关逻辑。"""
        
        rows = self._read_index()
        changed = False
        for d in rows:
            if str(d.get("id") or "") == sid:
                d["title"] = _safe_title(title, str(d.get("title") or "会话"))
                changed = True
        if changed:
            self._write_index(rows)

    def remove(self, sid: str) -> None:
        """删会话要连本体一起删，留个孤儿 jsonl 迟早被恢复逻辑捞回来。"""
        
        p = self.record_path(sid)
        if p.exists():
            p.unlink()
        self._write_index([d for d in self._read_index() if str(d.get("id") or "") != sid])

    def touch(self, sid: str, *, message_count: int | None = None, title_from_first_user: bool = True) -> None:
        """追加消息后刷新索引；标题只在还是默认值时由首条用户消息接管。"""
        
        rows = self._read_index()
        for d in rows:
            if str(d.get("id") or "") != sid:
                continue
            d["updated_at"] = time.time()
            if isinstance(message_count, int):
                d["message_count"] = message_count
            if title_from_first_user and str(d.get("title") or "") in ("新会话", "恢复的会话", ""):
                first = self._first_user_text(sid)
                if first:
                    d["title"] = _safe_title(first, str(d.get("title") or "会话"))
        self._write_index(rows)

    def _first_user_text(self, sid: str) -> str:
        """执行_text相关逻辑。"""
        
        for r in load_records(self.record_path(sid), max_messages=0):
            if str(r.get("role") or "") == "user":
                t = str(r.get("text") or "").strip()
                if t:
                    return t
                if r.get("images"):
                    return "贴图提问"
        return ""

    def append(self, sid: str, record: dict[str, Any], *, max_messages: int) -> None:
        """执行append相关逻辑。"""
        
        p = self.record_path(sid)
        append_record(p, record, max_messages=max_messages)
        n = len(load_records(p, max_messages=0))
        self.touch(sid, message_count=n)

    def load(self, sid: str, *, max_messages: int) -> list[dict[str, Any]]:
        """执行加载相关逻辑。"""
        
        return load_records(self.record_path(sid), max_messages=max_messages)

    def clear(self, sid: str) -> None:
        """清空当前会话的内容但保留会话本身，符合「清空」而不是「删除」。
        
        必须就地截断：unlink + touch 中间有一段「文件不存在」的空窗，
        任何正在遍历 sessions 目录的人（测试驱动器、将来的索引器）都会撞上 FileNotFoundError。
        """
        
        p = self.record_path(sid)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("", encoding="utf-8")
        self.touch(sid, message_count=0)

    def migrate_legacy(self, legacy: Path) -> dict[str, Any] | None:
        """把单文件历史搬成第一个会话；原文件改名保留，不拿用户的记录当迁移耗材。"""
        
        legacy = Path(legacy)
        if not legacy.exists():
            return None
        if self._read_index():
            return None
        records = load_records(legacy, max_messages=0)
        if not records:
            return None
        row = self.create(_safe_title(str(records[0].get("text") or ""), "历史会话"))
        dst = self.record_path(row["id"])
        dst.write_text(legacy.read_text(encoding="utf-8"), encoding="utf-8")
        self.touch(row["id"], message_count=len(records))
        legacy.rename(legacy.with_name(legacy.stem + ".migrated" + legacy.suffix))
        return row
