# CAD_MCP 文档导航

本文档用于把仓库内分散的说明串起来，方便从"能跑通"到"能开发/能联调"。

> `.gitignore` 排除了 `scripts/`、`logs/`、构建产物（`bin/`、`obj/`、`.vs/`）和运行期数据
>（`cad_chat_desktop/sessions/`、`cad_mcp_server/user_skills/`）。
> 仓库根目录提供 Windows 一键脚本：`create_venv_env.bat` / `run_cad_mcp.bat` / `start_server.bat` / `start_gui.bat` / `start_all.bat`；
> 同时也保留 `python -m cad_mcp_server` / `python -m cad_chat_desktop` 的命令行启动方式（见下面第 0 节）。
> 验收请用 [manual_test_cases.md](manual_test_cases.md)，那里每条用例都能直接粘进聊天框。

## 0) 快速开始

- 快速启动（Windows）：[quickstart.md](quickstart.md)
- Windows 一键脚本（创建环境/启动联调）：[windows_bats.md](windows_bats.md)
- 根目录快速说明（入口）：[README.md](../README.md)
- 环境变量与配置总表（Server / Desktop / Plugin）：[env_reference.md](env_reference.md)
- 常见问题排障（端口/401/403/Mock/LLM）：[troubleshooting.md](troubleshooting.md)

## 1) 开发者手册（推荐从这里开始）

- 开发说明（从零搭建、调试建议、目录结构）：[developer_guide.md](developer_guide.md)
- 架构说明（概念 + 代码索引）：[开发.md](开发.md)

## 2) Python 环境

- venv/PowerShell/VSCode 调试建议：[python_env.md](python_env.md)
- conda（可选，解决权限与 pkgs 缓存问题）：[conda_env.md](conda_env.md)

## 3) AutoCAD 插件开发与联调

- AutoCAD 2014 插件构建、NETLOAD、Bundle、联调环境变量：[autocad2014_setup.md](autocad2014_setup.md)
- 插件工程目录（C#）：[cad_autocad_plugin](../cad_autocad_plugin)

## 3b) 中望CAD 与 FreeCAD

- 中望 2026 插件构建、`NETLOAD`、端口 56101、`capabilities.json` 口径：[zwcad_setup.md](zwcad_setup.md)
  构建用 `dotnet build`（或 Visual Studio 直接生成），产物只准有一份，放在 VS 默认目录
  `cad_zwcad_plugin\src\CadMcpPlugin\bin\Debug\`；多个输出目录是历史事故的成因，说明见
  [zwcad_setup.md](zwcad_setup.md) 第 3 节
- FreeCAD 工作台（HTTP 端口 56200，上报 33 条 CAD 能力；接上后 `tools/list` 可见 68 个 = 33 CAD + 35 计算类）：[freecad_setup.md](freecad_setup.md)
  注意 FreeCAD 加载的是 `Mod\` 目录里的那一份，仓库改完必须同步过去，
  [freecad_setup.md](freecad_setup.md) 第 1 节写了同步与校验的做法

## 4) 测试与验收

- **人工输入测试用例**（逐条可粘贴的话术 + 该看到什么，按平台分组）：
  [manual_test_cases.md](manual_test_cases.md)
  其中 skills（技能包）功能调用用例单独成章：**第 12 节**单轮（命中 / `@` 点名 / 导入包 / 自动匹配），
  **第 13 节**连续输入（同一会话逐轮发，测绑定掉不掉、参数接不接得住）
- 三平台端口与档位拓扑、覆盖率口径、换档前置检查：
  [platform_testing.md](platform_testing.md)

## 5) 对外集成（非桌面端）

`cad_mcp_server` 除了 MCP JSON-RPC `POST /mcp`，还提供 REST 调用、OpenAI tools schema 与 Skills API：
- [integration/external_agent_integration.md](integration/external_agent_integration.md)

## 6) 安全与边界

- localhost/token/导出白名单/日志脱敏：[security.md](security.md)

## 7) 参考（自动生成）

- MCP 工具参考（参数/示例）：[reference/tools.md](reference/tools.md)
- 代码索引（文件/函数/类型）：[reference/code_reference.md](reference/code_reference.md)

## 8) 版权与许可

- 许可协议（MIT）、AI 辅助生成标注、第三方组件与商标声明：
  见根目录 [README.md](../README.md) 的「版权与许可」一节，完整条款见 [LICENSE](../LICENSE)。
