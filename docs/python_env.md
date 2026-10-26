## Python 环境说明（调试/运行）

### 1) 结论：建议 Python 3.12 或 3.13

本项目桌面 GUI 使用 PySide6，建议使用 Python 3.12 或 3.13（取决于你本机与镜像源能否安装到 PySide6 的对应 wheel）。

### 2) 建议把虚拟环境放到仓库外

推荐目录结构（示例）：

- 仓库根：只放源码与文档（克隆下来的那一份）
- `../_env/`：本地调试环境（放在仓库外，仓库目录保持干净）
  - `../_env/.venv312/` 或 `../_env/.venv313/`

后续运行时，始终使用 `../_env/.venvXXX/Scripts/python` 来启动模块即可。

### 3) 不要依赖 venv “激活”

如果你遇到 PowerShell 执行策略导致 `Activate.ps1` 无法执行，可以完全不激活 venv，直接用 venv 里的 python（示例以 `.venv312` 为例）：

```powershell
..\_env\.venv312\Scripts\python -m pip install -r .\requirements.txt
..\_env\.venv312\Scripts\python -m cad_mcp_server
..\_env\.venv312\Scripts\python -m cad_chat_desktop
```

### 4) 创建 venv（放到仓库外）

在仓库根目录下执行：

```powershell
py -3.12 -m venv ..\_env\.venv312
..\_env\.venv312\Scripts\python -m pip install -r .\requirements.txt
```

如果你要用 Python 3.13：

```powershell
py -3.13 -m venv ..\_env\.venv313
..\_env\.venv313\Scripts\python -m pip install -r .\requirements.txt
```

### 5) VS Code 调试设置要点

- 选择解释器：指向 `..\_env\.venv312\Scripts\python.exe`（或 `.venv313`）
- 调试 MCP Server：使用 module `cad_mcp_server`
- 调试 GUI：使用 module `cad_chat_desktop`

### 6) PowerShell 执行策略（可选）

如果你希望能使用 `Activate.ps1`：

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```
