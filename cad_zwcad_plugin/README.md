## 中望CAD（ZWCAD）.NET 插件（CadMcpZwCadPlugin）

本目录包含可用的中望CAD（ZWCAD）.NET 插件（C# / .NET Framework 4.7.2 / x64）。插件在 CAD 内启动本地 HTTP API（仅监听 `127.0.0.1`），供 `cad_mcp_server` 以 http bridge 方式调用（MCP 服务端无需改动，直接复用）。

中望CAD 构建/加载/联调说明见：
- [zwcad_setup.md](../docs/zwcad_setup.md)

## 目录结构

- `src/CadMcpPlugin/`：插件源码与工程文件（`CadMcpPlugin.csproj`）
- `config.example.json`：插件配置示例（复制为 `config.json` 放到 DLL 同目录）
- `bundle/CadMcpPlugin.bundle/`：bundle 自启动模板（ApplicationPlugins）

## 插件配置（config.json）

把 [config.example.json](config.example.json) 复制为 `config.json`（与 `CadMcpZwCadPlugin.dll` 同目录），主要字段：
- `token`：Bearer token（空表示不鉴权；建议联调时设置）
- `port`：监听端口（默认 56101）
- `export_whitelist_dir`：导出/另存白名单目录

## HTTP API（概览）

diagnostics：
- `GET /health`
- `GET /documents`

query / measure：
- `GET /drawing/info`
- `GET /entities`
- `POST /entities/get`
- `POST /selection/window`
- `POST /measure/distance`
- `POST /measure/entity`

documents / layouts：
- `GET /documents/active`
- `POST /documents/activate`
- `POST /documents/new`
- `POST /documents/save`
- `POST /documents/save_as`
- `POST /documents/close`
- `GET /layouts`
- `POST /layouts/current`

batch / undo：
- `POST /batch`
- `POST /edit/undo`
- `POST /edit/redo`

draw / edit / export（历史已有）：
- `POST /geometry/draw`
- `POST /view/zoom`
- `POST /export/pdf`
- `POST /entities/op`
- `POST /layers`、`POST /layers/current`
- `GET /blocks`、`POST /blocks/insert`
- `POST /hatch`、`POST /edit/fillet`、`POST /edit/chamfer`
