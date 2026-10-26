## AutoCAD 2014 开发与联调（64-bit）

### 1) 插件工程位置

- C# 项目：`cad_autocad_plugin/src/CadMcpPlugin/CadMcpPlugin.csproj`
- 配置示例：`cad_autocad_plugin/config.example.json`

### 2) 准备 AutoCAD 2014 .NET 引用

项目通过 MSBuild 属性 `AutoCADInstallDir` 或环境变量 `AUTOCAD2014_DIR` 引用 AutoCAD 2014 托管程序集：
- `AcCoreMgd.dll`
- `AcDbMgd.dll`
- `AcMgd.dll`

做法（二选一）：
- 设置环境变量：`AUTOCAD2014_DIR=<你的 AutoCAD 2014 安装目录>`
- 或在 VS/MSBuild 中设置属性：`/p:AutoCADInstallDir=<安装目录>`

### 3) 生成插件 DLL

在 Visual Studio 里按 **Debug** 生成即可，产物固定在 VS 默认目录（平台 x64，net45）：

```
cad_autocad_plugin\src\CadMcpPlugin\bin\Debug\CadMcpPlugin.dll
```

> 别用 `-p:OutputPath=` 往 `AcDeploy\`、`GateBuild\` 这类自造目录另拷一份。
> `bin\Debug` 被正在运行的 AutoCAD 锁住时，正确做法是**关掉 AutoCAD 再生成**，
> 而不是换个目录重编——后者会让仓库里同时存在多份同名 DLL，NETLOAD 一旦选到旧的那份，
> 表现就是"代码改了但行为没变"，且没有任何报错。
> 判据自查：`dir /s /b cad_autocad_plugin\src\CadMcpPlugin\*.dll` 只准命中 `bin\Debug\` 那一份。
> 维护者本地有一份 `check_plugin_outputs.py` 做同样的体检（多于一份就点名并返回码 1），
> 它属于未发布的 `scripts/` 套件，不在本仓库里。

### 4) 配置插件（token/port/白名单）

把 `cad_autocad_plugin/config.example.json` 复制为 DLL 同目录下的 `config.json`，按需修改：

- `token`：MCP Server 访问插件时使用的 Bearer token
- `port`：插件监听端口（默认 56100，仅监听 127.0.0.1）
- `export_whitelist_dir`：允许导出目录白名单

### 5) 在 AutoCAD 里 NETLOAD 联调

1. 打开 AutoCAD 2014
2. 命令行输入 `NETLOAD`
3. 选择 `cad_autocad_plugin\src\CadMcpPlugin\bin\Debug\CadMcpPlugin.dll`

加载后插件将启动本地服务：
- `http://127.0.0.1:<port>/health`
- `http://127.0.0.1:<port>/documents`

### 6) Bundle 自启动（交付）

bundle 目录：
- `cad_autocad_plugin/bundle/CadMcpPlugin.bundle/PackageContents.xml`

使用方式：
1. 将 `CadMcpPlugin.bundle` 复制到 AutoCAD 的 ApplicationPlugins 目录（用户目录/公共目录均可）
2. 将 `CadMcpPlugin.dll` 放入 `CadMcpPlugin.bundle/Contents/`
3. 重启 AutoCAD，插件应自动加载

### 7) 与 MCP Server 联调

启动 MCP Server（桥接插件）：

- `CAD_BRIDGE_MODE=http`
- `CAD_PLUGIN_BASE_URL=http://127.0.0.1:<port>`
- `CAD_PLUGIN_TOKEN=<token>`

然后在桌面 GUI 中：
- 点击“刷新工具”
- 输入自然语言触发 `cad.draw_line` / `cad.add_text` / `cad.zoom_extents` / `cad.export_pdf`

