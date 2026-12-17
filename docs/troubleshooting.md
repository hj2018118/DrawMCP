# 常见问题排障（Troubleshooting）

## 1) 基础检查顺序（推荐）

1. MCP Server 是否可达：`GET http://127.0.0.1:9100/health`
2. bridge 模式是否正确：`bridge_mode` 必须与预期一致（`mock` 或 `http`）
3. 工具列表是否正常：桌面端点“刷新工具”，或 `POST /mcp` 调用 `tools/list`
4. CAD 插件是否正常：`cad.ping`（底层调用插件 `GET /health`）
5. LLM 是否正常：桌面端“检查状态”会请求 `GET {llm_base_url}/models`

## 2) GUI 无法启动 / PySide6 安装失败

- 现象：`ModuleNotFoundError: PySide6`
  - 处理：优先使用 Python 3.12，新建 venv 后重新安装：
    - `python -m venv .venv`
    - `.\.venv\Scripts\python -m pip install -r requirements.txt`
- 现象：PowerShell 无法执行 Activate.ps1
  - 处理：不需要激活 venv，直接用 venv 的 python 运行；或设置执行策略（见 [python_env.md](python_env.md)）。

## 3) “刷新工具”失败 / MCP 不可用

- 现象：桌面端日志提示 tools refresh failed
  - 处理：
    - 确认 MCP endpoint：桌面端配置项 `mcp_endpoint_url` 或环境变量 `MCP_ENDPOINT_URL`
    - 直接访问 `GET http://127.0.0.1:9100/health` 验证 server 是否启动
    - 检查端口是否冲突（9100），必要时设置 `MCP_PORT`

## 4) CAD 显示“成功”但 AutoCAD 没有图形

- 最常见原因：运行在 Mock 模式
  - 处理：`GET /health` 看 `bridge_mode`，应为 `http`
  - 同时检查环境变量：`CAD_BRIDGE_MODE=http`
- 视图原因：图形在视野外
  - 处理：调用 `cad.zoom_extents`

## 5) CAD 插件鉴权失败（401 unauthorized）

- 现象：`cad.ping` 返回 `ok=false`，data 里包含 401/unauthorized
  - 处理：
    - 插件侧：检查 `cad_autocad_plugin/config.json` 的 `token`
    - 服务端：检查环境变量 `CAD_PLUGIN_TOKEN` 与插件 token 完全一致
    - 插件 token 为空时默认不鉴权（建议联调时设置）

## 6) 导出/另存失败（403 path not allowed）

- 现象：`cad.export_pdf` 或 `cad.save_document_as` 返回 `path not allowed`
  - 处理：
    - 插件侧 `config.json` 中设置 `export_whitelist_dir`
    - 输出路径必须位于该目录下
    - 桌面端确认卡只对三类操作弹：保存文件、另存文件、关闭图纸；其余（删实体、批量、undo/redo、圆角/倒角、导出）不弹，只有目标文件已存在会被覆盖时才弹（点了"否"会中止本次操作）

## 7) 端口冲突（9100/56100/1234）

- 现象：启动报端口占用
  - MCP Server：改 `MCP_PORT`
  - 插件：改 `cad_autocad_plugin/config.json` 的 `port`
  - LLM：改 LM Studio 内端口，或改桌面端 `llm_base_url`

## 8) LLM 不可用（/models 失败）

- 现象：桌面端“检查状态”提示 LLM 不可用
  - 处理：
    - 确认 `llm_base_url` 指向 OpenAI 兼容接口（必须能 `GET /models`）
    - 如需要鉴权，确认 `llm_api_key` 正确（桌面端会用 Bearer 发送）
    - 模型不支持工具调用时：对话可用但 tool calling 不稳定，建议换支持 function/tools 的模型

## 9) 启动就报"连不上插件 / cad.ping 不可用"

- 原因：`CAD_BRIDGE_MODE` 的默认值是 `http`（不是 `mock`），不设变量就会去连 `127.0.0.1:56100` 的插件
  - 自测不接 CAD：`$env:CAD_BRIDGE_MODE="mock"`
  - 接插件：确认插件已在 CAD 里 `NETLOAD` 并监听，`GET http://127.0.0.1:56100/health` 能通
- 插件 token 陷阱：插件 `config.json` 的 token 是鉴权唯一事实来源，启动器（DrawMCP.vbs）启动时把它同步给服务端 `CAD_PLUGIN_TOKEN`，两边永远一致。旧版安装器曾把示例的 `change-me` 写进 config.json 而服务端默认空 token 不发 Bearer → 401；现在启动器会带上插件配置里的 token，空=不鉴权

## 10) 设置改了不生效 / 重启后回到默认

- 旧版本会写出非法 TOML（Windows 路径里的 `\` 没转义），读回来解析失败又静默回退默认值，表现就是"保存了但没生效"
- 现在的行为：写出的是合法 TOML；解析失败会在日志里报 `配置文件解析失败: <路径>`
- 如果你还遇到"回到默认"：说明 `cad_chat_desktop/config.toml` 是旧版本写坏的，删掉它重新保存一次
- 另外注意：`temperature=0`、`历史条数=0`、`API Key 留空` 现在都会被如实保存（旧版本会把它们当成"没填"改回默认）

## 11) 桌面端技能列表少一条 / 工作流点了没反应

- 技能少于 5 条：看服务端日志有没有 `skill manifest 解析失败` 或 `skill xxx 引用了不存在的工具`
- 点"运行工作流"没反应：日志里会写 `技能列表为空：先点"刷新技能"`
- 工作流跑出错步骤：现在的摘要会写"执行 N 步，跳过 M 步"，别把有跳过的结果当全成功

## 12) 界面卡住 / 关不掉 / 状态栏显示假绿

- 服务没起时点"刷新工具"：不再冻结界面，状态栏显示"连接中…"，失败后显示"连接失败"并清空工具列表（旧版本会整个窗口无响应约 30 秒）
- 有任务在跑时关窗口：会弹一次确认，选"是"才退出并回收线程（旧版本关完进程还在）
- 状态栏 `MCP:OK CAD:OK` 但其实是旧的：健康检查失败时会清空上一次结果并显示"检查失败"，不再沿用假绿
- 模型反复调工具停不下来：现在有 `max_iters=25 / max_tool_calls=60` 上限，会回一句"达到最大…已停止"，这句不会被写进上下文

