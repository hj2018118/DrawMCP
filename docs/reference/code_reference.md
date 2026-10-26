# 代码索引（文件 / 函数 / 类型）

本页由脚本自动生成，用于快速定位每个模块/函数/类型的职责。

## MCP Server

### `cad_mcp_server/__init__.py`

### `cad_mcp_server/__main__.py`

### `cad_mcp_server/app.py`

| 类型             | 符号                                                              | 说明                                     | <br />                 |
| -------------- | --------------------------------------------------------------- | -------------------------------------- | :--------------------- |
| async function | `health() -> dict[str, Any]`                                    | 执行health相关逻辑。                          | <br />                 |
| async function | `mcp(req: Request) -> JSONResponse`                             | 执行MCP相关逻辑。                             | <br />                 |
| async function | `tools_http() -> dict[str, Any]`                                | 执行tools\_http相关逻辑。                     | <br />                 |
| async function | `tools_http_call(tool_name: str, req: Request) -> JSONResponse` | 执行tools\_http\_call相关逻辑。               | <br />                 |
| async function | `skills_list() -> dict[str, Any]`                               | 执行skills\_list相关逻辑。                    | <br />                 |
| async function | `skills_get(skill_id: str) -> JSONResponse`                     | 执行skills\_get相关逻辑。                     | <br />                 |
| async function | `skills_reload() -> dict[str, Any]`                             | 执行skills\_reload相关逻辑。                  | <br />                 |
| function       | \`\_openai\_tools(tool\_names: set\[str]                        | None=None) -> list\[dict\[str, Any]]\` | 执行\_openai\_tools相关逻辑。 |
| async function | `openai_tools(req: Request) -> JSONResponse`                    | 执行openai\_tools相关逻辑。                   | <br />                 |
| async function | `openai_tools_by_skill(skill_id: str) -> JSONResponse`          | 执行openai\_tools\_by\_skill相关逻辑。        | <br />                 |
| function       | `run() -> None`                                                 | 执行run相关逻辑。                             | <br />                 |

### `cad_mcp_server/cad_bridge/__init__.py`

### `cad_mcp_server/cad_bridge/base.py`

| 类型             | 符号                                                                                                                                              | 说明                                 | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| -------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- | :---------------------------- | :------------------------------- | :---------------------------- | :-------------------------- | :----------------------- | :----------------------- | :----------------------- | :-------------------------- | :------------------------------ | :------------------------------ | :------------------------------ | :-------------------------- | :----- |
| class          | `CadResponse`                                                                                                                                   | CAD 相关类型封装。                        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| class          | `CadBridge`                                                                                                                                     | CAD、CAD Bridge 相关类型封装。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.health(self) -> CadResponse`                                                                                                         | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_documents(self) -> CadResponse`                                                                                                 | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.get_drawing_info(self) -> CadResponse`                                                                                               | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.list\_entities(self, \*, entity\_type: str                                                                                          | None=None, layer: str              | None=None, limit: int         | None=None, offset: int           | None=None, space: str         | None=None, min\_x: float    | None=None, min\_y: float | None=None, max\_x: float | None=None, max\_y: float | None=None, name\_regex: str | None=None, include\_props: bool | None=None, include\_total: bool | None=None, include\_stats: bool | None=None) -> CadResponse\` | <br /> |
| async function | `CadBridge.get_entity(self, *, entity_id: str, include_geometry: bool=True) -> CadResponse`                                                     | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.select\_by\_window(self, \*, x1: float, y1: float, x2: float, y2: float, mode: str                                                  | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.search\_text(self, \*, query: str, mode: str                                                                                        | None=None, case\_sensitive: bool   | None=None, space: str         | None=None, include\_blocks: bool | None=None, max\_results: int  | None=None, min\_x: float    | None=None, min\_y: float | None=None, max\_x: float | None=None, max\_y: float | None=None) -> CadResponse\` | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.measure_distance(self, *, x1: float, y1: float, x2: float, y2: float) -> CadResponse`                                                | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.measure_entity(self, *, entity_id: str, kind: str) -> CadResponse`                                                                   | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.get_active_document(self) -> CadResponse`                                                                                            | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.activate\_document(self, \*, name: str                                                                                              | None=None, path: str               | None=None) -> CadResponse\`   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.new\_document(self, \*, template: str                                                                                               | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.save_document(self) -> CadResponse`                                                                                                  | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.save_document_as(self, *, output_path: str) -> CadResponse`                                                                          | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.close\_document(self, \*, save\_changes: bool                                                                                       | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_layouts(self) -> CadResponse`                                                                                                   | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.set_current_layout(self, *, name: str) -> CadResponse`                                                                               | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.batch(self, *, atomic: bool, ops: list[dict[str, Any]]) -> CadResponse`                                                              | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.undo(self, \*, steps: int                                                                                                           | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.redo(self, \*, steps: int                                                                                                           | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.draw\_line(self, \*, x1: float, y1: float, x2: float, y2: float, layer: str                                                         | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.draw\_polyline(self, \*, points: list\[tuple\[float, float, float]], closed: bool=False, layer: str                                 | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.draw\_circle(self, \*, center\_x: float, center\_y: float, radius: float, layer: str                                                | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.draw\_rectangle(self, \*, x: float, y: float, width: float, height: float, rotation\_deg: float=0.0, layer: str                     | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.draw\_arc(self, \*, center\_x: float, center\_y: float, radius: float, start\_angle\_deg: float, end\_angle\_deg: float, layer: str | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.add\_text(self, \*, x: float, y: float, text: str, height: float, rotation\_deg: float=0.0, layer: str                              | None=None, style: str              | None=None) -> CadResponse\`   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.add\_dimension(self, \*, x1: float, y1: float, x2: float, y2: float, offset: float, mode: str='aligned', text\_height: float        | None=None, layer: str              | None=None) -> CadResponse\`   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.zoom_extents(self) -> CadResponse`                                                                                                   | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.export\_pdf(self, \*, output\_path: str, layout: str                                                                                | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.delete_entity(self, *, entity_id: str) -> CadResponse`                                                                               | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.move_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse`                                                           | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.rotate_entity(self, *, entity_id: str, base_x: float, base_y: float, angle_deg: float) -> CadResponse`                               | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.copy_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse`                                                           | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_layers(self) -> CadResponse`                                                                                                    | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.create\_layer(self, \*, name: str, color\_aci: int                                                                                  | None=None, linetype: str           | None=None) -> CadResponse\`   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.set_current_layer(self, *, name: str) -> CadResponse`                                                                                | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.set\_layer\_props(self, \*, name: str, color\_aci: int                                                                              | None=None, linetype: str           | None=None) -> CadResponse\`   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.set_entity_layer(self, *, entity_id: str, layer: str) -> CadResponse`                                                                | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_blocks(self) -> CadResponse`                                                                                                    | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.get\_block\_definition(self, \*, block\_name: str, depth: int                                                                       | None=None, include\_geometry: bool | None=None, max\_entities: int | None=None) -> CadResponse\`      | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.expand\_block\_reference(self, \*, entity\_id: str, depth: int                                                                      | None=None, include\_geometry: bool | None=None, max\_entities: int | None=None, include\_local: bool  | None=None, include\_wcs: bool | None=None) -> CadResponse\` | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.insert\_block(self, \*, block\_name: str, x: float, y: float, scale: float=1.0, rotation\_deg: float=0.0, layer: str                | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.hatch(self, \*, boundary\_entity\_id: str, pattern: str, scale: float=1.0, angle\_deg: float=0.0, color\_aci: int                   | None=None, layer: str              | None=None) -> CadResponse\`   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.fillet_lines(self, *, line1_entity_id: str, line2_entity_id: str, radius: float, trim: bool=True) -> CadResponse`                    | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.chamfer_lines(self, *, line1_entity_id: str, line2_entity_id: str, d1: float, d2: float, trim: bool=True) -> CadResponse`            | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_linetypes(self) -> CadResponse`                                                                                                 | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_text_styles(self) -> CadResponse`                                                                                               | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.list_dim_styles(self) -> CadResponse`                                                                                                | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.get_document_summary(self) -> CadResponse`                                                                                           | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | `CadBridge.get_document_tree(self) -> CadResponse`                                                                                              | <br />                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |
| async function | \`CadBridge.get\_layout\_info(self, \*, name: str                                                                                               | None=None) -> CadResponse\`        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br /> |

### `cad_mcp_server/cad_bridge/factory.py`

| 类型       | 符号                             | 说明                |
| -------- | ------------------------------ | ----------------- |
| function | `create_bridge() -> CadBridge` | 创建CAD Bridge相关逻辑。 |

### `cad_mcp_server/cad_bridge/http_bridge.py`

| 类型             | 符号                                                                                                                                                  | 说明                                 | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- | :---------------------------- | :------------------------------- | :---------------------------- | :-------------------------- | :----------------------- | :----------------------- | :----------------------- | :-------------------------- | :------------------------------ | :------------------------------ | :------------------------------ | :-------------------------- | :-------- |
| class          | `HttpCadBridge`                                                                                                                                     | CAD、CAD Bridge 相关类型封装。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `HttpCadBridge.__init__(self, *, base_url: str, token: str, timeout_seconds: float=30.0) -> None`                                                   | 初始化对象。                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `HttpCadBridge._headers(self) -> dict[str, str]`                                                                                                    | 执行\_headers相关逻辑。                   | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `HttpCadBridge._err(self, *, req_id: str, stage: str, exc: Exception) -> CadResponse`                                                               | 执行\_err相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `HttpCadBridge._http_error(self, *, req_id: str, r: httpx.Response) -> CadResponse`                                                                 | 执行\_http\_error相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `HttpCadBridge._normalize_json(data: Any) -> dict[str, Any]`                                                                                        | 执行\_normalize\_json相关逻辑。           | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `HttpCadBridge._ok_from_body(data: dict[str, Any]) -> bool`                                                                                         | 执行\_ok\_from\_body相关逻辑。            | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.\_get(self, path: str, \*, params: dict\[str, Any]                                                                                  | None=None) -> CadResponse\`        | 执行\_get相关逻辑。                  | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge._post(self, path: str, payload: dict[str, Any]) -> CadResponse`                                                                      | 执行\_post相关逻辑。                      | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.health(self) -> CadResponse`                                                                                                         | 执行health相关逻辑。                      | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_documents(self) -> CadResponse`                                                                                                 | 列出list\_documents相关逻辑。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.get_drawing_info(self) -> CadResponse`                                                                                               | 获取get\_drawing\_info相关逻辑。          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.list\_entities(self, \*, entity\_type: str                                                                                          | None=None, layer: str              | None=None, limit: int         | None=None, offset: int           | None=None, space: str         | None=None, min\_x: float    | None=None, min\_y: float | None=None, max\_x: float | None=None, max\_y: float | None=None, name\_regex: str | None=None, include\_props: bool | None=None, include\_total: bool | None=None, include\_stats: bool | None=None) -> CadResponse\` | 列出实体相关逻辑。 |
| async function | `HttpCadBridge.get_entity(self, *, entity_id: str, include_geometry: bool=True) -> CadResponse`                                                     | 获取实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.select\_by\_window(self, \*, x1: float, y1: float, x2: float, y2: float, mode: str                                                  | None=None) -> CadResponse\`        | 执行select\_by\_window相关逻辑。     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.search\_text(self, \*, query: str, mode: str                                                                                        | None=None, case\_sensitive: bool   | None=None, space: str         | None=None, include\_blocks: bool | None=None, max\_results: int  | None=None, min\_x: float    | None=None, min\_y: float | None=None, max\_x: float | None=None, max\_y: float | None=None) -> CadResponse\` | 搜索文字相关逻辑。                       | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.measure_distance(self, *, x1: float, y1: float, x2: float, y2: float) -> CadResponse`                                                | 执行测量相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.measure_entity(self, *, entity_id: str, kind: str) -> CadResponse`                                                                   | 执行测量、实体相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.get_active_document(self) -> CadResponse`                                                                                            | 获取文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.activate\_document(self, \*, name: str                                                                                              | None=None, path: str               | None=None) -> CadResponse\`   | 执行文档相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.new\_document(self, \*, template: str                                                                                               | None=None) -> CadResponse\`        | 执行文档相关逻辑。                     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.save_document(self) -> CadResponse`                                                                                                  | 保存文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.save_document_as(self, *, output_path: str) -> CadResponse`                                                                          | 保存文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.close\_document(self, \*, save\_changes: bool                                                                                       | None=None) -> CadResponse\`        | 执行文档相关逻辑。                     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_layouts(self) -> CadResponse`                                                                                                   | 列出list\_layouts相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.set_current_layout(self, *, name: str) -> CadResponse`                                                                               | 设置set\_current\_layout相关逻辑。        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.batch(self, *, atomic: bool, ops: list[dict[str, Any]]) -> CadResponse`                                                              | 执行batch相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.undo(self, \*, steps: int                                                                                                           | None=None) -> CadResponse\`        | 执行undo相关逻辑。                   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.redo(self, \*, steps: int                                                                                                           | None=None) -> CadResponse\`        | 执行redo相关逻辑。                   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.draw\_line(self, \*, x1: float, y1: float, x2: float, y2: float, layer: str                                                         | None=None) -> CadResponse\`        | 绘制draw\_line相关逻辑。             | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.draw\_polyline(self, \*, points: list\[tuple\[float, float, float]], closed: bool=False, layer: str                                 | None=None) -> CadResponse\`        | 绘制draw\_polyline相关逻辑。         | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.draw\_circle(self, \*, center\_x: float, center\_y: float, radius: float, layer: str                                                | None=None) -> CadResponse\`        | 绘制draw\_circle相关逻辑。           | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.draw\_rectangle(self, \*, x: float, y: float, width: float, height: float, rotation\_deg: float=0.0, layer: str                     | None=None) -> CadResponse\`        | 绘制draw\_rectangle相关逻辑。        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.draw\_arc(self, \*, center\_x: float, center\_y: float, radius: float, start\_angle\_deg: float, end\_angle\_deg: float, layer: str | None=None) -> CadResponse\`        | 绘制draw\_arc相关逻辑。              | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.add\_text(self, \*, x: float, y: float, text: str, height: float, rotation\_deg: float=0.0, layer: str                              | None=None, style: str              | None=None) -> CadResponse\`   | 添加文字相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.add\_dimension(self, \*, x1: float, y1: float, x2: float, y2: float, offset: float, mode: str='aligned', text\_height: float        | None=None, layer: str              | None=None) -> CadResponse\`   | 添加标注相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.zoom_extents(self) -> CadResponse`                                                                                                   | 缩放zoom\_extents相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.export\_pdf(self, \*, output\_path: str, layout: str                                                                                | None=None) -> CadResponse\`        | 导出导出相关逻辑。                     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.delete_entity(self, *, entity_id: str) -> CadResponse`                                                                               | 删除实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.move_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse`                                                           | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.rotate_entity(self, *, entity_id: str, base_x: float, base_y: float, angle_deg: float) -> CadResponse`                               | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.copy_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse`                                                           | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_layers(self) -> CadResponse`                                                                                                    | 列出图层相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.create\_layer(self, \*, name: str, color\_aci: int                                                                                  | None=None, linetype: str           | None=None) -> CadResponse\`   | 创建图层相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.set_current_layer(self, *, name: str) -> CadResponse`                                                                                | 设置图层相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.set\_layer\_props(self, \*, name: str, color\_aci: int                                                                              | None=None, linetype: str           | None=None) -> CadResponse\`   | 设置图层相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.set_entity_layer(self, *, entity_id: str, layer: str) -> CadResponse`                                                                | 设置实体、图层相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_blocks(self) -> CadResponse`                                                                                                    | 列出块相关逻辑。                           | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.get\_block\_definition(self, \*, block\_name: str, depth: int                                                                       | None=None, include\_geometry: bool | None=None, max\_entities: int | None=None) -> CadResponse\`      | 获取块相关逻辑。                      | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.expand\_block\_reference(self, \*, entity\_id: str, depth: int                                                                      | None=None, include\_geometry: bool | None=None, max\_entities: int | None=None, include\_local: bool  | None=None, include\_wcs: bool | None=None) -> CadResponse\` | 展开块相关逻辑。                 | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.insert\_block(self, \*, block\_name: str, x: float, y: float, scale: float=1.0, rotation\_deg: float=0.0, layer: str                | None=None) -> CadResponse\`        | 执行块相关逻辑。                      | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.hatch(self, \*, boundary\_entity\_id: str, pattern: str, scale: float=1.0, angle\_deg: float=0.0, color\_aci: int                   | None=None, layer: str              | None=None) -> CadResponse\`   | 执行hatch相关逻辑。                     | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.fillet_lines(self, *, line1_entity_id: str, line2_entity_id: str, radius: float, trim: bool=True) -> CadResponse`                    | 执行fillet\_lines相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.chamfer_lines(self, *, line1_entity_id: str, line2_entity_id: str, d1: float, d2: float, trim: bool=True) -> CadResponse`            | 执行chamfer\_lines相关逻辑。              | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_linetypes(self) -> CadResponse`                                                                                                 | 列出list\_linetypes相关逻辑。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_text_styles(self) -> CadResponse`                                                                                               | 列出文字相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.list_dim_styles(self) -> CadResponse`                                                                                                | 列出list\_dim\_styles相关逻辑。           | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.get_document_summary(self) -> CadResponse`                                                                                           | 获取文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `HttpCadBridge.get_document_tree(self) -> CadResponse`                                                                                              | 获取文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`HttpCadBridge.get\_layout\_info(self, \*, name: str                                                                                               | None=None) -> CadResponse\`        | 获取get\_layout\_info相关逻辑。      | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |

### `cad_mcp_server/cad_bridge/mock_bridge.py`

| 类型             | 符号                                                                                                                                                  | 说明                                 | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| -------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- | :---------------------------- | :------------------------------- | :---------------------------- | :-------------------------- | :----------------------- | :----------------------- | :----------------------- | :-------------------------- | :------------------------------ | :------------------------------ | :------------------------------ | :-------------------------- | :-------- |
| class          | `MockCadBridge`                                                                                                                                     | CAD、CAD Bridge 相关类型封装。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `MockCadBridge.__init__(self) -> None`                                                                                                              | 初始化对象。                             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| function       | `MockCadBridge._new_entity_id(self) -> str`                                                                                                         | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.health(self) -> CadResponse`                                                                                                         | 执行health相关逻辑。                      | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_documents(self) -> CadResponse`                                                                                                 | 列出list\_documents相关逻辑。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.get_drawing_info(self) -> CadResponse`                                                                                               | 获取get\_drawing\_info相关逻辑。          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.list\_entities(self, \*, entity\_type: str                                                                                          | None=None, layer: str              | None=None, limit: int         | None=None, offset: int           | None=None, space: str         | None=None, min\_x: float    | None=None, min\_y: float | None=None, max\_x: float | None=None, max\_y: float | None=None, name\_regex: str | None=None, include\_props: bool | None=None, include\_total: bool | None=None, include\_stats: bool | None=None) -> CadResponse\` | 列出实体相关逻辑。 |
| async function | `MockCadBridge.get_entity(self, *, entity_id: str, include_geometry: bool=True) -> CadResponse`                                                     | 获取实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.select\_by\_window(self, \*, x1: float, y1: float, x2: float, y2: float, mode: str                                                  | None=None) -> CadResponse\`        | 执行select\_by\_window相关逻辑。     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.search\_text(self, \*, query: str, mode: str                                                                                        | None=None, case\_sensitive: bool   | None=None, space: str         | None=None, include\_blocks: bool | None=None, max\_results: int  | None=None, min\_x: float    | None=None, min\_y: float | None=None, max\_x: float | None=None, max\_y: float | None=None) -> CadResponse\` | 搜索文字相关逻辑。                       | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.measure_distance(self, *, x1: float, y1: float, x2: float, y2: float) -> CadResponse`                                                | 执行测量相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.measure_entity(self, *, entity_id: str, kind: str) -> CadResponse`                                                                   | 执行测量、实体相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.get_active_document(self) -> CadResponse`                                                                                            | 获取文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.activate\_document(self, \*, name: str                                                                                              | None=None, path: str               | None=None) -> CadResponse\`   | 执行文档相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.new\_document(self, \*, template: str                                                                                               | None=None) -> CadResponse\`        | 执行文档相关逻辑。                     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.save_document(self) -> CadResponse`                                                                                                  | 保存文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.save_document_as(self, *, output_path: str) -> CadResponse`                                                                          | 保存文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.close\_document(self, \*, save\_changes: bool                                                                                       | None=None) -> CadResponse\`        | 执行文档相关逻辑。                     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_layouts(self) -> CadResponse`                                                                                                   | 列出list\_layouts相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.set_current_layout(self, *, name: str) -> CadResponse`                                                                               | 设置set\_current\_layout相关逻辑。        | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.batch(self, *, atomic: bool, ops: list[dict[str, object]]) -> CadResponse`                                                           | 执行batch相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.undo(self, \*, steps: int                                                                                                           | None=None) -> CadResponse\`        | 执行undo相关逻辑。                   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.redo(self, \*, steps: int                                                                                                           | None=None) -> CadResponse\`        | 执行redo相关逻辑。                   | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.draw\_line(self, \*, x1: float, y1: float, x2: float, y2: float, layer: str                                                         | None=None) -> CadResponse\`        | 绘制draw\_line相关逻辑。             | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.draw\_polyline(self, \*, points: list\[tuple\[float, float, float]], closed: bool=False, layer: str                                 | None=None) -> CadResponse\`        | 绘制draw\_polyline相关逻辑。         | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.draw\_circle(self, \*, center\_x: float, center\_y: float, radius: float, layer: str                                                | None=None) -> CadResponse\`        | 绘制draw\_circle相关逻辑。           | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.draw\_rectangle(self, \*, x: float, y: float, width: float, height: float, rotation\_deg: float=0.0, layer: str                     | None=None) -> CadResponse\`        | 绘制draw\_rectangle相关逻辑。        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.draw\_arc(self, \*, center\_x: float, center\_y: float, radius: float, start\_angle\_deg: float, end\_angle\_deg: float, layer: str | None=None) -> CadResponse\`        | 绘制draw\_arc相关逻辑。              | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.add\_text(self, \*, x: float, y: float, text: str, height: float, rotation\_deg: float=0.0, layer: str                              | None=None, style: str              | None=None) -> CadResponse\`   | 添加文字相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.add\_dimension(self, \*, x1: float, y1: float, x2: float, y2: float, offset: float, mode: str='aligned', text\_height: float        | None=None, layer: str              | None=None) -> CadResponse\`   | 添加标注相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.zoom_extents(self) -> CadResponse`                                                                                                   | 缩放zoom\_extents相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.export\_pdf(self, \*, output\_path: str, layout: str                                                                                | None=None) -> CadResponse\`        | 导出导出相关逻辑。                     | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.delete_entity(self, *, entity_id: str) -> CadResponse`                                                                               | 删除实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.move_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse`                                                           | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.rotate_entity(self, *, entity_id: str, base_x: float, base_y: float, angle_deg: float) -> CadResponse`                               | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.copy_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse`                                                           | 执行实体相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_layers(self) -> CadResponse`                                                                                                    | 列出图层相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.create\_layer(self, \*, name: str, color\_aci: int                                                                                  | None=None, linetype: str           | None=None) -> CadResponse\`   | 创建图层相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.set_current_layer(self, *, name: str) -> CadResponse`                                                                                | 设置图层相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.set\_layer\_props(self, \*, name: str, color\_aci: int                                                                              | None=None, linetype: str           | None=None) -> CadResponse\`   | 设置图层相关逻辑。                        | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.set_entity_layer(self, *, entity_id: str, layer: str) -> CadResponse`                                                                | 设置实体、图层相关逻辑。                       | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_blocks(self) -> CadResponse`                                                                                                    | 列出块相关逻辑。                           | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.get\_block\_definition(self, \*, block\_name: str, depth: int                                                                       | None=None, include\_geometry: bool | None=None, max\_entities: int | None=None) -> CadResponse\`      | 获取块相关逻辑。                      | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.expand\_block\_reference(self, \*, entity\_id: str, depth: int                                                                      | None=None, include\_geometry: bool | None=None, max\_entities: int | None=None, include\_local: bool  | None=None, include\_wcs: bool | None=None) -> CadResponse\` | 展开块相关逻辑。                 | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.insert\_block(self, \*, block\_name: str, x: float, y: float, scale: float=1.0, rotation\_deg: float=0.0, layer: str                | None=None) -> CadResponse\`        | 执行块相关逻辑。                      | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.hatch(self, \*, boundary\_entity\_id: str, pattern: str, scale: float=1.0, angle\_deg: float=0.0, color\_aci: int                   | None=None, layer: str              | None=None) -> CadResponse\`   | 执行hatch相关逻辑。                     | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.fillet_lines(self, *, line1_entity_id: str, line2_entity_id: str, radius: float, trim: bool=True) -> CadResponse`                    | 执行fillet\_lines相关逻辑。               | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.chamfer_lines(self, *, line1_entity_id: str, line2_entity_id: str, d1: float, d2: float, trim: bool=True) -> CadResponse`            | 执行chamfer\_lines相关逻辑。              | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_linetypes(self) -> CadResponse`                                                                                                 | 列出list\_linetypes相关逻辑。             | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_text_styles(self) -> CadResponse`                                                                                               | 列出文字相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.list_dim_styles(self) -> CadResponse`                                                                                                | 列出list\_dim\_styles相关逻辑。           | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.get_document_summary(self) -> CadResponse`                                                                                           | 获取文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | `MockCadBridge.get_document_tree(self) -> CadResponse`                                                                                              | 获取文档相关逻辑。                          | <br />                        | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |
| async function | \`MockCadBridge.get\_layout\_info(self, \*, name: str                                                                                               | None=None) -> CadResponse\`        | 获取get\_layout\_info相关逻辑。      | <br />                           | <br />                        | <br />                      | <br />                   | <br />                   | <br />                   | <br />                      | <br />                          | <br />                          | <br />                          | <br />                      | <br />    |

### `cad_mcp_server/jsonrpc.py`

| 类型       | 符号                                                                                | 说明                              | <br />          |
| -------- | --------------------------------------------------------------------------------- | ------------------------------- | :-------------- |
| class    | `JsonRpcError`                                                                    | 类型封装。                           | <br />          |
| function | \`jsonrpc\_error(rpc\_id: Any, \*, code: int, message: str, data: dict\[str, Any] | None=None) -> dict\[str, Any]\` | 执行JSON-RPC相关逻辑。 |
| function | `jsonrpc_result(rpc_id: Any, result: Any) -> dict[str, Any]`                      | 执行JSON-RPC相关逻辑。                 | <br />          |
| function | `ensure_object(v: Any, *, name: str) -> dict[str, Any]`                           | 执行ensure\_object相关逻辑。           | <br />          |

### `cad_mcp_server/settings.py`

| 类型       | 符号                                     | 说明               |
| -------- | -------------------------------------- | ---------------- |
| class    | `Settings`                             | 类型封装。            |
| function | `Settings.from_env(cls) -> 'Settings'` | 执行from\_env相关逻辑。 |

### `cad_mcp_server/skills/__init__.py`

### `cad_mcp_server/skills/models.py`

| 类型       | 符号                                              | 说明                 |
| -------- | ----------------------------------------------- | ------------------ |
| class    | `SkillPrompt`                                   | 类型封装。              |
| function | `SkillPrompt.as_dict(self) -> dict[str, Any]`   | 执行as\_dict相关逻辑。    |
| class    | `SkillWorkflow`                                 | 类型封装。              |
| function | `SkillWorkflow.as_dict(self) -> dict[str, Any]` | 执行as\_dict相关逻辑。    |
| class    | `SkillExample`                                  | 类型封装。              |
| function | `SkillExample.as_dict(self) -> dict[str, Any]`  | 执行as\_dict相关逻辑。    |
| class    | `SkillDef`                                      | 类型封装。              |
| function | `SkillDef.as_summary(self) -> dict[str, Any]`   | 执行as\_summary相关逻辑。 |
| function | `SkillDef.as_dict(self) -> dict[str, Any]`      | 执行as\_dict相关逻辑。    |

### `cad_mcp_server/skills/store.py`

| 类型       | 符号                                                                               | 说明                                   | <br />     | <br />                |
| -------- | -------------------------------------------------------------------------------- | ------------------------------------ | :--------- | :-------------------- |
| function | `_load_toml(path: Path) -> dict[str, Any]`                                       | 执行\_load\_toml相关逻辑。                  | <br />     | <br />                |
| function | `_as_str_list(v: Any) -> list[str]`                                              | 执行\_as\_str\_list相关逻辑。               | <br />     | <br />                |
| function | `_as_dict(v: Any) -> dict[str, Any]`                                             | 执行\_as\_dict相关逻辑。                    | <br />     | <br />                |
| function | `_read_text_if_exists(path: Path) -> str`                                        | 执行文字相关逻辑。                            | <br />     | <br />                |
| function | \`\_parse\_skill(path: Path, \*, registry: ToolRegistry                          | None) -> SkillDef                    | None\`     | 执行\_parse\_skill相关逻辑。 |
| class    | `SkillsStore`                                                                    | 类型封装。                                | <br />     | <br />                |
| function | `SkillsStore.load(cls, skills_dir, *, registry, state_path='') -> 'SkillsStore'` | 多根装配；`state_path` 给插件停用名单，空就是不启用     | <br />     | <br />                |
| function | `SkillsStore.list(self) -> list[SkillDef]`                                       | **只返回可用的包**（停用的不在里面，模型侧因此拿不到它）       | <br />     | <br />                |
| function | \`SkillsStore.get(self, skill\_id: str) -> SkillDef                              | None\`                               | 执行get相关逻辑。 | <br />                |
| function | `SkillsStore.reload(self, *, registry, roots=None, state_path=None) -> None`     | 重扫各根并套用停用名单；扫描跳过 `.removed/` 与导入暂存目录 | <br />     | <br />                |

### `cad_mcp_server/tool_registry.py`

| 类型       | 符号                                                   | 说明                | <br />     |
| -------- | ---------------------------------------------------- | ----------------- | :--------- |
| class    | `ToolDef`                                            | 类型封装。             | <br />     |
| function | `ToolDef.as_mcp(self) -> dict[str, Any]`             | 执行MCP相关逻辑。        | <br />     |
| class    | `ToolRegistry`                                       | 类型封装。             | <br />     |
| function | `ToolRegistry.__init__(self) -> None`                | 初始化对象。            | <br />     |
| function | `ToolRegistry.register(self, tool: ToolDef) -> None` | 向工具注册表注册本模块提供的工具。 | <br />     |
| function | `ToolRegistry.list(self) -> list[dict[str, Any]]`    | 执行list相关逻辑。       | <br />     |
| function | \`ToolRegistry.get(self, name: str) -> ToolDef       | None\`            | 执行get相关逻辑。 |

### `cad_mcp_server/tools/__init__.py`

### `cad_mcp_server/tools/cad/__init__.py`

### `cad_mcp_server/tools/cad/annotation.py`

| 类型             | 符号                                                               | 说明                |
| -------------- | ---------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`         | 向工具注册表注册本模块提供的工具。 |
| async function | `register.add_text(args: dict[str, Any]) -> dict[str, Any]`      | 添加文字相关逻辑。         |
| async function | `register.add_dimension(args: dict[str, Any]) -> dict[str, Any]` | 添加标注相关逻辑。         |

### `cad_mcp_server/tools/cad/batch.py`

| 类型             | 符号                                                       | 说明                |
| -------------- | -------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None` | 向工具注册表注册本模块提供的工具。 |
| async function | `register.batch(args: dict[str, Any]) -> dict[str, Any]` | 执行batch相关逻辑。      |
| async function | `register.undo(args: dict[str, Any]) -> dict[str, Any]`  | 执行undo相关逻辑。       |
| async function | `register.redo(args: dict[str, Any]) -> dict[str, Any]`  | 执行redo相关逻辑。       |

### `cad_mcp_server/tools/cad/blocks.py`

| 类型             | 符号                                                              | 说明                |
| -------------- | --------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`        | 向工具注册表注册本模块提供的工具。 |
| async function | `register.list_blocks(_: dict[str, Any]) -> dict[str, Any]`     | 列出块相关逻辑。          |
| async function | `register.insert_block(args: dict[str, Any]) -> dict[str, Any]` | 执行块相关逻辑。          |

### `cad_mcp_server/tools/cad/blocks_inspect.py`

| 类型             | 符号                                                                        | 说明                |
| -------------- | ------------------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`                  | 向工具注册表注册本模块提供的工具。 |
| async function | `register.get_block_definition(args: dict[str, Any]) -> dict[str, Any]`   | 获取块相关逻辑。          |
| async function | `register.expand_block_reference(args: dict[str, Any]) -> dict[str, Any]` | 展开块相关逻辑。          |

### `cad_mcp_server/tools/cad/diagnostics.py`

| 类型             | 符号                                                             | 说明                     |
| -------------- | -------------------------------------------------------------- | ---------------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`       | 向工具注册表注册本模块提供的工具。      |
| async function | `register.cad_ping(_: dict[str, Any]) -> dict[str, Any]`       | 执行CAD相关逻辑。             |
| async function | `register.list_documents(_: dict[str, Any]) -> dict[str, Any]` | 列出list\_documents相关逻辑。 |

### `cad_mcp_server/tools/cad/document_summary.py`

| 类型             | 符号                                                                   | 说明                       |
| -------------- | -------------------------------------------------------------------- | ------------------------ |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`             | 向工具注册表注册本模块提供的工具。        |
| async function | `register.get_document_summary(_: dict[str, Any]) -> dict[str, Any]` | 获取文档相关逻辑。                |
| async function | `register.get_layout_info(args: dict[str, Any]) -> dict[str, Any]`   | 获取get\_layout\_info相关逻辑。 |

### `cad_mcp_server/tools/cad/document_tree.py`

| 类型             | 符号                                                                | 说明                |
| -------------- | ----------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`          | 向工具注册表注册本模块提供的工具。 |
| async function | `register.get_document_tree(_: dict[str, Any]) -> dict[str, Any]` | 获取文档相关逻辑。         |

### `cad_mcp_server/tools/cad/documents.py`

| 类型             | 符号                                                                    | 说明                          |
| -------------- | --------------------------------------------------------------------- | --------------------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`              | 向工具注册表注册本模块提供的工具。           |
| async function | `register.get_active_document(_: dict[str, Any]) -> dict[str, Any]`   | 获取文档相关逻辑。                   |
| async function | `register.activate_document(args: dict[str, Any]) -> dict[str, Any]`  | 执行文档相关逻辑。                   |
| async function | `register.new_document(args: dict[str, Any]) -> dict[str, Any]`       | 执行文档相关逻辑。                   |
| async function | `register.save_document(_: dict[str, Any]) -> dict[str, Any]`         | 保存文档相关逻辑。                   |
| async function | `register.save_document_as(args: dict[str, Any]) -> dict[str, Any]`   | 保存文档相关逻辑。                   |
| async function | `register.close_document(args: dict[str, Any]) -> dict[str, Any]`     | 执行文档相关逻辑。                   |
| async function | `register.list_layouts(_: dict[str, Any]) -> dict[str, Any]`          | 列出list\_layouts相关逻辑。        |
| async function | `register.set_current_layout(args: dict[str, Any]) -> dict[str, Any]` | 设置set\_current\_layout相关逻辑。 |

### `cad_mcp_server/tools/cad/edit.py`

| 类型             | 符号                                                               | 说明                    |
| -------------- | ---------------------------------------------------------------- | --------------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`         | 向工具注册表注册本模块提供的工具。     |
| async function | `register.hatch(args: dict[str, Any]) -> dict[str, Any]`         | 执行hatch相关逻辑。          |
| async function | `register.fillet_lines(args: dict[str, Any]) -> dict[str, Any]`  | 执行fillet\_lines相关逻辑。  |
| async function | `register.chamfer_lines(args: dict[str, Any]) -> dict[str, Any]` | 执行chamfer\_lines相关逻辑。 |

### `cad_mcp_server/tools/cad/entities.py`

| 类型             | 符号                                                               | 说明                |
| -------------- | ---------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`         | 向工具注册表注册本模块提供的工具。 |
| async function | `register.delete_entity(args: dict[str, Any]) -> dict[str, Any]` | 删除实体相关逻辑。         |
| async function | `register.move_entity(args: dict[str, Any]) -> dict[str, Any]`   | 执行实体相关逻辑。         |
| async function | `register.rotate_entity(args: dict[str, Any]) -> dict[str, Any]` | 执行实体相关逻辑。         |
| async function | `register.copy_entity(args: dict[str, Any]) -> dict[str, Any]`   | 执行实体相关逻辑。         |

### `cad_mcp_server/tools/cad/geometry.py`

| 类型             | 符号                                                                | 说明                     |
| -------------- | ----------------------------------------------------------------- | ---------------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`          | 向工具注册表注册本模块提供的工具。      |
| async function | `register.draw_line(args: dict[str, Any]) -> dict[str, Any]`      | 绘制draw\_line相关逻辑。      |
| async function | `register.draw_polyline(args: dict[str, Any]) -> dict[str, Any]`  | 绘制draw\_polyline相关逻辑。  |
| async function | `register.draw_circle(args: dict[str, Any]) -> dict[str, Any]`    | 绘制draw\_circle相关逻辑。    |
| async function | `register.draw_rectangle(args: dict[str, Any]) -> dict[str, Any]` | 绘制draw\_rectangle相关逻辑。 |
| async function | `register.draw_arc(args: dict[str, Any]) -> dict[str, Any]`       | 绘制draw\_arc相关逻辑。       |

### `cad_mcp_server/tools/cad/layers.py`

| 类型             | 符号                                                                   | 说明                |
| -------------- | -------------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`             | 向工具注册表注册本模块提供的工具。 |
| async function | `register.list_layers(_: dict[str, Any]) -> dict[str, Any]`          | 列出图层相关逻辑。         |
| async function | `register.create_layer(args: dict[str, Any]) -> dict[str, Any]`      | 创建图层相关逻辑。         |
| async function | `register.set_current_layer(args: dict[str, Any]) -> dict[str, Any]` | 设置图层相关逻辑。         |
| async function | `register.set_layer_props(args: dict[str, Any]) -> dict[str, Any]`   | 设置图层相关逻辑。         |
| async function | `register.set_entity_layer(args: dict[str, Any]) -> dict[str, Any]`  | 设置实体、图层相关逻辑。      |

### `cad_mcp_server/tools/cad/measure.py`

| 类型             | 符号                                                                         | 说明                |
| -------------- | -------------------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`                   | 向工具注册表注册本模块提供的工具。 |
| async function | `register.measure_distance(args: dict[str, Any]) -> dict[str, Any]`        | 执行测量相关逻辑。         |
| async function | `register.measure_polyline_length(args: dict[str, Any]) -> dict[str, Any]` | 执行测量相关逻辑。         |
| async function | `register.measure_area(args: dict[str, Any]) -> dict[str, Any]`            | 执行测量相关逻辑。         |

### `cad_mcp_server/tools/cad/query.py`

| 类型             | 符号                                                                  | 说明                        |
| -------------- | ------------------------------------------------------------------- | ------------------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`            | 向工具注册表注册本模块提供的工具。         |
| async function | `register.get_drawing_info(_: dict[str, Any]) -> dict[str, Any]`    | 获取get\_drawing\_info相关逻辑。 |
| async function | `register.list_entities(args: dict[str, Any]) -> dict[str, Any]`    | 列出实体相关逻辑。                 |
| async function | `register.get_entity(args: dict[str, Any]) -> dict[str, Any]`       | 获取实体相关逻辑。                 |
| async function | `register.select_by_window(args: dict[str, Any]) -> dict[str, Any]` | 执行select\_by\_window相关逻辑。 |

### `cad_mcp_server/tools/cad/resources.py`

| 类型             | 符号                                                               | 说明                       |
| -------------- | ---------------------------------------------------------------- | ------------------------ |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`         | 向工具注册表注册本模块提供的工具。        |
| async function | `register.list_linetypes(_: dict[str, Any]) -> dict[str, Any]`   | 列出list\_linetypes相关逻辑。   |
| async function | `register.list_text_styles(_: dict[str, Any]) -> dict[str, Any]` | 列出文字相关逻辑。                |
| async function | `register.list_dim_styles(_: dict[str, Any]) -> dict[str, Any]`  | 列出list\_dim\_styles相关逻辑。 |

### `cad_mcp_server/tools/cad/text_search.py`

| 类型             | 符号                                                             | 说明                |
| -------------- | -------------------------------------------------------------- | ----------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`       | 向工具注册表注册本模块提供的工具。 |
| async function | `register.search_text(args: dict[str, Any]) -> dict[str, Any]` | 搜索文字相关逻辑。         |

### `cad_mcp_server/tools/cad/view_export.py`

| 类型             | 符号                                                            | 说明                   |
| -------------- | ------------------------------------------------------------- | -------------------- |
| function       | `register(reg: ToolRegistry, bridge: CadBridge) -> None`      | 向工具注册表注册本模块提供的工具。    |
| async function | `register.zoom_extents(_: dict[str, Any]) -> dict[str, Any]`  | 缩放zoom\_extents相关逻辑。 |
| async function | `register.export_pdf(args: dict[str, Any]) -> dict[str, Any]` | 导出导出相关逻辑。            |

### `cad_mcp_server/tools/common.py`

| 类型       | 符号                                                                           | 说明                              | <br />                   |
| -------- | ---------------------------------------------------------------------------- | ------------------------------- | :----------------------- |
| function | \`\_tool\_error(error\_type: str, message: str, \*, details: dict\[str, Any] | None=None) -> dict\[str, Any]\` | 执行\_tool\_error相关逻辑。     |
| function | `text_result(text: str, *, is_error: bool, **extra: Any) -> dict[str, Any]`  | 执行文字相关逻辑。                       | <br />                   |
| function | `bridge_result(r, *, ok_text: str='ok') -> dict[str, Any]`                   | 执行CAD Bridge相关逻辑。               | <br />                   |
| function | \`exception\_result(exc: Exception, \*, request\_id: str                     | None=None) -> dict\[str, Any]\` | 执行exception\_result相关逻辑。 |

### `cad_mcp_server/tools/core.py`

| 类型       | 符号                                                  | 说明                     |
| -------- | --------------------------------------------------- | ---------------------- |
| function | `build_registry(bridge: CadBridge) -> ToolRegistry` | 构建build\_registry相关逻辑。 |

### `cad_mcp_server/tools/validation.py`

| 类型       | 符号                                                                                                    | 说明                     | <br />                |
| -------- | ----------------------------------------------------------------------------------------------------- | ---------------------- | :-------------------- |
| class    | `InvalidArguments`                                                                                    | 类型封装。                  | <br />                |
| function | `InvalidArguments.as_details(self) -> dict[str, Any]`                                                 | 执行as\_details相关逻辑。     | <br />                |
| function | `_req(args: dict[str, Any], key: str) -> Any`                                                         | 执行\_req相关逻辑。           | <br />                |
| function | \`get\_str(args: dict\[str, Any], key: str, \*, required: bool=True, allow\_empty: bool=False) -> str | None\`                 | 获取get\_str相关逻辑。       |
| function | \`get\_bool(args: dict\[str, Any], key: str, \*, required: bool=True) -> bool                         | None\`                 | 获取get\_bool相关逻辑。      |
| function | \`get\_int(args: dict\[str, Any], key: str, \*, required: bool=True) -> int                           | None\`                 | 获取get\_int相关逻辑。       |
| function | \`get\_float(args: dict\[str, Any], key: str, \*, required: bool=True) -> float                       | None\`                 | 获取get\_float相关逻辑。     |
| function | \`get\_str\_list(args: dict\[str, Any], key: str, \*, required: bool=True) -> list\[str]              | None\`                 | 获取get\_str\_list相关逻辑。 |
| function | `get_points_2d(args: dict[str, Any], key: str) -> list[tuple[float, float]]`                          | 获取get\_points\_2d相关逻辑。 | <br />                |

## Desktop GUI

### `cad_chat_desktop/__init__.py`

### `cad_chat_desktop/__main__.py`

### `cad_chat_desktop/agent_runtime.py`

| 类型       | 符号                                                                                        | 说明                                                     | <br />                              | <br />                          | <br />                                                          | <br />                          |
| -------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------ | :---------------------------------- | :------------------------------ | :-------------------------------------------------------------- | :------------------------------ |
| class    | `ToolEvent`                                                                               | 类型封装。                                                  | <br />                              | <br />                          | <br />                                                          | <br />                          |
| function | `_tool_map(tools: Iterable[BaseTool]) -> dict[str, BaseTool]`                             | 执行\_tool\_map相关逻辑。                                     | <br />                              | <br />                          | <br />                                                          | <br />                          |
| function | \`\_image\_path\_to\_data\_url(path: str) -> str                                          | None\`                                                 | 执行\_image\_path\_to\_data\_url相关逻辑。 | <br />                          | <br />                                                          | <br />                          |
| function | `_normalize_messages(messages: list[Any]) -> list[Any]`                                   | 执行\_normalize\_messages相关逻辑。                           | <br />                              | <br />                          | <br />                                                          | <br />                          |
| function | \`run\_tool\_calling\_chat(cfg: AppConfig, \*, user\_input: str, user\_images: list\[str] | None=None, tools: list\[BaseTool], history: list\[Any] | None=None, on\_event: EventSink     | None=None, confirm: ConfirmHook | None=None, max\_iters: int=0, max\_tool\_calls: int=0) -> str\` | 执行run\_tool\_calling\_chat相关逻辑。 |

### `cad_chat_desktop/app.py`

| 类型       | 符号                                                                                                                                         | 说明                                    |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------- |
| class    | `ChatWorker`                                                                                                                               | 类型封装。                                 |
| function | `ChatWorker.__init__(self, *, cfg: AppConfig, tools: list[BaseTool], history: list[Any], user_input: str, user_images: list[str]) -> None` | 初始化对象。                                |
| function | `ChatWorker.run(self) -> None`                                                                                                             | 执行run相关逻辑。                            |
| function | `ChatWorker.run._on_event(ev: ToolEvent) -> None`                                                                                          | 执行\_on\_event相关逻辑。                    |
| function | `ChatWorker.run._confirm(name: str, args: dict[str, Any]) -> bool`                                                                         | 执行\_confirm相关逻辑。                      |
| function | `ChatWorker.set_confirm_result(self, ok: bool) -> None`                                                                                    | 设置set\_confirm\_result相关逻辑。           |
| class    | `WorkflowWorker`                                                                                                                           | 类型封装。                                 |
| function | `WorkflowWorker.__init__(self, *, cfg: AppConfig, mcp: McpHttpClient, skill_id: str, inputs: dict[str, Any]) -> None`                      | 初始化对象。                                |
| function | `WorkflowWorker.run(self) -> None`                                                                                                         | 执行run相关逻辑。                            |
| function | `WorkflowWorker._render_template(self, tpl: Any, inputs: dict[str, Any]) -> Any`                                                           | 执行\_render\_template相关逻辑。             |
| function | `WorkflowWorker._confirm_if_needed(self, tool: str, args: dict[str, Any]) -> bool`                                                         | 执行\_confirm\_if\_needed相关逻辑。          |
| function | `WorkflowWorker.set_confirm_result(self, ok: bool) -> None`                                                                                | 设置set\_confirm\_result相关逻辑。           |
| class    | `HealthCheckWorker`                                                                                                                        | 类型封装。                                 |
| function | `HealthCheckWorker.__init__(self, *, cfg: AppConfig) -> None`                                                                              | 初始化对象。                                |
| function | `HealthCheckWorker.run(self) -> None`                                                                                                      | 执行run相关逻辑。                            |
| function | `HealthCheckWorker._check(self) -> dict[str, Any]`                                                                                         | 执行\_check相关逻辑。                        |
| class    | `App`                                                                                                                                      | 类型封装。                                 |
| function | `App.__init__(self) -> None`                                                                                                               | 初始化对象。                                |
| function | `App._resolve_history_path(self, raw: str) -> Path`                                                                                        | 执行\_resolve\_history\_path相关逻辑。       |
| function | `App.start(self) -> None`                                                                                                                  | 执行start相关逻辑。                          |
| function | `App.open_settings(self) -> None`                                                                                                          | 执行open\_settings相关逻辑。                 |
| function | `App.on_cad_profile_changed(self, profile: str) -> None`                                                                                   | 执行CAD相关逻辑。                            |
| function | `App.refresh_tools(self) -> None`                                                                                                          | 执行refresh\_tools相关逻辑。                 |
| function | `App.refresh_skills(self) -> None`                                                                                                         | 执行refresh\_skills相关逻辑。                |
| function | `App.on_send(self, text: str) -> None`                                                                                                     | 执行on\_send相关逻辑。                       |
| function | `App.run_workflow(self, skill_id: str, inputs_text: str) -> None`                                                                          | 执行run\_workflow相关逻辑。                  |
| function | `App.on_workflow_done(self, text: str) -> None`                                                                                            | 执行on\_workflow\_done相关逻辑。             |
| function | `App.on_workflow_failed(self, err: str) -> None`                                                                                           | 执行on\_workflow\_failed相关逻辑。           |
| function | `App.on_tool_event(self, s: str) -> None`                                                                                                  | 执行on\_tool\_event相关逻辑。                |
| function | `App.on_done(self, answer: str) -> None`                                                                                                   | 执行on\_done相关逻辑。                       |
| function | `App.on_failed(self, err: str) -> None`                                                                                                    | 执行on\_failed相关逻辑。                     |
| function | `App.clear_chat(self) -> None`                                                                                                             | 执行clear\_chat相关逻辑。                    |
| function | `App.on_confirm_request(self, s: str) -> None`                                                                                             | 执行on\_confirm\_request相关逻辑。           |
| function | `App.on_workflow_confirm_request(self, s: str) -> None`                                                                                    | 执行on\_workflow\_confirm\_request相关逻辑。 |
| function | `App.update_status(self, extra: str) -> None`                                                                                              | 更新update\_status相关逻辑。                 |
| function | `App._status_prefix(self) -> str`                                                                                                          | 执行\_status\_prefix相关逻辑。               |
| function | `App._status_prefix._fmt(v: Any) -> str`                                                                                                   | 执行\_fmt相关逻辑。                          |
| function | `App.check_health(self) -> None`                                                                                                           | 执行check\_health相关逻辑。                  |
| function | `App.on_health_done(self, result: object) -> None`                                                                                         | 执行on\_health\_done相关逻辑。               |
| function | `App.on_health_failed(self, err: str) -> None`                                                                                             | 执行on\_health\_failed相关逻辑。             |
| function | `App._format_health_text(self, r: dict[str, Any]) -> str`                                                                                  | 执行文字相关逻辑。                             |
| function | `App._format_health_text._fmt(v: Any) -> str`                                                                                              | 执行\_fmt相关逻辑。                          |
| function | `main() -> None`                                                                                                                           | 执行main相关逻辑。                           |

### `cad_chat_desktop/chat_history.py`

| 类型       | 符号                                                                                | 说明                           | <br />                     |
| -------- | --------------------------------------------------------------------------------- | ---------------------------- | :------------------------- |
| function | `_read_jsonl(path: Path) -> list[dict[str, Any]]`                                 | 执行\_read\_jsonl相关逻辑。         | <br />                     |
| function | `_write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None`             | 执行\_write\_jsonl相关逻辑。        | <br />                     |
| function | `append_record(path: Path, record: dict[str, Any], *, max_messages: int) -> None` | 执行append\_record相关逻辑。        | <br />                     |
| function | `clear_history(path: Path) -> None`                                               | 执行clear\_history相关逻辑。        | <br />                     |
| function | `load_records(path: Path, *, max_messages: int) -> list[dict[str, Any]]`          | 加载load\_records相关逻辑。         | <br />                     |
| function | \`record\_to\_message(record: dict\[str, Any]) -> Any                             | None\`                       | 执行record\_to\_message相关逻辑。 |
| function | `records_to_messages(records: list[dict[str, Any]]) -> list[Any]`                 | 执行records\_to\_messages相关逻辑。 | <br />                     |
| function | `record_to_display_text(record: dict[str, Any]) -> str`                           | 执行文字相关逻辑。                    | <br />                     |

### `cad_chat_desktop/config.py`

| 类型       | 符号                                                       | 说明                          |
| -------- | -------------------------------------------------------- | --------------------------- |
| function | `_load_toml(path: Path) -> dict[str, Any]`               | 执行\_load\_toml相关逻辑。         |
| function | `_dump_simple_toml(d: dict[str, Any]) -> str`            | 执行\_dump\_simple\_toml相关逻辑。 |
| class    | `AppConfig`                                              | 类型封装。                       |
| function | `AppConfig.default(cls) -> 'AppConfig'`                  | 执行default相关逻辑。              |
| function | `load_config(config_path: Path) -> AppConfig`            | 加载load\_config相关逻辑。         |
| function | `save_config(config_path: Path, cfg: AppConfig) -> None` | 保存save\_config相关逻辑。         |

### `cad_chat_desktop/llm_factory.py`

| 类型       | 符号                           | 说明                 |
| -------- | ---------------------------- | ------------------ |
| function | `create_llm(cfg: AppConfig)` | 创建create\_llm相关逻辑。 |

### `cad_chat_desktop/mcp_client.py`

| 类型       | 符号                                                                                            | 说明                              | <br />        |
| -------- | --------------------------------------------------------------------------------------------- | ------------------------------- | :------------ |
| class    | `McpClientInfo`                                                                               | MCP 相关类型封装。                     | <br />        |
| class    | `McpHttpClient`                                                                               | MCP 相关类型封装。                     | <br />        |
| function | `McpHttpClient.__init__(self, endpoint_url: str, *, timeout_seconds: float=30.0) -> None`     | 初始化对象。                          | <br />        |
| function | `McpHttpClient._meta(self) -> dict[str, Any]`                                                 | 执行\_meta相关逻辑。                   | <br />        |
| function | \`McpHttpClient.\_call(self, method: str, params: dict\[str, Any]                             | None=None) -> dict\[str, Any]\` | 执行\_call相关逻辑。 |
| function | `McpHttpClient._base_url(self) -> str`                                                        | 执行\_base\_url相关逻辑。              | <br />        |
| function | `McpHttpClient._http_get(self, path: str) -> dict[str, Any]`                                  | 执行\_http\_get相关逻辑。              | <br />        |
| function | `McpHttpClient.initialize(self) -> dict[str, Any]`                                            | 执行initialize相关逻辑。               | <br />        |
| function | `McpHttpClient.tools_list(self) -> list[dict[str, Any]]`                                      | 执行tools\_list相关逻辑。              | <br />        |
| function | `McpHttpClient.tools_call(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]` | 执行tools\_call相关逻辑。              | <br />        |
| function | `McpHttpClient.skills_list(self) -> list[dict[str, Any]]`                                     | 执行skills\_list相关逻辑。             | <br />        |
| function | `McpHttpClient.skills_get(self, skill_id: str) -> dict[str, Any]`                             | 执行skills\_get相关逻辑。              | <br />        |

### `cad_chat_desktop/mcp_tools.py`

| 类型       | 符号                                                                                  | 说明                                       |
| -------- | ----------------------------------------------------------------------------------- | ---------------------------------------- |
| function | `_py_type(schema: t.Any) -> t.Any`                                                  | 执行\_py\_type相关逻辑。                        |
| function | `_flatten_nested_array(value: t.Any) -> t.Any`                                      | 执行\_flatten\_nested\_array相关逻辑。          |
| function | `_make_array_flatten_validator(field_name: str)`                                    | 执行\_make\_array\_flatten\_validator相关逻辑。 |
| function | `_make_array_flatten_validator._v(v: t.Any) -> t.Any`                               | 执行\_v相关逻辑。                               |
| function | `build_args_model(tool_name: str, input_schema: dict) -> type[BaseModel]`           | 构建build\_args\_model相关逻辑。                |
| function | `to_langchain_tools(mcp: McpHttpClient, tools: list[dict]) -> list[StructuredTool]` | 执行to\_langchain\_tools相关逻辑。              |
| function | `to_langchain_tools._call_factory(tool_name: str)`                                  | 执行\_call\_factory相关逻辑。                   |
| function | `to_langchain_tools._call_factory._call(**kwargs: t.Any) -> t.Any`                  | 执行\_call相关逻辑。                            |

### `cad_chat_desktop/prompts.py`

### `cad_chat_desktop/runtime_env.py`

| 类型       | 符号                                              | 说明                               |
| -------- | ----------------------------------------------- | -------------------------------- |
| function | `ensure_python_supported() -> tuple[bool, str]` | 执行ensure\_python\_supported相关逻辑。 |

### `cad_chat_desktop/settings_dialog.py`

| 类型       | 符号                                                      | 说明                 |
| -------- | ------------------------------------------------------- | ------------------ |
| class    | `SettingsDialog`                                        | 类型封装。              |
| function | `SettingsDialog.__init__(self, cfg: AppConfig) -> None` | 初始化对象。             |
| function | `SettingsDialog.get_config(self) -> AppConfig`          | 获取get\_config相关逻辑。 |

### `cad_chat_desktop/ui_main_window.py`

| 类型       | 符号                                                                                 | 说明                                  |
| -------- | ---------------------------------------------------------------------------------- | ----------------------------------- |
| function | `_to_plain_html(text: str) -> str`                                                 | 执行\_to\_plain\_html相关逻辑。            |
| class    | `ChatMessageWidget`                                                                | 类型封装。                               |
| function | `ChatMessageWidget.__init__(self, *, role: str, text: str, ts: QDateTime) -> None` | 初始化对象。                              |
| class    | `MainWindow`                                                                       | 类型封装。                               |
| function | `MainWindow.__init__(self) -> None`                                                | 初始化对象。                              |
| function | `MainWindow._is_image_path(self, p: str) -> bool`                                  | 执行\_is\_image\_path相关逻辑。            |
| function | `MainWindow.add_images(self, paths: list[str]) -> None`                            | 添加add\_images相关逻辑。                  |
| function | `MainWindow.take_pending_images(self) -> list[str]`                                | 执行take\_pending\_images相关逻辑。        |
| function | `MainWindow._sync_attachments_ui(self) -> None`                                    | 执行\_sync\_attachments\_ui相关逻辑。      |
| function | `MainWindow._clear_images(self) -> None`                                           | 执行\_clear\_images相关逻辑。              |
| function | `MainWindow._on_pick_image(self) -> None`                                          | 执行\_on\_pick\_image相关逻辑。            |
| function | `MainWindow._on_toggle_right_panel(self, visible: bool) -> None`                   | 执行\_on\_toggle\_right\_panel相关逻辑。   |
| function | `MainWindow._on_send_clicked(self) -> None`                                        | 执行\_on\_send\_clicked相关逻辑。          |
| function | `MainWindow.append_chat(self, role: str, text: str) -> None`                       | 执行append\_chat相关逻辑。                 |
| function | `MainWindow.append_log(self, text: str) -> None`                                   | 执行append\_log相关逻辑。                  |
| function | `MainWindow.set_status(self, text: str) -> None`                                   | 设置set\_status相关逻辑。                  |
| function | `MainWindow.set_health_text(self, text: str) -> None`                              | 设置文字相关逻辑。                           |
| function | `MainWindow.set_tools(self, tools: list[dict[str, Any]]) -> None`                  | 设置set\_tools相关逻辑。                   |
| function | `MainWindow.set_skills(self, skills: list[dict[str, Any]]) -> None`                | 设置set\_skills相关逻辑。                  |
| function | `MainWindow._on_run_workflow_clicked(self) -> None`                                | 执行\_on\_run\_workflow\_clicked相关逻辑。 |
| function | `MainWindow.resizeEvent(self, event) -> None`                                      | 执行resizeEvent相关逻辑。                  |
| function | `MainWindow._schedule_chat_size_sync(self, *, scroll_to_bottom: bool) -> None`     | 执行\_schedule\_chat\_size\_sync相关逻辑。 |
| function | `MainWindow._run_chat_size_sync(self) -> None`                                     | 执行\_run\_chat\_size\_sync相关逻辑。      |
| function | `MainWindow._measure_chat_widget_size(self, widget: QWidget, width: int) -> QSize` | 执行测量相关逻辑。                           |
| function | `MainWindow._sync_chat_item_sizes(self) -> None`                                   | 执行\_sync\_chat\_item\_sizes相关逻辑。    |
| function | `MainWindow.eventFilter(self, obj, event) -> bool`                                 | 执行eventFilter相关逻辑。                  |
| function | `MainWindow.dragEnterEvent(self, event) -> None`                                   | 执行dragEnterEvent相关逻辑。               |
| function | `MainWindow.dropEvent(self, event) -> None`                                        | 执行dropEvent相关逻辑。                    |
| function | `MainWindow._on_chat_context_menu(self, pos) -> None`                              | 执行\_on\_chat\_context\_menu相关逻辑。    |
| function | `MainWindow.clear_chat(self) -> None`                                              | 执行clear\_chat相关逻辑。                  |
| function | `MainWindow.set_busy(self, busy: bool) -> None`                                    | 设置set\_busy相关逻辑。                    |
| function | `MainWindow.set_cad_profile(self, profile: str) -> None`                           | 设置CAD相关逻辑。                          |
| function | `MainWindow._on_cad_profile_changed(self, _: int) -> None`                         | 执行CAD相关逻辑。                          |

## FreeCAD Workbench

### `cad_freecad_workbench/CadMcpWorkbench/Init.py`

### `cad_freecad_workbench/CadMcpWorkbench/InitGui.py`

| 类型       | 符号                                          | 说明                  |
| -------- | ------------------------------------------- | ------------------- |
| class    | `CadMcpWorkbench`                           | CAD、MCP 相关类型封装。     |
| function | `CadMcpWorkbench.Initialize(self) -> None`  | 执行Initialize相关逻辑。   |
| function | `CadMcpWorkbench.Activated(self) -> None`   | 执行Activated相关逻辑。    |
| function | `CadMcpWorkbench.GetClassName(self) -> str` | 执行GetClassName相关逻辑。 |

### `cad_freecad_workbench/CadMcpWorkbench/panel.py`

| 类型       | 符号                                                    | 说明                   |
| -------- | ----------------------------------------------------- | -------------------- |
| function | `_qt()`                                               | 执行\_qt相关逻辑。          |
| function | `ensure_dock() -> None`                               | 执行ensure\_dock相关逻辑。  |
| class    | `CadMcpDock`                                          | CAD、MCP 相关类型封装。      |
| function | `CadMcpDock.__new__(cls)`                             | 执行\_\_new\_\_相关逻辑。   |
| class    | `CadMcpDock.__new__._Dock`                            | 类型封装。                |
| function | `CadMcpDock.__new__._Dock.__init__(self) -> None`     | 初始化对象。               |
| function | `CadMcpDock.__new__._Dock.on_tick(self) -> None`      | 执行on\_tick相关逻辑。      |
| function | `CadMcpDock.__new__._Dock.on_summary(self) -> None`   | 执行on\_summary相关逻辑。   |
| function | `CadMcpDock.__new__._Dock.on_selection(self) -> None` | 执行on\_selection相关逻辑。 |

### `cad_freecad_workbench/CadMcpWorkbench/server/__init__.py`

### `cad_freecad_workbench/CadMcpWorkbench/server/auth.py`

| <br />   | 类型                                 | 符号                          | 说明                    |
| :------- | ---------------------------------- | --------------------------- | --------------------- |
| function | \`is\_authorized(auth\_header: str | None, token: str) -> bool\` | 执行is\_authorized相关逻辑。 |

### `cad_freecad_workbench/CadMcpWorkbench/server/freecad_ops.py`

| 类型       | 符号                                                               | 说明                         | <br />                              |
| -------- | ---------------------------------------------------------------- | -------------------------- | :---------------------------------- |
| function | `_err(msg: str) -> dict[str, Any]`                               | 执行\_err相关逻辑。               | <br />                              |
| function | \`\_bounds\_from\_obj(obj: Any) -> dict\[str, Any]               | None\`                     | 执行\_bounds\_from\_obj相关逻辑。          |
| function | \`\_shape\_stats(obj: Any) -> dict\[str, Any]                    | None\`                     | 执行\_shape\_stats相关逻辑。               |
| function | `_props(obj: Any) -> dict[str, Any]`                             | 执行\_props相关逻辑。             | <br />                              |
| function | `health() -> dict[str, Any]`                                     | 执行health相关逻辑。              | <br />                              |
| function | `list_documents() -> dict[str, Any]`                             | 列出list\_documents相关逻辑。     | <br />                              |
| function | `get_active_document() -> dict[str, Any]`                        | 获取文档相关逻辑。                  | <br />                              |
| function | `get_drawing_info() -> dict[str, Any]`                           | 获取get\_drawing\_info相关逻辑。  | <br />                              |
| function | `list_entities(params: dict[str, Any]) -> dict[str, Any]`        | 列出实体相关逻辑。                  | <br />                              |
| function | `get_entities(body: dict[str, Any]) -> dict[str, Any]`           | 获取实体相关逻辑。                  | <br />                              |
| function | `get_document_summary() -> dict[str, Any]`                       | 获取文档相关逻辑。                  | <br />                              |
| function | `get_document_tree() -> dict[str, Any]`                          | 获取文档相关逻辑。                  | <br />                              |
| function | `list_linetypes() -> dict[str, Any]`                             | 列出list\_linetypes相关逻辑。     | <br />                              |
| function | `list_text_styles() -> dict[str, Any]`                           | 列出文字相关逻辑。                  | <br />                              |
| function | `list_dim_styles() -> dict[str, Any]`                            | 列出list\_dim\_styles相关逻辑。   | <br />                              |
| function | \`get\_layout\_info(name: str                                    | None) -> dict\[str, Any]\` | 获取get\_layout\_info相关逻辑。            |
| function | `search_text(params: dict[str, Any]) -> dict[str, Any]`          | 搜索文字相关逻辑。                  | <br />                              |
| function | `search_text._match(s: str) -> bool`                             | 执行\_match相关逻辑。             | <br />                              |
| function | `list_blocks() -> dict[str, Any]`                                | 列出块相关逻辑。                   | <br />                              |
| function | `get_block_definition(params: dict[str, Any]) -> dict[str, Any]` | 获取块相关逻辑。                   | <br />                              |
| function | \`\_matrix4x4\_from\_placement(obj: Any) -> list\[list\[float]]  | None\`                     | 执行\_matrix4x4\_from\_placement相关逻辑。 |
| function | `expand_block_reference(body: dict[str, Any]) -> dict[str, Any]` | 展开块相关逻辑。                   | <br />                              |
| function | `select_by_window(body: dict[str, Any]) -> dict[str, Any]`       | 执行select\_by\_window相关逻辑。  | <br />                              |
| function | `measure_distance(body: dict[str, Any]) -> dict[str, Any]`       | 执行测量相关逻辑。                  | <br />                              |
| function | `measure_entity(body: dict[str, Any]) -> dict[str, Any]`         | 执行测量、实体相关逻辑。               | <br />                              |

### `cad_freecad_workbench/CadMcpWorkbench/server/http_server.py`

| 类型       | 符号                                                                                                   | 说明                        | <br />              |
| -------- | ---------------------------------------------------------------------------------------------------- | ------------------------- | :------------------ |
| class    | `_ThreadingHttpServer`                                                                               | 类型封装。                     | <br />              |
| function | `_to_scalar_dict(qs: dict[str, list[str]]) -> dict[str, Any]`                                        | 执行\_to\_scalar\_dict相关逻辑。 | <br />              |
| function | `start_server(*, host: str, port: int, token: str) -> tuple[_ThreadingHttpServer, threading.Thread]` | 执行start\_server相关逻辑。      | <br />              |
| class    | `start_server.Handler`                                                                               | 类型封装。                     | <br />              |
| function | \`start\_server.Handler.\_read\_json(self) -> dict\[str, Any]                                        | None\`                    | 执行\_read\_json相关逻辑。 |
| function | `start_server.Handler._write(self, status: int, obj: dict[str, Any]) -> None`                        | 执行\_write相关逻辑。            | <br />              |
| function | `start_server.Handler.do_GET(self) -> None`                                                          | 执行do\_GET相关逻辑。            | <br />              |
| function | `start_server.Handler.do_POST(self) -> None`                                                         | 执行do\_POST相关逻辑。           | <br />              |
| function | `start_server.Handler.log_message(self, format: str, *args: Any) -> None`                            | 执行log\_message相关逻辑。       | <br />              |

### `cad_freecad_workbench/CadMcpWorkbench/server/log_buffer.py`

| 类型       | 符号                                       | 说明            |
| -------- | ---------------------------------------- | ------------- |
| function | `append(message: str) -> None`           | 执行append相关逻辑。 |
| function | `drain(max_items: int=200) -> list[str]` | 执行drain相关逻辑。  |

### `cad_freecad_workbench/CadMcpWorkbench/server/routes.py`

| <br />   | <br />                                                                             | 类型                      | 符号                                                  | 说明            |
| :------- | :--------------------------------------------------------------------------------- | ----------------------- | --------------------------------------------------- | ------------- |
| function | \`handle(method: str, path: str, \*, query: dict\[str, Any], body: dict\[str, Any] | None, auth\_header: str | None, token: str) -> tuple\[int, dict\[str, Any]]\` | 执行handle相关逻辑。 |

### `cad_freecad_workbench/CadMcpWorkbench/server/runtime.py`

| 类型       | 符号                             | 说明                     |
| -------- | ------------------------------ | ---------------------- |
| class    | `ServerConfig`                 | 类型封装。                  |
| function | `get_config() -> ServerConfig` | 获取get\_config相关逻辑。     |
| function | `ensure_started() -> None`     | 执行ensure\_started相关逻辑。 |
| function | `is_running() -> bool`         | 执行is\_running相关逻辑。     |
| function | `stop() -> None`               | 执行stop相关逻辑。            |

## AutoCAD 插件（C#）

### `cad_autocad_plugin/src/CadMcpPlugin/CadMcpCommands.cs`

| 类型     | 声明                                   | 说明                |
| ------ | ------------------------------------ | ----------------- |
| class  | `public sealed class CadMcpCommands` | CAD、MCP 相关类型封装。   |
| member | `public void TestStatus()`           | 执行TestStatus相关逻辑。 |
| member | `public void UiTest()`               | 执行UiTest相关逻辑。     |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Batch.cs`

| 类型     | 声明                                                                           | 说明           |
| ------ | ---------------------------------------------------------------------------- | ------------ |
| class  | `public static partial class CadOps`                                         | CAD 相关类型封装。  |
| member | `public static Dictionary<string, object> Batch(bool atomic, object opsObj)` | 执行Batch相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Blocks.cs`

| 类型     | 声明                                                                                                                                           | 说明          |
| ------ | -------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| class  | `public static partial class CadOps`                                                                                                         | CAD 相关类型封装。 |
| member | `public static Dictionary<string, object> ListBlocks()`                                                                                      | 执行块相关逻辑。    |
| member | `public static Dictionary<string, object> InsertBlock(string blockName, double x, double y, double scale, double rotationDeg, string layer)` | 执行块相关逻辑。    |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.BlocksInspect.cs`

| 类型     | 声明                                                                                                                                                                     | 说明          |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| class  | `public static partial class CadOps`                                                                                                                                   | CAD 相关类型封装。 |
| member | `public static Dictionary<string, object> GetBlockDefinition(NameValueCollection qs)`                                                                                  | 执行块相关逻辑。    |
| member | `public static Dictionary<string, object> ExpandBlockReference(string entityId, int depth, bool includeGeometry, int maxEntities, bool includeLocal, bool includeWcs)` | 执行块相关逻辑。    |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.cs`

| 类型     | 声明                                                                                                                                                                | 说明                   |
| ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------- |
| class  | `public static partial class CadOps`                                                                                                                              | CAD 相关类型封装。          |
| member | `public static Dictionary<string, object> Health()`                                                                                                               | 执行Health相关逻辑。        |
| member | `public static Dictionary<string, object> ListDocuments()`                                                                                                        | 执行ListDocuments相关逻辑。 |
| member | `public static Dictionary<string, object> AddText(double x, double y, string text, double height, double rotationDeg, string layer)`                              | 执行文字相关逻辑。            |
| member | `public static Dictionary<string, object> AddDimension(double x1, double y1, double x2, double y2, double offset, string mode, double? textHeight, string layer)` | 执行标注相关逻辑。            |
| member | `public static Dictionary<string, object> ZoomExtents()`                                                                                                          | 执行ZoomExtents相关逻辑。   |
| member | `public static Dictionary<string, object> ExportPdf(string outputPath, string layout)`                                                                            | 执行导出相关逻辑。            |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.DocumentData.cs`

| 类型     | 声明                                                                                 | 说明                   |
| ------ | ---------------------------------------------------------------------------------- | -------------------- |
| class  | `public static partial class CadOps`                                               | CAD 相关类型封装。          |
| member | `public static Dictionary<string, object> GetDocumentSummary()`                    | 执行文档相关逻辑。            |
| member | `public static Dictionary<string, object> GetDocumentTree(NameValueCollection qs)` | 执行文档相关逻辑。            |
| member | `public static Dictionary<string, object> GetLayoutInfo(string name)`              | 执行GetLayoutInfo相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Documents.cs`

| 类型     | 声明                                                                                    | 说明                      |
| ------ | ------------------------------------------------------------------------------------- | ----------------------- |
| class  | `public static partial class CadOps`                                                  | CAD 相关类型封装。             |
| member | `public static Dictionary<string, object> GetActiveDocument()`                        | 执行文档相关逻辑。               |
| member | `public static Dictionary<string, object> ActivateDocument(string name, string path)` | 执行文档相关逻辑。               |
| member | `public static Dictionary<string, object> NewDocument(string template)`               | 执行文档相关逻辑。               |
| member | `public static Dictionary<string, object> SaveDocument()`                             | 执行文档相关逻辑。               |
| member | `public static Dictionary<string, object> SaveDocumentAs(string outputPath)`          | 执行文档相关逻辑。               |
| member | `public static Dictionary<string, object> CloseActiveDocument(bool? saveChanges)`     | 执行文档相关逻辑。               |
| member | `public static Dictionary<string, object> ListLayouts()`                              | 执行ListLayouts相关逻辑。      |
| member | `public static Dictionary<string, object> SetCurrentLayout(string name)`              | 执行SetCurrentLayout相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Edit.cs`

| 类型     | 声明                                                                                                                                                    | 说明                  |
| ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------- |
| class  | `public static partial class CadOps`                                                                                                                  | CAD 相关类型封装。         |
| member | `public static Dictionary<string, object> Hatch(string boundaryEntityId, string pattern, double scale, double angleDeg, int? colorAci, string layer)` | 执行Hatch相关逻辑。        |
| member | `public static Dictionary<string, object> FilletLines(string line1EntityId, string line2EntityId, double radius, bool trim)`                          | 执行FilletLines相关逻辑。  |
| member | `public static Dictionary<string, object> ChamferLines(string line1EntityId, string line2EntityId, double d1Dist, double d2Dist, bool trim)`          | 执行ChamferLines相关逻辑。 |
| member | `public static Dictionary<string, object> Undo(int steps)`                                                                                            | 执行Undo相关逻辑。         |
| member | `public static Dictionary<string, object> Redo(int steps)`                                                                                            | 执行Redo相关逻辑。         |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Entities.cs`

| 类型     | 声明                                                                                                                    | 说明          |
| ------ | --------------------------------------------------------------------------------------------------------------------- | ----------- |
| class  | `public static partial class CadOps`                                                                                  | CAD 相关类型封装。 |
| member | `public static Dictionary<string, object> DeleteEntity(string entityId)`                                              | 执行实体相关逻辑。   |
| member | `public static Dictionary<string, object> MoveEntity(string entityId, double dx, double dy)`                          | 执行实体相关逻辑。   |
| member | `public static Dictionary<string, object> RotateEntity(string entityId, double baseX, double baseY, double angleDeg)` | 执行实体相关逻辑。   |
| member | `public static Dictionary<string, object> CopyEntity(string entityId, double dx, double dy)`                          | 执行实体相关逻辑。   |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Geometry.cs`

| 类型     | 声明                                                                                                                                                        | 说明                   |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------- |
| class  | `public static partial class CadOps`                                                                                                                      | CAD 相关类型封装。          |
| member | `public static Dictionary<string, object> DrawLine(double x1, double y1, double x2, double y2, string layer)`                                             | 执行DrawLine相关逻辑。      |
| member | `public static Dictionary<string, object> DrawPolyline(List<Point2d> points, bool closed, string layer)`                                                  | 执行DrawPolyline相关逻辑。  |
| member | `public static Dictionary<string, object> DrawCircle(double centerX, double centerY, double radius, string layer)`                                        | 执行DrawCircle相关逻辑。    |
| member | `public static Dictionary<string, object> DrawArc(double centerX, double centerY, double radius, double startAngleDeg, double endAngleDeg, string layer)` | 执行DrawArc相关逻辑。       |
| member | `public static Dictionary<string, object> DrawRectangle(double x, double y, double width, double height, double rotationDeg, string layer)`               | 执行DrawRectangle相关逻辑。 |
| member | `public static Dictionary<string, object> DrawPolyline(List<Point2d> points, List<double> bulges, bool closed, string layer)`                             | 执行DrawPolyline相关逻辑。  |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Layers.cs`

| 类型     | 声明                                                                                                    | 说明           |
| ------ | ----------------------------------------------------------------------------------------------------- | ------------ |
| class  | `public static partial class CadOps`                                                                  | CAD 相关类型封装。  |
| member | `public static Dictionary<string, object> ListLayers()`                                               | 执行图层相关逻辑。    |
| member | `public static Dictionary<string, object> CreateLayer(string name, int? colorAci, string linetype)`   | 执行图层相关逻辑。    |
| member | `public static Dictionary<string, object> SetCurrentLayer(string name)`                               | 执行图层相关逻辑。    |
| member | `public static Dictionary<string, object> SetLayerProps(string name, int? colorAci, string linetype)` | 执行图层相关逻辑。    |
| member | `public static Dictionary<string, object> SetEntityLayer(string entityId, string layer)`              | 执行实体、图层相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Measure.cs`

| 类型     | 声明                                                                                                     | 说明           |
| ------ | ------------------------------------------------------------------------------------------------------ | ------------ |
| class  | `public static partial class CadOps`                                                                   | CAD 相关类型封装。  |
| member | `public static Dictionary<string, object> MeasureDistance(double x1, double y1, double x2, double y2)` | 执行测量相关逻辑。    |
| member | `public static Dictionary<string, object> MeasureEntity(string entityId, string kind)`                 | 执行测量、实体相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Query.cs`

| 类型     | 声明                                                                                                                 | 说明                    |
| ------ | ------------------------------------------------------------------------------------------------------------------ | --------------------- |
| class  | `public static partial class CadOps`                                                                               | CAD 相关类型封装。           |
| member | `public static Dictionary<string, object> GetDrawingInfo()`                                                        | 执行GetDrawingInfo相关逻辑。 |
| member | `public static Dictionary<string, object> ListEntities(NameValueCollection qs)`                                    | 执行实体相关逻辑。             |
| member | `public static Dictionary<string, object> GetEntities(object idsObj, bool includeGeometry)`                        | 执行实体相关逻辑。             |
| member | `public static Dictionary<string, object> SelectByWindow(double x1, double y1, double x2, double y2, string mode)` | 执行SelectByWindow相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.Resources.cs`

| 类型     | 声明                                                          | 说明                   |
| ------ | ----------------------------------------------------------- | -------------------- |
| class  | `public static partial class CadOps`                        | CAD 相关类型封装。          |
| member | `public static Dictionary<string, object> ListLinetypes()`  | 执行ListLinetypes相关逻辑。 |
| member | `public static Dictionary<string, object> ListTextStyles()` | 执行文字相关逻辑。            |
| member | `public static Dictionary<string, object> ListDimStyles()`  | 执行ListDimStyles相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/CadOps.TextSearch.cs`

| 类型     | 声明                                                                            | 说明          |
| ------ | ----------------------------------------------------------------------------- | ----------- |
| class  | `public static partial class CadOps`                                          | CAD 相关类型封装。 |
| member | `public static Dictionary<string, object> SearchText(NameValueCollection qs)` | 执行文字相关逻辑。   |

### `cad_autocad_plugin/src/CadMcpPlugin/ExtensionEntry.cs`

_未检测到 public 成员声明（或文件为内部实现）。_

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Batch.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Blocks.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.BlocksInspect.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Diagnostics.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.DocumentData.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Documents.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Edit.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Entities.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Geometry.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Layers.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Measure.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Query.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.Resources.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.TextSearch.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpRoutes.ViewExport.cs`

| 类型    | 声明                                       | 说明    |
| ----- | ---------------------------------------- | ----- |
| class | `public sealed partial class HttpServer` | 类型封装。 |

### `cad_autocad_plugin/src/CadMcpPlugin/HttpServer.cs`

| 类型     | 声明                                       | 说明                |
| ------ | ---------------------------------------- | ----------------- |
| class  | `public sealed partial class HttpServer` | 类型封装。             |
| member | `public HttpServer()`                    | 执行HttpServer相关逻辑。 |
| member | `public void Start()`                    | 执行Start相关逻辑。      |
| member | `public void Stop()`                     | 执行Stop相关逻辑。       |

### `cad_autocad_plugin/src/CadMcpPlugin/JsonUtil.cs`

| 类型     | 声明                                                                 | 说明                |
| ------ | ------------------------------------------------------------------ | ----------------- |
| class  | `public static class JsonUtil`                                     | 类型封装。             |
| member | `public static Dictionary<string, object> ReadObject(Stream body)` | 执行ReadObject相关逻辑。 |
| member | `public static string Write(object obj)`                           | 执行Write相关逻辑。      |
| member | `public static Dictionary<string, object> Obj(params object[] kv)` | 执行Obj相关逻辑。        |

### `cad_autocad_plugin/src/CadMcpPlugin/PdfPlot.cs`

| 类型     | 声明                                                                                 | 说明               |
| ------ | ---------------------------------------------------------------------------------- | ---------------- |
| class  | `public static class PdfPlot`                                                      | 类型封装。            |
| member | `public static void PlotToPdf(Document doc, string outputPath, string layoutName)` | 执行PlotToPdf相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/PluginConfig.cs`

| 类型     | 声明                                                     | 说明                   |
| ------ | ------------------------------------------------------ | -------------------- |
| class  | `public sealed class PluginConfig`                     | 类型封装。                |
| member | `public string Token { get; set; } = "";`              | <br />               |
| member | `public int Port { get; set; } = 56100;`               | <br />               |
| member | `public string ExportWhitelistDir { get; set; } = "";` | <br />               |
| member | `public static PluginConfig Load()`                    | 执行Load相关逻辑。          |
| member | `public bool IsPathAllowed(string path)`               | 执行IsPathAllowed相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/PluginDiag.cs`

| 类型     | 声明                                                         | 说明                           |
| ------ | ---------------------------------------------------------- | ---------------------------- |
| class  | `public static class PluginDiag`                           | 类型封装。                        |
| member | `public static string LogFilePath`                         | <br />                       |
| member | `public static void Log(string message)`                   | 执行Log相关逻辑。                   |
| member | `public static void TryWriteToCommandLine(string message)` | 执行TryWriteToCommandLine相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/PluginEntry.cs`

| 类型     | 声明                                                        | 说明                |
| ------ | --------------------------------------------------------- | ----------------- |
| class  | `public sealed class PluginEntry : IExtensionApplication` | 类型封装。             |
| member | `public void Initialize()`                                | 执行Initialize相关逻辑。 |
| member | `public void Terminate()`                                 | 执行Terminate相关逻辑。  |

### `cad_autocad_plugin/src/CadMcpPlugin/StatusManager.cs`

| 类型     | 声明                                                                                          | 说明                            |
| ------ | ------------------------------------------------------------------------------------------- | ----------------------------- |
| class  | `public sealed class StatusChangedEventArgs : EventArgs`                                    | 类型封装。                         |
| member | `public string CurrentTaskName { get; private set; }`                                       | <br />                        |
| member | `public int Progress { get; private set; }`                                                 | <br />                        |
| member | `public string StatusMessage { get; private set; }`                                         | <br />                        |
| member | `public StatusChangedEventArgs(string currentTaskName, int progress, string statusMessage)` | 执行StatusChangedEventArgs相关逻辑。 |
| class  | `public sealed class StatusManager`                                                         | 类型封装。                         |
| member | `public static StatusManager Instance`                                                      | <br />                        |
| member | `public event EventHandler<StatusChangedEventArgs> StatusChangedEvent;`                     | <br />                        |
| member | `public void SetStatus(string taskName, int progress, string message)`                      | 执行SetStatus相关逻辑。              |

### `cad_autocad_plugin/src/CadMcpPlugin/StatusPalette.cs`

| 类型     | 声明                                                                                                         | 说明                          |
| ------ | ---------------------------------------------------------------------------------------------------------- | --------------------------- |
| class  | `public static class StatusPalette`                                                                        | 类型封装。                       |
| member | `public static void Show()`                                                                                | 执行Show相关逻辑。                 |
| member | `public static void AddStatusCard(DateTime ts, string taskName, int progress, string message)`             | 执行AddStatusCard相关逻辑。        |
| member | `public StatusPanelControl()`                                                                              | 执行StatusPanelControl相关逻辑。   |
| member | `public void AddCard(DateTime ts, string taskName, int progress, string message)`                          | 执行AddCard相关逻辑。              |
| member | `public static StatusLevel Detect(string taskName, string message, int progress)`                          | 执行Detect相关逻辑。               |
| member | `public StatusCardControl(DateTime ts, string taskName, int progress, string message, StatusLevel level)`  | 执行StatusCardControl相关逻辑。    |
| member | `public string TaskName`                                                                                   | <br />                      |
| member | `public int Progress`                                                                                      | <br />                      |
| member | `public void UpdateContent(DateTime ts, string taskName, int progress, string message, StatusLevel level)` | 执行UpdateContent相关逻辑。        |
| member | `public void UpdateLayoutForWidth(int width)`                                                              | 执行UpdateLayoutForWidth相关逻辑。 |
| member | `public int Value`                                                                                         | <br />                      |
| member | `public Color AccentColor { get; set; }`                                                                   | <br />                      |
| member | `public Color TrackColor { get; set; }`                                                                    | <br />                      |
| member | `public ProgressBarEx()`                                                                                   | 执行ProgressBarEx相关逻辑。        |

### `cad_autocad_plugin/src/CadMcpPlugin/Util.cs`

| 类型     | 声明                                                     | 说明           |
| ------ | ------------------------------------------------------ | ------------ |
| class  | `public static class Util`                             | 类型封装。        |
| member | `public static int Clamp(int value, int min, int max)` | 执行Clamp相关逻辑。 |

### `cad_autocad_plugin/src/CadMcpPlugin/WorkItem.cs`

| 类型     | 声明                                                     | 说明               |
| ------ | ------------------------------------------------------ | ---------------- |
| class  | `public sealed class WorkItem`                         | 类型封装。            |
| member | `public Func<object> Run { get; }`                     | <br />           |
| member | `public TaskCompletionSource<object> Tcs { get; }`     | <br />           |
| member | `public WorkItem(Func<object> run)`                    | 执行WorkItem相关逻辑。  |
| class  | `public static class WorkQueue`                        | 类型封装。            |
| member | `public static Task<object> Enqueue(Func<object> run)` | 执行Enqueue相关逻辑。   |
| member | `public static void DrainOnce(int max = 16)`           | 执行DrainOnce相关逻辑。 |

## 技能协同与导入

| 文件                                        | 关键符号                                                                                                                                                          | 职责                                                        |
| ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- |
| `cad_mcp_server/skills/models.py`         | `KNOWN_REQUIRE_KINDS`, `SkillRequirement`, `SkillRouting`, `SkillAgentPolicy`, `SkillDef.body/requires/routing/agent/origin`                                  | 技能数据模型；`KNOWN_REQUIRE_KINDS` 与桌面端枚举由门 A9 绑住               |
| `cad_mcp_server/skills/store.py`          | `SkillsStore.load(roots, state_path)`, `list`/`list_all`, `reload`, `build_def`, `split_frontmatter`, `parse_skill_md`, `KNOWN_MD_KEYS`, `_under_managed_dir` | 多根目录装配：`*.toml` 与 `**/SKILL.md` 并存，后载入的根同名胜出；停用与卸载目录在这里落地 |
| `cad_mcp_server/skills/package_import.py` | `import_package`, `_entries_from_zip`, `_validate_workflow`, `_validate_compute`, `_write_package`                                                            | 整包上传：files/zip 两种形态、包内引用实存校验、暂存目录 + 两次改名                  |
| `cad_mcp_server/skills/lifecycle.py`      | `read_disabled`, `write_disabled`, `set_disabled`, `uninstall`, `removed_root`                                                                                | 技能包按插件管理：停用名单落盘、导入包移到 `.removed/`、内置包不许删文件                |
| `cad_mcp_server/skills/importer.py`       | `import_skill`, `SkillImportError(status, type_, message, details)`                                                                                           | 导入校验：开关、尺寸、扩展名、id 正则、路径不越根、先解析后落盘、原子改名                    |
| `cad_mcp_server/app.py`                   | `_skill_roots`, `_skill_prompt_text`, `prompts/list`, `prompts/get`, `POST /skills/import`, `/health.user_skills_*`                                           | 对外协议面；零新增 MCP 工具（`tools/list` 仍 53）                       |
| `cad_chat_desktop/drawing_checklist.py`   | `SUPPORTED_KINDS`, `normalize_tool_result`, `build_trace`, `expected_from`, `normalize_item`, `diff`, `render_missing_note`                                   | 确定性「清单 vs 实际调用轨迹」做差；不改写模型文本                               |
| `cad_chat_desktop/skills_runtime.py`      | `parse_mention`, `match_skill`, `render_skill_prompt`, `subset_tools`, `reviewer_tools`, `BUILDER_FLOOR`, `REVIEWER_READONLY`, `FORBIDDEN_TOOLS`              | 桌面端技能运行态：话术 @点名、关键词路由、注入、按阶段收窄                            |
| `cad_chat_desktop/skill_management.py`    | `read_package`, `find_pack_root`, `PACKAGE_SUFFIXES`                                                                                                          | 整包导入的本地读盘侧：目录/zip 读成请求体，读盘只在后台线程                          |
| `cad_chat_desktop/agent_orchestrator.py`  | `run_phases`, `_parse_plan`, `_merge_checklist`                                                                                                               | 规划→执行→复核三次独立请求，各自全新 messages                              |
| `cad_chat_desktop/agent_runtime.py`       | `run_tool_calling_chat(system_prompt_extra, checklist, agent, deadline_seconds)`, `TurnResult.trace/missing`                                                  | 单阶段与阶段共用回路；技能提示是追加不是替换                                    |
| `cad_chat_desktop/settings_dialog.py`     | `cb_agent_mode`, `sp_llm_timeout`, `sp_*_deadline`                                                                                                            | 协同模式与五项时限可在界面改                                            |

几何与坐标计算工具（`calc.*`）：

| 文件                                         | 关键符号                                                                                                                                                                                                                                                                                                                                              | 职责                                                                                       |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `cad_mcp_server/tools/compute/geo_math.py` | `line_line`、`circle_circle`、`arc_arc_intersect`、`arc_from_bulge`、`arc_closure`、`poly_metrics`、`Chain`、`miter_offset`、`fillet_solutions`、`tangents_between_circles`、`transform_points`、`fit_line`/`fit_circle`、`section_props`、`unit_convert`/`round_to`、`similarity_fit`、`setout_point`、`traverse`、`gauss_forward`/`gauss_inverse`、`meridian_arc` | 全部图元/坐标算术的**唯一实现处**：只接数字元组，失败一律抛 `safe_math.CalcError`（不再造第二种异常），几何无解返回空解加原因             |
| `cad_mcp_server/tools/compute/geo.py`      | `_tool`、`_clean`、`_num`、`_xy`、`_pts`、`_exactly_one`/`_pick_one_key`、`_done`、`_register_*`（十族）                                                                                                                                                                                                                                                     | 33 个 MCP 工具的注册与**形状宽容的唯一一处**：入参回显、`*_applied` 生效值、中文点名式错误、无解回 `ok:true`+判据数字             |
| `cad_mcp_server/tool_registry.py`          | `CALC_TOOLS`、`GEOMETRY_COMPUTE_TOOLS`、`COMPUTE_TOOLS`、`BACKEND_INDEPENDENT_TOOLS`、`annotations_for`                                                                                                                                                                                                                                               | 计算类名单**只在这一处**定义（READ\_ONLY 与能力豁免都由它拼），并给这批工具标 `openWorldHint: false`                    |
| `cad_chat_desktop/app.py`                  | `inert_tools_from`、`write_tools_from`                                                                                                                                                                                                                                                                                                             | 从同一份服务端 annotations 推「不碰外部世界」那批，装配时刻与写类判定同源；技能收窄时交给 `subset_tools(extra_read_only=…)` 保留 |

技能自带计算模块（几何由代码算）：

| 文件                                                                         | 关键符号                                                                                                       | 职责                                                                                               |
| -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `cad_mcp_server/skills/compute.py`                                         | `ComputeError`, `load_entry`, `run_compute`, `_reconcile_layers`, `_apply_linetype_check`, `_validate_ops` | 载入并执行技能包声明的 `.py`：只认 builtin 包、路径不越包目录、入口名取自 frontmatter；下发前按活桥对齐图层与线型，并静态断言「带 layer 的步骤图层必须先存在」 |
| `cad_mcp_server/user_skills/cad.road_cross_section/section.py`（从内置目录迁成上传包） | `compute(inputs)`, `SectionError`, `LAYERS`, `SANITY_RANGES`                                               | 路基标准横断面算术：中桩成拱、左右镜像、双道尺寸链、边坡 1:m、原地面、用地界碑、图名与注；尺寸链之和与用户点名的总宽对不上当场停下                              |
| `cad_chat_desktop/workflow_runner.py`                                      | `run_steps(compute=...)`, `step_label`, `_Stopped`, `_Denied`, `render_template`                           | 骨架两种步骤：`tool` 步发一次 MCP 调用，`compute` 步把服务端算出的 ops 逐条走同一执行路径；`done/failed/skipped` 三个数互不重复计        |
| `cad_chat_desktop/workflow_tool.py`                                        | `WORKFLOW_TOOL_NAME`, `make_compute`, `_forward_step`, `spec_from_summary`                                 | 桌面端骨架工具（不是 MCP 工具）；把骨架内部每一步回流成本轮 `tool_call/tool_result`，并把 `computed.derived` 原样交回模型            |
| `cad_chat_desktop/agent_runtime.py`                                        | `emit_skeleton_step`, `_step_emit`, `ToolEvent`                                                            | 本轮 `emit` 经 ContextVar 交给骨架：不回流就会被 `build_trace` 漏掉，复核会对着成功骨架说「从未调用」                             |

