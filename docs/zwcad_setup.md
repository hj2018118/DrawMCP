# 中望CAD（ZWCAD 2026）插件：构建、加载与联调

MCP Server 与 CAD 侧插件走本地 HTTP。中望与 FreeCAD 的区别是：中望跑的是 .NET 插件，
和 AutoCAD 插件同一套 REST 契约，MCP Server 侧不需要为它写任何分支代码。


## 1. 前置条件

- Windows 64 位；已装中望CAD 2026（或同代 R26 系列）
- 能编译 .NET Framework 4.7.2 的 MSBuild（Visual Studio 或 `dotnet msbuild`）
- 安装目录里要有这两个托管 DLL（缺任何一个都编不动）：
  - `ZwManaged.dll` —— ApplicationServices / Runtime / EditorInput / Windows / PlottingServices
  - `ZwDatabaseMgd.dll` —— DatabaseServices / Geometry / Colors / GraphicsInterface
  - 两者目标框架都是 `.NETFramework,Version=4.7`，所以插件按 **net472** 编


## 2. 指定 SDK 路径

工程用 MSBuild 属性 `ZWCADInstallDir` 找中望的托管 DLL，优先级：
`/p:ZWCADInstallDir=...` > 环境变量 `ZWCAD_DIR` > 工程内默认值（`%ProgramW6432%\ZWSOFT\ZWCAD 2026`）。

工程文件：[CadMcpPlugin.csproj](../cad_zwcad_plugin/src/CadMcpPlugin/CadMcpPlugin.csproj)

## 3. 构建

在 Visual Studio 里直接按 **Debug** 生成，或命令行：

```bat
"MSBuild.exe" ^
  cad_zwcad_plugin\src\CadMcpPlugin\CadMcpPlugin.csproj ^
  -t:Rebuild -p:Configuration=Debug -p:ZWCADInstallDir="<中望安装目录>"
```

（MSBuild 的路径随 VS 版本不同，用 `vswhere` 或直接在 Visual Studio 里按 Debug 生成更省事。）

产物 `CadMcpZwCadPlugin.dll` 落在 **VS 默认目录**
`cad_zwcad_plugin\src\CadMcpPlugin\bin\Debug\`。


## 4. 配置

`config.json` 与 DLL 放在**同一个目录**（插件按 DLL 所在目录找它），也就是 `bin\Debug\`：

```
cad_zwcad_plugin\src\CadMcpPlugin\bin\Debug\
  CadMcpZwCadPlugin.dll
  config.json          ← port 56101 / token / export_whitelist_dir / cjk_font_mode / view_refresh
  exports\             ← 导出与另存的白名单目录
```

- `port` 默认 **56101**。AutoCAD 插件占 56100、FreeCAD 工作台占 56200，
  三个端口分开，两个 CAD 才能同机开着不抢 `HttpListener`。完整端口表见
  [env_reference.md](env_reference.md) 第 4 节。
- `token` 留空表示不鉴权；联调建议与 MCP Server 的 `CAD_PLUGIN_TOKEN` 设成同一个值。
- `view_refresh`：写完实体后怎么让画面立刻变。`regen`（默认）= `Editor.Regen()` +
  `UpdateScreen()`；`screen` = 只 `UpdateScreen()`（大图省，但命令之外写入的实体不进显示列表）；
  `none` = 什么都不做，交给你自己按需要刷新。
- `capabilities.json`（可选）：真机验证过的工具名数组。
  - 有内容 → `/health` 带 `capabilities`，服务端据此收窄 `tools/list`
  - 缺文件或空数组 → `/health` **不带**这个字段，服务端按「不过滤」处理（当前状态）
  - 只写真机验过的名字。现在这个文件是**故意不存在**的：中望的工具面还没跑过真机，
    凭空写一份等于把猜测当成契约。等 [manual_test_cases.md](manual_test_cases.md) 在中望档跑完一轮，
    由失败用例的错误原文反推哪些是"这个 CAD 做不到"。

## 5. 加载中望插件

1. 启动中望CAD 2026（`<中望安装目录>\ZWCAD.exe`）
2. 命令行输入 `NETLOAD`，选中仓库里的
   `cad_zwcad_plugin\src\CadMcpPlugin\bin\Debug\CadMcpZwCadPlugin.dll`
3. 命令行输入 `CADMCP_TESTSTATUS` —— 出现状态卡片即说明插件与界面都通了
4. 浏览器或 curl 打开 `http://127.0.0.1:56101/health`，应回 `{"ok": true, ...}`

插件诊断日志：`%TEMP%\cad_mcp_plugin_zwcad.log`
（AutoCAD 那份是 `cad_mcp_plugin_autocad.log`，两边不再混写同一个文件）。

`bundle/CadMcpPlugin.bundle/PackageContents.xml` 是照 AutoCAD 的应用包格式写的，
中望是否认这套自动加载**未经验证**；上面的 `NETLOAD` 是本页唯一确认过的加载路径。

## 6. 起 MCP Server 与桌面端

一个 MCP 实例只连一个 CAD 侧端口，所以中望档要单起一个实例（默认 9102）：

```bat
set CAD_BRIDGE_MODE=http
set CAD_PLUGIN_BASE_URL=http://127.0.0.1:56101
set MCP_PORT=9102
python -u -m cad_mcp_server
```

桌面端：`python -m cad_chat_desktop`，在顶栏后端下拉里选 **中望CAD** 并点一次「刷新工具」。
对应的配置项是 `cad_chat_desktop/config.toml` 里的 `mcp_endpoint_profile = "zwcad"`、
`mcp_endpoint_zwcad_url`，见
[env_reference.md](env_reference.md) 第 2 节。

## 7. 三平台测试

仓库根目录提供 Windows 一键启动脚本用于联调（`create_venv_env.bat` / `run_cad_mcp.bat` / `start_server.bat` 等）；
中望档的验收路径是逐条粘贴 [manual_test_cases.md](manual_test_cases.md)：

1. 先跑 T01，确认插件真加载、HTTP 真通；
2. 按档跑一轮，**中望不做 CAD-only 预排除**（它行不行正是被测对象）；
3. 逐条读失败用例的**错误原文**，把"这个 CAD 做不到"与"话术/时序问题"分开；
4. 只有第 3 步定性为"做不到"的那批才写进 `capabilities.json`（第 4 节）。

覆盖率的分母取这一档 `tools/list` 的实时值，口径见
[platform_testing.md](platform_testing.md) 第 4 节；
`results_pm_zwcad\coverage.txt` 那类产物是本地自动套件独有的，仓库内不需要它也能判。
