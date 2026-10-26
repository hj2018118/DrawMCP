## Conda 环境（推荐：仓库外隔离）

建议把 conda env 与 pkgs 缓存放到仓库外的可写目录，避免权限/磁盘策略问题，同时保证仓库目录保持干净（便于上传 GitHub）。

推荐目录结构（示例）：

- 仓库根：只放源码与文档（克隆下来的那一份）
- `../_env/`：本地调试环境（放在仓库外，不上传 GitHub）
  - `../_env/conda_envs/`
  - `../_env/conda_pkgs/`

### 1) 创建环境（Python 版本）

在仓库根目录下执行（示例以 Python 3.12 为例）：

```powershell
$env:CONDA_ENVS_PATH  = (Resolve-Path "..\\_env\\conda_envs").Path
$env:CONDA_PKGS_DIRS  = (Resolve-Path "..\\_env\\conda_pkgs").Path
conda create -y -p "$env:CONDA_ENVS_PATH\\cad_mcp_py312" --override-channels -c conda-forge --solver classic python=3.12 pyside6
```

如果你要 Python 3.13：

```powershell
conda create -y -p "$env:CONDA_ENVS_PATH\\cad_mcp_py313" --override-channels -c conda-forge --solver classic python=3.13 pyside6
```

### 2) 安装依赖（不需要 conda activate）

```powershell
conda run -p "$env:CONDA_ENVS_PATH\\cad_mcp_py312" python -m pip install -r .\\requirements.txt
```

### 3) 运行

```powershell
conda run -p "$env:CONDA_ENVS_PATH\\cad_mcp_py312" python -m cad_mcp_server
conda run -p "$env:CONDA_ENVS_PATH\\cad_mcp_py312" python -m cad_chat_desktop
```

### 4) 如果 conda 源过旧（常见）

如果你看到 `PackagesNotFoundError: python=3.12` 或 `python=3.13`，说明当前 conda channel snapshot 不包含新版本 Python。

处理方式（二选一）：
- 使用系统 Python 3.13 + `pip install -r requirements.txt`（不走 conda 解算 Python 版本）
- 换用更新的 conda 发行版/镜像（例如 Miniforge/conda-forge 镜像源），再创建 py312/py313 环境

### 5) 关于 solver 报错

如果你看到类似 `non-default solver backend (libmamba) ... not recognized`，说明当前 conda 的 libmamba solver 组件不可用或被限制加载。解决方式：
- 在命令中显式加 `--solver classic`（本文件示例已包含）

### 6) CondaVerificationError（包缓存损坏）

如果你遇到：
`CondaVerificationError: The package for qt6-main ... appears to be corrupted`

通常是下载/解压中断导致 `.conda_pkgs` 缓存里出现了半成品。处理方式：

1. 删除损坏包（目录 + .conda 文件）

```powershell
Remove-Item -Recurse -Force (Join-Path $env:CONDA_PKGS_DIRS "qt6-main-6.11.2-pl5321hfcac499_0")
Remove-Item -Force (Join-Path $env:CONDA_PKGS_DIRS "qt6-main-6.11.2-pl5321hfcac499_0.conda")
```

2. 重新执行 `conda create ...` 让 conda 自动重新下载该包
