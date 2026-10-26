# FreeCAD 接入（Workbench + MCP）

本项目的 FreeCAD 接入采用“FreeCAD 进程内 Workbench + 本地 HTTP API”的方式，MCP Server 通过 `HttpCadBridge` 连接该 HTTP API，从而复用同一套 `cad.*` MCP 工具。

## 1. 安装 Workbench

**FreeCAD 加载的是 Mod 目录里的那一份拷贝，不是仓库里的那一份。** 这是本页最容易踩的坑：
改了仓库、重启 FreeCAD、现象一点没变 —— 因为改的那份它根本没在读。

- 源码目录：`cad_freecad_workbench/CadMcpWorkbench`
- 目标目录（FreeCAD 认这两处之一，本机是前者）：
  - 安装目录：`<FreeCAD>\Mod\CadMcpWorkbench`（示例：`<FreeCAD安装目录>\Mod\CadMcpWorkbench`）
  - 用户目录：`%APPDATA%\FreeCAD\Mod\CadMcpWorkbench`

安装就是**整目录拷过去**，但有两点必须照着做（维护者本地有一份 `freecad_workbench_sync.py`
做同样的事并顺带报漂移，它属于未发布的 `scripts/` 套件，不在本仓库里）：

1. **先删目标端的 `__pycache__`。** 旧字节码会让 FreeCAD 加载到过期的代码——改了 `.py` 却"行为没变"
   基本都是这一条。
2. **拷完逐文件比对**，别只看目录时间戳。FreeCAD 读的是 `Mod\` 里那一份，
   仓库改得再对，不同步就等于没改。

```bat
rmdir /s /q "<FreeCAD安装目录>\Mod\CadMcpWorkbench\__pycache__"
xcopy /E /Y /I cad_freecad_workbench\CadMcpWorkbench "<FreeCAD安装目录>\Mod\CadMcpWorkbench"
```

`FREECAD_DIR` 指目标根目录（即 `<FreeCAD安装目录>`）；装在 `%APPDATA%\FreeCAD\Mod\` 就把上面
的目标路径换过去。想验证有没有漏拷，比较两边文件清单即可：

```bat
dir /s /b cad_freecad_workbench\CadMcpWorkbench
dir /s /b "<FreeCAD安装目录>\Mod\CadMcpWorkbench"
```

装完重启 FreeCAD。**不需要**切到 `CadMcpWorkbench` 工作台：面板（"CAD MCP" 停靠窗，
含 状态/日志/输出 三页）在启动时就会自己挂上。早先它只在 `Activated()` 里创建，
而 HTTP 服务是 `Init.py` 一加载就起的，所以不切工作台的人必然看到
"连接成功、但面板不存在"。创建失败现在会打到 FreeCAD 的 Report View，不再静默。

## 2. 启动 FreeCAD HTTP Server

Workbench 会在加载时自动启动本地 HTTP Server（`Init.py` 里就起了，与面板无关），默认监听：

- `http://127.0.0.1:56200`

可通过环境变量控制：

- `CAD_FREECAD_HTTP_PORT`：端口（默认 56200）
- `CAD_PLUGIN_TOKEN`：Bearer Token（可选；若设置，则请求必须带 `Authorization: Bearer <token>`）

可用性检查：

- `GET http://127.0.0.1:56200/health`

## 3. 启动 FreeCAD-MCP（单独实例）

建议为 FreeCAD 单独启动一个 MCP Server 实例（端口建议与 AutoCAD-MCP 区分，例如 9101）：

```powershell
$env:MCP_PORT = "9101"
$env:CAD_BRIDGE_MODE = "freecad_http"
$env:CAD_PLUGIN_BASE_URL = "http://127.0.0.1:56200"
$env:CAD_PLUGIN_TOKEN = ""  # 如果 FreeCAD 侧启用了 token，则此处填写一致的 token
python -m cad_mcp_server
```

验证：

- MCP Endpoint：`http://127.0.0.1:9101/mcp`
- 调用 `cad.ping` 应返回 `ok=true`，且 `data.backend` 为 `freecad`（当 FreeCAD 插件返回该字段时）
- `GET http://127.0.0.1:9101/health` 的 `visible_tools` 应当是能力清单里那 33 条 CAD 操作**加上 35 条不碰后端的计算类工具**（`calc.*`，共 68 个），`hidden_tools` 是剩下 20 个
  （分母是 88 = `docs/reference/tools.md` 的工具数；被隐藏的就是 `freecad_ops.NOT_SUPPORTED_TOOLS` 那 20 条。
  计算类工具由服务端 `BACKEND_INDEPENDENT_TOOLS` 并回可见集——FreeCAD 既不支持也无需支持它们，不并回来它们就凭空消失）
- 想验证写操作真的生效：不用脚本也行，直接对着工作台 HTTP 端口发几个请求，再看 FreeCAD 里的图——

```powershell
# 建文档 → 画一条线 → 查实体数，三步都该如实返回
curl -s -X POST http://127.0.0.1:56200/documents/new
curl -s -X POST http://127.0.0.1:56200/geometry/draw -H "Content-Type: application/json" -d '{\"tool\":\"cad.draw_line\",\"args\":{\"x1\":0,\"y1\":0,\"x2\":1000,\"y2\":0}}'
curl -s http://127.0.0.1:56200/health
```

  维护者本地还有一份 `selftest_freecad.py`（用 `freecadcmd` 无界面逐条断言画图/移动/复制/删除/
  撤销/重做/批量回滚/落盘/关档），它属于未发布的 `scripts/` 套件，不在本仓库里。

说明三点实际语义，避免按字面理解：

1. `CAD_BRIDGE_MODE` 目前只有 `mock` 会被特殊处理，`freecad_http`/`http` 都走同一个 HTTP 桥，真正区分后端的是 `CAD_PLUGIN_BASE_URL` 指向 56200 还是 56100。
2. 工作台支持读写，但只支持 FreeCAD 的 App 层真做得到的一部分：文档生命周期、`Part` 几何（线/圆/弧/矩形/多段线）、文字（落成 `App::Annotation`）、实体删除/移动/旋转/复制、命名事务的 undo/redo、批量、`App::Link` 指向 Group 充当"插入块"。它会在 `/health` 上报 `capabilities`，服务端据此把这之外的工具从 `tools/list` 隐藏，freecad 档不再出现"调了就 404"的工具。
3. 明确不支持的（列在 `freecad_ops.NOT_SUPPORTED_TOOLS`）：尺寸标注、填充、圆角/倒角、图层全套（FreeCAD 无 ACI 图层表）、布局、`zoom_extents`、`export_pdf`、块定义/展开、线型/文字/标注样式表。这些要么依赖 GUI 线程，要么在 FreeCAD 里没有对应概念 —— 宁可少报能力，也不返回假的 `ok:true`。
   图层这一条在读接口上的具体口径：`cad.list_entities` 返回的每个实体 `layer` 恒为 `null`，`include_stats` 时 `stats` **不含** `by_layer`（不会拿假图层 `"0"` 凑一个桶），并且传 `layer=...` 过滤会直接被拒绝 —— 静默忽略它等于把整张图纸当成"命中该图层"返回。
4. FreeCAD 1.1 的 `UndoMode` 默认是 0（不记撤销历史），工作台每个写入口会显式置为 2，否则 `cad.undo` 只是空转。
5. 请求里带了后端做不到的属性时，返回会带 `*_ignored` 说清楚：文字旋转（`cad.add_text` 的 `rotation_deg`）落不到 `App::Annotation` 上，于是有 `rotation_ignored`；文字样式（`style`）同理有 `style_ignored`；图层有 `layer_ignored`，多段线凸度有 `bulge_ignored`。`ok:true` + `*_ignored` 是"部分生效"，不是完整成功。

## 4. 桌面端切换

桌面端顶部新增 CAD 选择（AutoCAD/FreeCAD），切换后会：

- 切换 MCP 地址（默认 AutoCAD=9100，FreeCAD=9101）
- 自动刷新工具
- 自动检查状态（会显示 MCP `/health` 的 `bridge_mode/plugin_base_url`，用于确认连接目标）
