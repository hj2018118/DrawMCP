"""模块功能封装。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class Settings:
    """类型封装。"""
    
    host: str = "127.0.0.1"
    port: int = 9100
    mcp_path: str = "/mcp"
    bridge_mode: str = "http"
    plugin_base_url: str = "http://127.0.0.1:56100"
    plugin_token: str = ""
    skills_dir: str = ""
    mcp_auth_token: str = ""
    # 导入的技能写在这，与内置根同级但另起一个目录：升级/覆盖内置包绝不会被碰到
    user_skills_dir: str = ""
    # 默认关：本服务默认无鉴权，而导入正文会被原样注入模型的系统提示词，
    # 开着的默认值等于给任意本机进程一个写盘 + 提示词注入面
    skill_upload_enabled: bool = False
    # 技能包按插件管理后的状态文件：只存「哪些 id 被停用」。刻意不在这一步算死路径，
    # 它必须跟着 user_skills_dir 的当前值走——自检门把用户根换到临时目录时，状态也得落到临时目录里。
    skill_state_path_override: str = ""
    # 默认关：导入包自带的 .py 计算模块属于代码执行面，比「正文进提示词」高一个权限量级
    skill_compute_user_enabled: bool = False
    # 环境变量到底设过没有：设过就以部署意图为准，没设过才让桌面端那道人工开关（状态文件）说话
    skill_compute_user_env_set: bool = False

    def skill_state_path(self) -> str:
        """技能插件状态文件落在哪：显式设了 CAD_SKILL_STATE_PATH 就用它，否则跟着用户技能根。"""

        ov = str(self.skill_state_path_override or "").strip()
        if ov:
            return ov
        root = str(self.user_skills_dir or "").strip()
        return str((Path(root) / "skill_state.json").resolve()) if root else ""

    @classmethod
    def from_env(cls) -> "Settings":
        """执行from_env相关逻辑。"""
        
        port = int(os.environ.get("MCP_PORT") or os.environ.get("PORT") or "9100")
        base = Path(__file__).resolve().parent
        default_skills_dir = str((base / "skill_manifests").resolve())
        default_user_dir = str((base / "user_skills").resolve())
        return cls(
            host=os.environ.get("MCP_HOST", "127.0.0.1"),
            port=port,
            mcp_path=os.environ.get("MCP_PATH", "/mcp"),
            bridge_mode=os.environ.get("CAD_BRIDGE_MODE", "http"),
            plugin_base_url=os.environ.get("CAD_PLUGIN_BASE_URL", "http://127.0.0.1:56100"),
            plugin_token=os.environ.get("CAD_PLUGIN_TOKEN", ""),
            skills_dir=os.environ.get("CAD_SKILLS_DIR", default_skills_dir),
            mcp_auth_token=os.environ.get("MCP_AUTH_TOKEN", ""),
            user_skills_dir=os.environ.get("CAD_USER_SKILLS_DIR", default_user_dir),
            skill_upload_enabled=_flag(os.environ.get("CAD_SKILL_UPLOAD_ENABLED")),
            skill_state_path_override=os.environ.get("CAD_SKILL_STATE_PATH", ""),
            skill_compute_user_enabled=_flag(os.environ.get("CAD_SKILL_COMPUTE_USER_ENABLED")),
            skill_compute_user_env_set=str(os.environ.get("CAD_SKILL_COMPUTE_USER_ENABLED") or "").strip() != "",
        )


def _flag(v: Any) -> bool:
    return str(v or "").strip().lower() in ("1", "true", "yes", "on")


settings = Settings.from_env()
