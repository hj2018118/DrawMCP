# cad_freecad_workbench

FreeCAD 侧插件（Workbench），用于在 FreeCAD 进程内启动本地 HTTP API，供 MCP Server（HttpCadBridge）调用；同时提供一个 Dock 面板用于信息输出/日志/状态查看。

完整安装/同步/联调说明见：
- [freecad_setup.md](../docs/freecad_setup.md)

## 1) 安装（示例）

- 将 `CadMcpWorkbench` 文件夹复制到 FreeCAD 的 Mod 目录，例如：
  - Windows: `%APPDATA%\\FreeCAD\\Mod\\CadMcpWorkbench`
- 重启 FreeCAD 后在 Workbench 列表中启用 `CadMcpWorkbench`。

注意：FreeCAD 实际加载的是 Mod 目录里的那一份，因此仓库内修改完代码后，需要把更新同步到 Mod 目录再验证。

默认端口：
- 通过环境变量 `CAD_FREECAD_HTTP_PORT` 控制，默认 `56200`。

鉴权：
- 支持 Bearer Token（可选），通过环境变量 `CAD_PLUGIN_TOKEN` 配置。
