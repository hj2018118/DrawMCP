"""模块功能封装。"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from typing import Any
from urllib.parse import parse_qs, urlparse

from CadMcpWorkbench.server import log_buffer
from CadMcpWorkbench.server.routes import handle


class _ThreadingHttpServer(ThreadingMixIn, HTTPServer):
    """类型封装。"""
    
    daemon_threads = True

def _to_scalar_dict(qs: dict[str, list[str]]) -> dict[str, Any]:
    """执行_to_scalar_dict相关逻辑。"""
    
    out: dict[str, Any] = {}
    for k, v in qs.items():
        if not v:
            continue
        out[k] = v[0]
    for k in ("limit", "offset"):
        if k in out:
            try:
                out[k] = int(out[k])
            except Exception:
                pass
    for k in ("max_results", "depth", "max_entities"):
        if k in out:
            try:
                out[k] = int(out[k])
            except Exception:
                pass
    for k in ("min_x", "min_y", "max_x", "max_y"):
        if k in out:
            try:
                out[k] = float(out[k])
            except Exception:
                pass
    for k in ("include_props", "include_total", "include_stats", "case_sensitive", "include_blocks", "include_geometry", "include_local", "include_wcs"):
        if k in out:
            v = str(out[k]).lower()
            out[k] = v in ("1", "true", "yes", "on")
    return out

def start_server(*, host: str, port: int, token: str) -> tuple[_ThreadingHttpServer, threading.Thread]:
    """执行start_server相关逻辑。"""
    
    class Handler(BaseHTTPRequestHandler):
        """类型封装。"""
        
        def _read_json(self) -> dict[str, Any] | None:
            """执行_read_json相关逻辑。"""
            
            try:
                n = int(self.headers.get("Content-Length") or "0")
            except Exception:
                n = 0
            if n <= 0:
                return None
            raw = self.rfile.read(n)
            try:
                obj = json.loads(raw.decode("utf-8"))
            except Exception:
                return None
            return obj if isinstance(obj, dict) else None

        def _write(self, status: int, obj: dict[str, Any]) -> None:
            """执行_write相关逻辑。"""
            
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            """执行do_GET相关逻辑。"""
            
            u = urlparse(self.path)
            q = _to_scalar_dict(parse_qs(u.query))
            status, obj = handle("GET", u.path, query=q, body=None, auth_header=self.headers.get("Authorization"), token=token)
            log_buffer.append(f"GET {u.path} {status} ok={obj.get('ok')}")
            self._write(status, obj)

        def do_POST(self) -> None:
            """执行do_POST相关逻辑。"""
            
            u = urlparse(self.path)
            q = _to_scalar_dict(parse_qs(u.query))
            body = self._read_json()
            status, obj = handle("POST", u.path, query=q, body=body, auth_header=self.headers.get("Authorization"), token=token)
            log_buffer.append(f"POST {u.path} {status} ok={obj.get('ok')}")
            self._write(status, obj)

        def log_message(self, format: str, *args: Any) -> None:
            """执行log_message相关逻辑。"""
            
            return

    srv: _ThreadingHttpServer = _ThreadingHttpServer((host, int(port)), Handler)
    th = threading.Thread(target=srv.serve_forever, name="CadMcpWorkbenchHttp", daemon=True)
    th.start()
    return srv, th
