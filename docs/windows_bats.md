# Windows 一键脚本（BAT）使用说明

本仓库根目录提供一组 `*.bat`，用于在 Windows 上“一键创建 venv + 一键启动联调”。它们只负责启动 Python 进程，不会代你启动 CAD，也不会修改仓库内的配置文件。

## 0) 脚本清单

- `create_venv_env.bat`：创建 venv 并安装依赖
- `start_server.bat`：启动单个 `cad_mcp_server`
- `start_gui.bat`：启动 `cad_chat_desktop`
- `start_all.bat`：启动单个 server + GUI（会开两个窗口）
- `run_cad_mcp.bat`：启动三实例（AutoCAD/FreeCAD/中望）+ GUI（会开 4 个窗口）
- `_bat_common.bat`：公共变量（其他脚本会 `call` 它）

## 1) 一键创建环境

在仓库根目录运行：

```powershell
.\create_venv_env.bat
```

默认 venv 位置：仓库外 `..\_env\.venv312`。

如需自定义 venv 目录，可在运行前设置环境变量 `CAD_VENV_DIR`：

```powershell
$env:CAD_VENV_DIR = "<你的环境目录>\\.venv"
.\create_venv_env.bat
```

## 2) 一键启动（推荐）

### 2.1 mock 自测（不依赖 CAD）

```powershell
.\start_all.bat mock
```

或只起服务端：

```powershell
.\start_server.bat mock
```

### 2.2 联调真实 CAD（打开 CAD 并加载插件）

只起某一档的服务端（示例：AutoCAD）：

```powershell
.\start_server.bat autocad
```

三平台并行（分别起 9100/9101/9102 三个 MCP 实例）并启动 GUI：

```powershell
.\run_cad_mcp.bat
```

注意：
- `run_cad_mcp.bat` 只负责启动服务与 GUI，不会启动 CAD。
- 桌面端切换 CAD 平台：在 GUI 顶栏后端下拉切档后，点一次「刷新工具」。

## 3) Token 传递

如果 CAD 插件侧启用了 token，需要在启动前把同一个 token 放到环境变量 `CAD_PLUGIN_TOKEN`：

```powershell
$env:CAD_PLUGIN_TOKEN = "<你的token>"
.\start_server.bat autocad
```

脚本不会把 token 写入任何文件；建议不要在命令行历史或脚本文件里硬编码 token。

## 4) 参数参考

- `start_server.bat <mode> [mcp_port]`
  - `<mode>`：`mock` / `autocad` / `freecad` / `zwcad`
  - `[mcp_port]`：可选，覆盖默认 MCP 端口（`mock=9100`、`autocad=9100`、`freecad=9101`、`zwcad=9102`）
- `start_all.bat <mode> [mcp_port]`：同上
- `run_cad_mcp.bat [--mock] [--no-gui] [--only autocad|freecad|zwcad]`

