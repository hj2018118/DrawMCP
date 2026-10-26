# 环境变量与配置参考（Server / Desktop / Plugin）

本文档环境变量/配置项总表，用于联调与排障。

## 1) MCP Server（cad\_mcp\_server）

代码入口：[settings.py](../cad_mcp_server/settings.py)

| 变量                               | 默认值                                      | 作用                                     | 备注                                                                                                                                                                           |
| -------------------------------- | ---------------------------------------- | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `MCP_HOST`                       | `127.0.0.1`                              | MCP Server 监听地址                        | 本地联调建议保持 `127.0.0.1`                                                                                                                                                         |
| `MCP_PORT`                       | `9100`                                   | MCP Server 端口                          | 同时兼容 `PORT`                                                                                                                                                                  |
| `PORT`                           | 无                                        | 端口兼容项                                  | 与 `MCP_PORT` 二选一                                                                                                                                                             |
| `MCP_PATH`                       | `/mcp`                                   | MCP JSON-RPC 路径                        | 仍保留 `/mcp` 兼容别名路由                                                                                                                                                            |
| `CAD_BRIDGE_MODE`                | `http`                                   | CAD Bridge 模式                          | `mock`：不连 CAD；`http`：连插件。。。默认是 http。。，不设这个变量就是奔着插件端口去                                                                                                                        |
| `CAD_PLUGIN_BASE_URL`            | `http://127.0.0.1:56100`                 | 插件 base url                            | 仅 `CAD_BRIDGE_MODE=http` 时生效                                                                                                                                                 |
| `CAD_PLUGIN_TOKEN`               | 空                                        | 插件 Bearer token                        |   严禁写入仓库/日志                                                                                                                                                                  |
| `MCP_AUTH_TOKEN`                 | 空                                        | MCP 服务端入站鉴权 token                      | 空=不鉴权（默认）；设了以后 `/mcp`、`/tools`、`/skills`、`/openai` 都要带 `Authorization: Bearer`                                                                                               |
| `CAD_SKILLS_DIR`                 | `cad_mcp_server/skill_manifests`         | skills manifest 目录                     | 便于外部覆盖自定义技能包                                                                                                                                                                 |
| `CAD_USER_SKILLS_DIR`            | `cad_mcp_server/user_skills`             | 导入技能与插件状态所在的的的可写的的根                    | 必须与内置根不同，否则导入被拒（内置根只读）                                                                                                                                                       |
| `CAD_SKILL_UPLOAD_ENABLED`       | 关                                        | 是否允许 `POST /skills/import`（单文件与整包同一道闸） | 导入正文会进模型系统提示词，默认关；开前先设 `MCP_AUTH_TOKEN`                                                                                                                                      |
| `CAD_SKILL_STATE_PATH`           | `<CAD_USER_SKILLS_DIR>/skill_state.json` | 技能包停用名单存哪                              | 没显式设时时时跟着用户技能根现算时时，所以换目录/自测用临时根都不会串；门 A13 锁这条                                                                                                                                |
| `CAD_SKILL_COMPUTE_USER_ENABLED` | 关                                        | 是否执行行行导入包行行自带的 `.py` 计算模块              | 这是代码执行面；开了以后每次返回带 `compute_trust="user_enabled_switch"`。内置包不受这个开关影响。。。注意：道路横断面已迁成上传包，不开这道开关它的几何就退回模型手算坐标。。。不想碰环境变量也可以在桌面端「技能」页勾选：写进 `skill_state.json`，重启后仍然认；但环境变量一旦设过就以它为准 |

推荐联调（真实 CAD）：

```powershell
$env:CAD_BRIDGE_MODE="http"
$env:CAD_PLUGIN_BASE_URL="http://127.0.0.1:56100"
$env:CAD_PLUGIN_TOKEN="<你的token>"
python -m cad_mcp_server
```

推荐自测（不依赖 CAD）：

```powershell
$env:CAD_BRIDGE_MODE="mock"
python -m cad_mcp_server
```

## 2) Desktop（cad\_chat\_desktop）

读取位置：[config.py](../cad_chat_desktop/config.py)

| 项                      | 默认值                         | 作用                                    | 备注                             |
| ---------------------- | --------------------------- | ------------------------------------- | ------------------------------ |
| `MCP_ENDPOINT_URL`     | `http://127.0.0.1:9100/mcp` | GUI 连接的 MCP endpoint                  | 覆盖 config.toml；；；只改端点，不改档位标签；； |
| `CAD_MCP_ENDPOINT_URL` | 无                           | `MCP_ENDPOINT_URL` 兼容项                | 二选一                            |
| `MCP_ENDPOINT_PROFILE` | 无                           | 点名当前后端档位（`autocad`/`zwcad`/`freecad`） | 盖过 config.toml；测试 bat 用它选平台    |
| `CAD_PLATFORM_PROFILE` | 无                           | `MCP_ENDPOINT_PROFILE` 兼容项            | 二选一                            |

<br />

桌面端其余参数来自配置文件：

关键字段（配置文件内）：

## 3) AutoCAD 插件（cad\_autocad\_plugin）

插件不读环境变量，读 DLL 同目录下的 `config.json`：

| 字段                     | 默认值        | 作用                    | 备注                                  |
| ---------------------- | ---------- | --------------------- | ----------------------------------- |
| `token`                | 空          | 插件鉴权 token            | 空表示不鉴权；建议生产联调设置 token               |
| `port`                 | `56100`    | 插件监听端口                | 仅监听 `127.0.0.1`                     |
| `export_whitelist_dir` | 空 =   不限   | 导出/另存白名单目录            | 影响 `export_pdf`、`save_as` 等有文件输出的接口 |
| `cjk_font_mode`        | `auto`     | 中文字体走 TrueType 还是 SHX | `auto`/`ttf`/`shx`                  |

<br />

## 3b) 中望插件（cad\_zwcad\_plugin）

与 AutoCAD 插件共用同一套 `config.json` / `capabilities.json` 规则（见 §3），差别只在默认端口
和 DLL 目录：产物在 `cad_zwcad_plugin\src\CadMcpPlugin\bin\Debug\`（VS 默认输出目录，
插件从   DLL 自己所在目录  读 `config.json`），`port` 默认 `56101`。
每个平台只准存在一份 DLL，多余的一律删掉（`dir /s /b cad_zwcad_plugin\src\CadMcpPlugin\*.dll`
只该命中 `bin\Debug\`）；维护者本地有一份 `check_plugin_outputs.py` 做同样的体检，
它属于未发布的 `scripts/` 套件，不在本仓库里。

工程引用的托管程序集只有两个，且必须是 2026 版实际存在的那两个：

它们在安装目录里目标框架是 .NETFramework 4.7，所以插件按 `net472` 编译。
旧文档写过的 `ZwMgd` / `ZwDbMgd` / `ZwCoreMgd` / `ZwWindows` 在 2026 版安装目录里并不存在，
照那份配置编译只会得到「找不到引用」。插件诊断日志：
`%TEMP%\cad_mcp_plugin_zwcad.log`（AutoCAD 那份是 `cad_mcp_plugin_autocad.log`，两边不再混写）。

## 4) 端口建议（避免冲突）

| 组件                    |  默认端口 | 可改方式                                                                 |
| --------------------- | ----: | -------------------------------------------------------------------- |
| MCP Server（AutoCAD 档） |  9100 | `MCP_PORT`                                                           |
| MCP Server（FreeCAD 档） |  9101 | `MCP_PORT`                                                           |
| MCP Server（中望档）       |  9102 | `MCP_PORT`                                                           |
| AutoCAD 插件            | 56100 | `cad_autocad_plugin\src\CadMcpPlugin\bin\Debug\config.json` 的 `port` |
| 中望插件                  | 56101 | `cad_zwcad_plugin\src\CadMcpPlugin\bin\Debug\config.json` 的 `port`   |
| FreeCAD 工作台           | 56200 | `CAD_FREECAD_HTTP_PORT`                                              |
| LLM（LM Studio）        |  1234 | LM Studio 内设置，或改 `llm_base_url`                                      |

一个 MCP 实例只连一个 CAD 侧端口（`CAD_PLUGIN_BASE_URL`），所以三平台并行 = 起三个实例
（9100 / 9101 / 9102），桌面端用档位选实例。
