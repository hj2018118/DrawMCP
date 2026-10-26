"""MCP 相关模块。"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx


# 与 cad_mcp_server.app.SUPPORTED_PROTOCOL_VERSIONS 保持一致的最新已发布修订号
PROTOCOL_VERSION = "2025-06-18"


@dataclass(slots=True)
class McpClientInfo:
    """MCP 相关类型封装。"""
    
    name: str = "cad-chat-desktop"
    version: str = "0.1.0"

class McpHttpClient:
    """MCP 相关类型封装。"""
    
    def __init__(self, endpoint_url: str, *, timeout_seconds: float = 30.0) -> None:
        """初始化对象。"""
        
        self.endpoint_url = endpoint_url
        self.timeout_seconds = timeout_seconds
        self._session_headers: dict[str, str] = {}
        token = (os.environ.get("MCP_AUTH_TOKEN") or "").strip()
        if token:
            self._session_headers["Authorization"] = f"Bearer {token}"
        self._protocol_version = PROTOCOL_VERSION
        self._client_info = McpClientInfo()
        # 丢号重连了几次：界面要能说一句「服务端重启过，已重连」，不许让用户自己猜
        self.reconnects = 0

    def _session_keys(self) -> list[str]:
        """当前带着的会话号字段名（服务端两种写法都见过）。"""

        return [k for k in self._session_headers if k.lower() in {"mcp-session-id", "mcp-session"}]

    def _post_rpc(self, payload: dict[str, Any]) -> dict[str, Any]:
        """一次 JSON-RPC 往返；状态码原样抬上来，不在这层判对错。"""

        headers = {"Content-Type": "application/json",
                   "MCP-Protocol-Version": self._protocol_version, **self._session_headers}
        with httpx.Client(timeout=self.timeout_seconds) as client:
            r = client.post(self.endpoint_url, headers=headers, json=payload)
            for k, v in r.headers.items():
                if k.lower() in {"mcp-session-id", "mcp-session"}:
                    self._session_headers[k] = v
            negotiated = r.headers.get("mcp-protocol-version")
            if negotiated:
                self._protocol_version = negotiated
            r.raise_for_status()
            obj = json.loads(r.content.decode("utf-8"))
        return obj if isinstance(obj, dict) else {"value": obj}

    def _call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """执行_call相关逻辑。"""

        req_id = str(uuid.uuid4())
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}, "_meta": self._meta()}
        try:
            obj = self._post_rpc(payload)
        except httpx.HTTPStatusError as e:
            # 服务端换过实例（重启、切档、换端口后面重起）之后，缓存的 mcp-session-id 就成了死号，
            # 而它只以一句裸 404 出现：不丢号重发，点多少次「刷新工具」都救不回来（真机 13:10 那次
            # 状态卡停在「检查到 88 个 · 会话已加载 0 个」，「问题」行还教用户点刚失败的那个按钮）。
            if int(getattr(e.response, "status_code", 0)) != 404 or not self._session_keys():
                raise
            for k in self._session_keys():
                self._session_headers.pop(k, None)
            self.reconnects += 1
            obj = self._post_rpc(payload)
        if "error" in obj:
            raise RuntimeError(obj["error"].get("message") or "MCP error")
        result = obj.get("result", obj)
        return result if isinstance(result, dict) else {"value": result}

    def _meta(self) -> dict[str, Any]:
        """执行_meta相关逻辑。"""
        
        return {
            "io.modelcontextprotocol/protocolVersion": self._protocol_version,
            "io.modelcontextprotocol/clientInfo": {"name": self._client_info.name, "version": self._client_info.version},
            "io.modelcontextprotocol/clientCapabilities": {"tools": {}},
        }

    def _base_url(self) -> str:
        """执行_base_url相关逻辑。"""
        
        s = str(self.endpoint_url or "").strip()
        if not s:
            return ""
        u = urlsplit(s)
        if not u.scheme or not u.netloc:
            return s
        return f"{u.scheme}://{u.netloc}"

    def _http_get(self, path: str) -> dict[str, Any]:
        """执行_http_get相关逻辑。"""
        
        base = self._base_url()
        url = f"{base}{path}"
        headers = {**self._session_headers}
        with httpx.Client(timeout=self.timeout_seconds) as client:
            r = client.get(url, headers=headers)
            for k, v in r.headers.items():
                lk = k.lower()
                if lk in {"mcp-session-id", "mcp-session"}:
                    self._session_headers[k] = v
            r.raise_for_status()
            obj = json.loads(r.content.decode("utf-8"))
        return obj if isinstance(obj, dict) else {"value": obj}

    def _http_post_json(self, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST 一段 JSON，返回 (状态码, 解析后的响应体)。

        400/409 这些不是异常：拒收原因就是响应体里的内容，raise_for_status 会把它丢掉，
        用户只能看到一句「导入失败」而不知道该改哪个字段。
        """

        base = self._base_url()
        url = f"{base}{path}"
        headers = {**self._session_headers}
        with httpx.Client(timeout=self.timeout_seconds) as client:
            r = client.post(url, headers=headers, json=body)
            for k, v in r.headers.items():
                lk = k.lower()
                if lk in {"mcp-session-id", "mcp-session"}:
                    self._session_headers[k] = v
            try:
                obj = json.loads(r.content.decode("utf-8"))
            except Exception:
                obj = {"raw": r.text[:400]}
        return int(r.status_code), obj if isinstance(obj, dict) else {"value": obj}

    def skills_import(self, *, filename: str, content: str, overwrite: bool = False) -> tuple[int, dict[str, Any]]:
        """导入一份技能文件；把状态码原样交回调用方去区分 200/400/403/409。"""

        return self._http_post_json(
            "/skills/import",
            {"filename": str(filename or ""), "content": str(content or ""), "overwrite": bool(overwrite)},
        )

    def skills_import_package(self, *, files: list[dict[str, str]] | None = None, zip_b64: str = "", overwrite: bool = False) -> tuple[int, dict[str, Any]]:
        """导入一个技能包（SKILL.md + workflow.json + 计算模块）；同样把状态码原样交回。

        目录走 files，zip 走 base64：服务端只认其中一种形态，两个都给会被拒。
        """

        body: dict[str, Any] = {"overwrite": bool(overwrite)}
        if str(zip_b64 or "").strip():
            body["zip"] = str(zip_b64)
        else:
            body["files"] = list(files or [])
        return self._http_post_json("/skills/import", body)

    def health(self) -> dict[str, Any]:
        """读 /health：桌面端要靠它知道服务端当前是哪一档计算信任。"""

        return self._http_get("/health")

    def capabilities_refresh(self) -> tuple[int, dict[str, Any]]:
        """让服务端回插件重取一次 capabilities，据此收窄 tools/list。

        服务端原本只在进程启动时取一次：插件比它晚起来、或插件重启过，这一档就永远过滤不上，
        而 /health 的 `hidden_tools: []` 看着完全像"后端全支持"。桌面端每切一档都会重读工具面，
        所以重取要挂在这条路上。状态码原样交回：取不到时服务端会保留上一次过滤，那不是失败到要停。
        """

        return self._http_post_json("/capabilities/refresh", {})

    def skills_compute_trust(self, enabled: bool) -> tuple[int, dict[str, Any]]:
        """人工切换「上传的技能包能否执行自带 Python」；状态码原样交回，4xx 的原因就是要给用户看的。"""

        return self._http_post_json("/skills/compute_trust", {"enabled": bool(enabled)})

    def skills_disable(self, skill_id: str) -> tuple[int, dict[str, Any]]:
        """停用技能包：不进列表、不参与匹配，文件保留。"""

        return self._http_post_json(f"/skills/{str(skill_id or '').strip()}/disable", {})

    def skills_enable(self, skill_id: str) -> tuple[int, dict[str, Any]]:
        """恢复一个已停用的技能包。"""

        return self._http_post_json(f"/skills/{str(skill_id or '').strip()}/enable", {})

    def skills_delete(self, skill_id: str) -> tuple[int, dict[str, Any]]:
        """卸载技能包：导入包把文件移走，内置包由服务端转成停用（它会回 mode=disabled）。"""

        sid = str(skill_id or "").strip()
        if not sid:
            raise RuntimeError("skill_id required")
        return self._http_delete(f"/skills/{sid}")

    def _http_delete(self, path: str) -> tuple[int, dict[str, Any]]:
        """DELETE 一次，返回 (状态码, 解析后的响应体)；4xx 不是异常，拒收原因就是给用户看的话。"""

        base = self._base_url()
        headers = {**self._session_headers}
        with httpx.Client(timeout=self.timeout_seconds) as client:
            r = client.delete(f"{base}{path}", headers=headers)
        try:
            obj = json.loads(r.content.decode("utf-8"))
        except Exception:
            obj = {"raw": r.text[:400]}
        return int(r.status_code), obj if isinstance(obj, dict) else {"value": obj}

    def skills_reload(self) -> dict[str, Any]:
        """执行_skills_reload相关逻辑。"""

        _code, obj = self._http_post_json("/skills/reload", {})
        return obj

    def initialize(self) -> dict[str, Any]:
        """执行initialize相关逻辑。"""
        
        result = self._call(
            "initialize",
            params={
                "protocolVersion": self._protocol_version,
                "capabilities": {"tools": {}},
                "clientInfo": {"name": self._client_info.name, "version": self._client_info.version},
            },
        )
        self._call("notifications/initialized", params={})
        return result

    def tools_list(self) -> list[dict[str, Any]]:
        """执行tools_list相关逻辑。"""
        
        result = self._call("tools/list", params={})
        tools = result.get("tools") if isinstance(result, dict) else result
        if not isinstance(tools, list):
            raise RuntimeError("Invalid tools/list response")
        return tools

    def tools_call(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """执行tools_call相关逻辑。"""
        
        result = self._call("tools/call", params={"name": tool_name, "arguments": arguments})
        return result if isinstance(result, dict) else {"value": result}

    def skills_list(self, *, include_disabled: bool = False) -> list[dict[str, Any]]:
        """技能列表；include_disabled=True 连已停用的一起取（技能页要能把它恢复回来）。

        默认只取可用的：关键词匹配、工具收窄与骨架清单都吃这个列表，
        停用的包混在里面等于只是界面打了个标记，模型照样会用它。
        """

        obj = self._http_get("/skills?all=1" if include_disabled else "/skills")
        skills = obj.get("skills") if isinstance(obj, dict) else None
        return skills if isinstance(skills, list) else []

    def skills_get(self, skill_id: str) -> dict[str, Any]:
        """执行skills_get相关逻辑。"""
        
        sid = str(skill_id or "").strip()
        if not sid:
            raise RuntimeError("skill_id required")
        return self._http_get(f"/skills/{sid}")

    def skills_compute(self, skill_id: str, inputs: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """跑技能自带的确定性计算模块；状态码原样交回，由调用方区分 200/400/404。"""

        sid = str(skill_id or "").strip()
        if not sid:
            raise RuntimeError("skill_id required")
        return self._http_post_json(f"/skills/{sid}/compute", {"inputs": inputs if isinstance(inputs, dict) else {}})
