"""计算类 MCP 工具：把"算数"这件事从语言模型手里拿走。

与 `tools/cad/` 的区别就一条：这里的工具**不碰 CAD、不发请求、不读图纸**，只对调用方
给来的数字做确定性计算。放在独立目录是为了让"这是通用计算、不是 CAD 操作"这件事
在目录结构上一眼可见，也方便后面往这里加向量/统计/单位换算一类的纯计算工具。
"""

from __future__ import annotations

from cad_mcp_server.tools.compute import calc  # noqa: F401  (re-export，注册入口用)
