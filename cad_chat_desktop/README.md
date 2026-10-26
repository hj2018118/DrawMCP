# cad_chat_desktop

桌面端 Chat GUI（PySide6），用于把本地/外部大模型与 `cad_mcp_server` 连接起来，进行“对话 + 工具调用”的 CAD 操作与验收。

## 1) 依赖与安装

本项目统一依赖在仓库根目录的 [requirements.txt](../requirements.txt)。

建议把虚拟环境放到仓库外（便于保持仓库干净、准备上传 GitHub），例如：

```powershell
py -3.12 -m venv ..\_env\.venv312
..\_env\.venv312\Scripts\python -m pip install -r ..\requirements.txt
```

更多 Python 环境说明见：
- [python_env.md](../docs/python_env.md)
- [conda_env.md](../docs/conda_env.md)

## 2) 启动

先启动后端（MCP Server）：
- [cad_mcp_server](../cad_mcp_server)
- [quickstart.md](../docs/quickstart.md)

然后启动桌面端：

```powershell
python -m cad_chat_desktop
```

也可用仓库根目录一键脚本启动：
- `start_gui.bat`（只启动 GUI）
- `start_all.bat mock`（启动 mock server + GUI）
- `run_cad_mcp.bat`（启动三平台三实例 + GUI）

默认连接：
- MCP：`http://127.0.0.1:9100/mcp`
- LLM（OpenAI 兼容）：`http://127.0.0.1:1234/v1`（LM Studio）

## 3) 配置

桌面端配置的默认值在：
- [config.default.toml](config.default.toml)

GUI “设置” 保存的用户配置在：
- `cad_chat_desktop/config.toml`（已在仓库根目录 `.gitignore` 排除，不上传）

环境变量与配置项的完整口径见：
- [env_reference.md](../docs/env_reference.md) 的「2) Desktop（cad_chat_desktop）」一节

## 4) 验收用例

逐条可直接粘贴到聊天框的人工用例见：
- [manual_test_cases.md](../docs/manual_test_cases.md)

