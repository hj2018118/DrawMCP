# cad_mcp_server

MCP Server（HTTP + JSON-RPC 2.0），把 CAD 侧能力封装成 MCP 工具，供桌面端或外部 Agent 调用。

核心特性：
- MCP JSON-RPC 入口：`POST /mcp`
- CAD Bridge：`http`（连接 CAD 插件）与 `mock`（不依赖 CAD，自测）
- 对外集成接口：REST / OpenAI tools schema / Skills API（用于非桌面端集成）

## 1) 启动

建议从仓库根目录按 [quickstart.md](../docs/quickstart.md) 先跑通环境与依赖安装。

也可以使用仓库根目录一键脚本：
- `start_server.bat mock|autocad|freecad|zwcad`
- `run_cad_mcp.bat`（三实例）

### 1.1 连接真实 CAD 插件（http bridge）

```powershell
$env:CAD_BRIDGE_MODE="http"
$env:CAD_PLUGIN_BASE_URL="http://127.0.0.1:56100"
$env:CAD_PLUGIN_TOKEN="<你的token>"
python -m cad_mcp_server
```

### 1.2 不依赖 CAD 的自测（mock bridge）

```powershell
$env:CAD_BRIDGE_MODE="mock"
python -m cad_mcp_server
```

默认监听：`http://127.0.0.1:9100/mcp`（可通过 `MCP_HOST` / `MCP_PORT` 调整）

## 2) 配置与环境变量

所有真实生效的环境变量/默认值/读取位置汇总在：
- [env_reference.md](../docs/env_reference.md) 的「1) MCP Server（cad_mcp_server）」一节

安全与边界（localhost / token / 导出白名单 / 日志脱敏）见：
- [security.md](../docs/security.md)

## 3) 工具与技能

- MCP 工具参数参考：[reference/tools.md](../docs/reference/tools.md)
- Skills manifest（内置技能包与工作流）：[skill_manifests](skill_manifests)

## 4) 对外集成

用于外部 Agent 或非桌面端集成的 REST / OpenAI / Skills 入口说明见：
- [external_agent_integration.md](../docs/integration/external_agent_integration.md)

