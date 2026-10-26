# MCP 工具参考

本页与 `cad_mcp_server/tools/**` 里的 `ToolDef(...)` 定义同步：

## 通用返回体（88 个工具）

## cad.activate\_document

| 参数   | 类型     | 必填     | 说明     |
| ---- | ------ | ------ | ------ |
| name | string | <br /> | <br /> |
| path | string | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.activate_document",
    "arguments": {}
  }
}
```

## cad.add\_dimension

| 参数           | 类型     | 必填     | 说明                                                                                                                                                       | <br />     | <br />   |
| ------------ | ------ | ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------- | :--------- | :------- |
| x1           | number | Y      | 起点 X                                                                                                                                                  | <br />     | <br />   |
| y1           | number | Y      | 起点 Y                                                                                                                                                  | <br />     | <br />   |
| x2           | number | Y      | 终点 X                                                                                                                                                    | <br />     | <br />   |
| y2           | number | Y      | 终点 Y                                                                                                                                                    | <br />     | <br />   |
| offset       | number | <br /> | *可选：被测线到尺寸线的偏移距离（可为负）。省略时自动选一个合理偏移量。* | <br />     | <br />   |
| mode         | string | <br /> | 标注类型：aligned（对齐）、horizontal（水平）、vertical（竖直）                                                                                            | <br />     | <br />   |
| text\_height | number | <br /> | 可选：文字高度覆盖                                                                                                                            | <br />     | <br />   |
| layer        | string | <br /> | 可选：图层名                                                                                                                                      | <br />     | <br />   |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.add_dimension",
    "arguments": {
      "x1": 0,
      "y1": 0,
      "x2": 0,
      "y2": 0
    }
  }
}
```

## cad.add\_text

| 参数             | 类型     | 必填     | 说明                                                                                       |
| -------------- | ------ | ------ | ---------------------------------------------------------------------------------------- |
| x              | number | <br /> | 插入点 X（与 `on_entity_id` 二选一）                                                           |
| y              | number | <br /> | 插入点 Y（与 `on_entity_id` 二选一）                                                           |
| text           | string | Y      | 文字内容                                                                             |
| height         | number | Y      | 文字高度                                                                              |
| rotation\_deg  | number | <br /> | 旋转角度（度）                                                                      |
| layer          | string | <br /> | 可选：图层名                                                                      |
| style          | string | <br /> | 可选：已有文字样式名；省略则由 CAD 端选一个支持中文的样式 |
| align          | string | <br /> | `left`（默认）或 `center`：你给的 x,y 压在字的哪个位置                                                    |
| on\_entity\_id | string | <br /> | 把文字定位到该对象的中心：坐标由 CAD 按该对象的几何范围计算，此时不要写 x/y（写了会被拒），`align` 默认变成 `center`           |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.add_text",
    "arguments": {
      "x": 0,
      "y": 0,
      "text": "",
      "height": 0
    }
  }
}
```

## cad.batch

| 参数          | 类型      | 必填     | 说明                                                                                                                                                                                                        |
| ----------- | ------- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| from        | object  | <br /> | `{"entities": {筛选条件}}`，服务端按游标翻页取完对象；与 `ops` 二选一                                                                                                                                                           |
| each        | object  | <br /> | `{"tool": "cad.add_text", "arguments": {...}}`，对每个对象做什么，参数值可写 `{{字段}}`                                                                                                                                    |
| order       | object  | <br /> | `{"by": "center_y", "desc": true}`，只认字段名；不写就按取数顺序。同值一律按 `entity_id` 收尾，保证编号可复现                                                                                                                            |
| atomic      | boolean | <br /> | 整批成功或整批回退。`from`+`each` 默认 false（逐项执行，坏几步只报那几步）；`ops` 形式默认 true。设为 true 时只支持另一份更窄的清单，见下；且必须一次性投完——每段是插件里的一个独立事务，第 2 段失败撤不回第 1 段已经落图的实体，所以要分段的原子批会被当场拒收（`error.type: atomic_needs_single_chunk`）而不是假装原子 |
| dry\_run    | boolean | <br /> | true = 只算不发：返回计划步数与前两条渲染样例，图纸一个都不动。两种形式都读取 `dry_run`——`ops` 那条以前不读它，`dry_run: true` 也照样把整批投下去（真机 15:2x 实测），"先看一眼计划"变成"真画了一遍"                                                                        |
| chunk\_size | integer | <br /> | 每次向插件队列投多少步，默认 50、最大 500。这不是总步数上限——总步数不设上限，分段只是为了不把主线程队列堵死。`ops` 与 `from`+`each` 两条路都分段                                                                                                                |
| skip        | integer | <br /> | 断点续投：同一份 `from`+`each`+`order` 重跑时跳过排序后的前 N 个对象。`{{index}}` 接着原排名往下数（不从头重编），回显在 `data.skipped`                                                                                                            |
| ops         | array   | <br /> | 显式步骤清单，每项 `{"tool": "...", "arguments": {...}}`；给成非数组当场拒收（不静默忽略）                                                                                                                                          |


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.batch",
    "arguments": {
      "from": {"entities": {"layer": "PP-COM", "entity_type": "INSERT"}},
      "order": {"by": "center_y", "desc": true},
      "each": {"tool": "cad.add_text",
               "arguments": {"x": "{{center_x}}", "y": "{{center_y}}",
                             "text": "ZK{{index}}", "height": 2}},
      "dry_run": true
    }
  }
}
```


## cad.chamfer\_lines

| 参数                | 类型      | 必填     | 说明                       |
| ----------------- | ------- | ------ | ------------------------ |
| line1\_entity\_id | string  | Y      | 第一条线的实体 id（Handle） |
| line2\_entity\_id | string  | Y      | 第二条线的实体 id（Handle） |
| d1                | number  | Y      | 在线1上的距离        |
| d2                | number  | Y      | 在线2上的距离        |
| trim              | boolean | <br /> | 是否修剪线到倒角    |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.chamfer_lines",
    "arguments": {
      "line1_entity_id": "",
      "line2_entity_id": "",
      "d1": 0,
      "d2": 0
    }
  }
}
```

## cad.close\_document

| 参数            | 类型      | 必填     | 说明     |
| ------------- | ------- | ------ | ------ |
| save\_changes | boolean | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.close_document",
    "arguments": {}
  }
}
```

## cad.copy\_entity

| 参数         | 类型     | 必填 | 说明                 |
| ---------- | ------ | -- | ------------------ |
| entity\_id | string | Y  | 实体 id（Handle） |
| dx         | number | Y  | X 方向增量            |
| dy         | number | Y  | Y 方向增量            |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.copy_entity",
    "arguments": {
      "entity_id": "",
      "dx": 0,
      "dy": 0
    }
  }
}
```

## cad.create\_layer

| 参数         | 类型      | 必填     | 说明                                    |
| ---------- | ------- | ------ | ------------------------------------- |
| name       | string  | Y      | 图层名                            |
| color\_aci | integer | <br /> | ACI 颜色索引号（0-256）               |
| linetype   | string  | <br /> | 线型名（必须在图纸中已存在） |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.create_layer",
    "arguments": {
      "name": ""
    }
  }
}
```

## cad.delete\_entity

| 参数         | 类型     | 必填 | 说明                 |
| ---------- | ------ | -- | ------------------ |
| entity\_id | string | Y  | 实体 id（Handle） |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.delete_entity",
    "arguments": {
      "entity_id": ""
    }
  }
}
```

## cad.draw\_arc

| 参数                | 类型     | 必填     | 说明                     |
| ----------------- | ------ | ------ | ---------------------- |
| center\_x         | number | Y      | 圆心 X               |
| center\_y         | number | Y      | 圆心 Y               |
| radius            | number | Y      | 半径                 |
| start\_angle\_deg | number | Y      | 起始角度（度） |
| end\_angle\_deg   | number | Y      | 结束角度（度）   |
| layer             | string | <br /> | 可选：图层名    |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.draw_arc",
    "arguments": {
      "center_x": 0,
      "center_y": 0,
      "radius": 0,
      "start_angle_deg": 0,
      "end_angle_deg": 0
    }
  }
}
```

## cad.draw\_circle

| 参数        | 类型     | 必填     | 说明                  |
| --------- | ------ | ------ | ------------------- |
| center\_x | number | Y      | 圆心 X            |
| center\_y | number | Y      | 圆心 Y            |
| radius    | number | Y      | 半径              |
| layer     | string | <br /> | 可选：图层名 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.draw_circle",
    "arguments": {
      "center_x": 0,
      "center_y": 0,
      "radius": 0
    }
  }
}
```

## cad.draw\_line

| 参数    | 类型     | 必填     | 说明                  |
| ----- | ------ | ------ | ------------------- |
| x1    | number | Y      | 起点 X             |
| y1    | number | Y      | 起点 Y             |
| x2    | number | Y      | 终点 X               |
| y2    | number | Y      | 终点 Y               |
| layer | string | <br /> | 可选：图层名 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.draw_line",
    "arguments": {
      "x1": 0,
      "y1": 0,
      "x2": 0,
      "y2": 0
    }
  }
}
```

## cad.draw\_polyline

| 参数     | 类型      | 必填     | 说明                                                        |
| ------ | ------- | ------ | --------------------------------------------------------- |
| points | array   | Y      | 顶点序列，写成 [[x,y]、[x,y,bulge]、…]（bulge 可选） |
| closed | boolean | <br /> | 是否闭合多段线                                            |
| layer  | string  | <br /> | 可选：图层名                                       |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.draw_polyline",
    "arguments": {
      "points": []
    }
  }
}
```

## cad.draw\_rectangle

| 参数            | 类型     | 必填     | 说明                  |
| ------------- | ------ | ------ | ------------------- |
| x             | number | Y      | 插入点 X            |
| y             | number | Y      | 插入点 Y            |
| width         | number | Y      | 宽度               |
| height        | number | Y      | 高度              |
| rotation\_deg | number | <br /> | 旋转角度（度） |
| layer         | string | <br /> | 可选：图层名 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.draw_rectangle",
    "arguments": {
      "x": 0,
      "y": 0,
      "width": 0,
      "height": 0
    }
  }
}
```

## cad.expand\_block\_reference

| 参数                | 类型      | 必填     | 说明                                            |
| ----------------- | ------- | ------ | --------------------------------------------- |
| entity\_id        | string  | Y      | <br />                                        |
| depth             | integer | <br /> | 递归深度，默认 1、可到 5                                |
| include\_geometry | boolean | <br /> | <br />                                        |
| max\_entities     | integer | <br /> | 成员上限。不传 = 全部成员（取数不设限制）；传了才按页取 |
| include\_local    | boolean | <br /> | <br />                                        |
| include\_wcs      | boolean | <br /> | <br />                                        |

返回 `data` 里：`returned` / `max_entities` / `truncated` / `truncated_reason` / `has_more` / `depth_capped`
（含义与 `cad.get_block_definition` 同一条：depth 用尽时块引用被平铺列出，`depth_capped` 会说破）。

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.expand_block_reference",
    "arguments": {
      "entity_id": ""
    }
  }
}
```

## cad.export\_pdf

| 参数           | 类型     | 必填     | 说明                   |
| ------------ | ------ | ------ | -------------------- |
| output\_path | string | Y      | 输出 PDF 路径      |
| layout       | string | <br /> | 可选：布局名 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.export_pdf",
    "arguments": {
      "output_path": ""
    }
  }
}
```

## cad.fillet\_lines

| 参数                | 类型      | 必填     | 说明                       |
| ----------------- | ------- | ------ | ------------------------ |
| line1\_entity\_id | string  | Y      | 第一条线的实体 id（Handle） |
| line2\_entity\_id | string  | Y      | 第二条线的实体 id（Handle） |
| radius            | number  | Y      | 圆角半径            |
| trim              | boolean | <br /> | 是否修剪线到圆角     |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.fillet_lines",
    "arguments": {
      "line1_entity_id": "",
      "line2_entity_id": "",
      "radius": 0
    }
  }
}
```

## cad.get\_active\_document


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_active_document",
    "arguments": {}
  }
}
```

## cad.get\_block\_definition

| 参数                | 类型      | 必填     | 说明                                            |
| ----------------- | ------- | ------ | --------------------------------------------- |
| block\_name       | string  | Y      | <br />                                        |
| depth             | integer | <br /> | 递归深度，默认 1、可到 5                                |
| include\_geometry | boolean | <br /> | <br />                                        |
| max\_entities     | integer | <br /> | 成员上限。不传 = 全部成员（取数不设限制）；传了才按页取 |

返回 `data` 里：`returned` / `max_entities` / `truncated` / `truncated_reason`（`max_entities` 或 `cycle`）/ `has_more` / `depth_capped`。


`depth_capped: true`

&#x20;


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_block_definition",
    "arguments": {
      "block_name": ""
    }
  }
}
```

## cad.get\_document\_summary


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_document_summary",
    "arguments": {}
  }
}
```

## cad.get\_document\_tree

| 参数         | 类型      | 必填     | 说明                                                                      |
| ---------- | ------- | ------ | ----------------------------------------------------------------------- |
| max\_nodes | integer | <br /> | 单棵树的节点上限。不传 = 整棵树（取数不设限制）；传了才按这个数剪，生效值原样回显（不限时为 `null`） |

返回 `data` 里的取数口径字段：`nodes`（列出的叶子节点数）、`max_nodes`（生效上限，FreeCAD 未限时为 null）、
`truncated` / `has_more`（到上限后剩下的对象没有再打开）：取全的办法是调大 `max_nodes`，或改用 `cad.list_entities` 的 `limit`/`offset` 逐条取。

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_document_tree",
    "arguments": {}
  }
}
```

## cad.get\_drawing\_info


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_drawing_info",
    "arguments": {}
  }
}
```

## cad.get\_entity

| 参数                | 类型      | 必填     | 说明     |
| ----------------- | ------- | ------ | ------ |
| entity\_id        | string  | Y      | <br /> |
| include\_geometry | boolean | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_entity",
    "arguments": {
      "entity_id": ""
    }
  }
}
```

## cad.get\_layout\_info

| 参数   | 类型     | 必填     | 说明     |
| ---- | ------ | ------ | ------ |
| name | string | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.get_layout_info",
    "arguments": {}
  }
}
```

## cad.hatch

| 参数                   | 类型      | 必填     | 说明                                      |
| -------------------- | ------- | ------ | --------------------------------------- |
| boundary\_entity\_id | string  | Y      | 边界实体 id（Handle）             |
| pattern              | string  | Y      | 填充图案名（如 ANSI31、SOLID） |
| scale                | number  | <br /> | 图案比例                           |
| angle\_deg           | number  | <br /> | 图案旋转角（度）                |
| color\_aci           | integer | <br /> | ACI 颜色索引号（0-256）                 |
| layer                | string  | <br /> | 可选：图层名                     |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.hatch",
    "arguments": {
      "boundary_entity_id": "",
      "pattern": ""
    }
  }
}
```

## cad.create\_block

| 参数            | 类型             | 必填 | 说明                   |
| ------------- | -------------- | -- | -------------------- |
| block\_name   | string         | Y  | 新块名；同名已存在会直接报错，不静默改写 |
| base\_x       | number         | Y  | 基点 X（块内几何按相对基点存储）    |
| base\_y       | number         | Y  | 基点 Y                 |
| entity\_ids   | array\<string> | Y  | 要打包进块的实体句柄，非空        |
| erase\_source | boolean        | N  | 打包后是否删除源实体，默认 false  |

## cad.insert\_block

| 参数            | 类型     | 必填     | 说明                  |
| ------------- | ------ | ------ | ------------------- |
| block\_name   | string | Y      | 块名          |
| x             | number | Y      | 插入点 X            |
| y             | number | Y      | 插入点 Y            |
| scale         | number | <br /> | 统一缩放比例       |
| rotation\_deg | number | <br /> | 旋转角度（度） |
| layer         | string | <br /> | 可选：图层名 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.insert_block",
    "arguments": {
      "block_name": "",
      "x": 0,
      "y": 0
    }
  }
}
```

## cad.list\_blocks


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_blocks",
    "arguments": {}
  }
}
```

## cad.list\_dim\_styles


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_dim_styles",
    "arguments": {}
  }
}
```

## cad.list\_documents


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_documents",
    "arguments": {}
  }
}
```

## cad.list\_entities

| 参数             | 类型            | 必填     | 说明                                                                                                                                                                                                          |
| -------------- | ------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| type           | string        | <br /> |   DXF 类型名  ：`INSERT`（块引用）、`LWPOLYLINE`、`TEXT`、`MTEXT`、`CIRCLE`、`LINE`、`HATCH`、`DIMENSION`…完整清单在 `cad_mcp_server/tools/cad/entity_types.py`。块引用不叫 `BLOCK`                                                |
| entity\_type   | string        | <br /> | `type` 的别名（`cad.batch` 的 `from.entities` 里用的就是这个键名）。两边都认；同时给且值不同会拒                                                                                                                                          |
| layer          | string        | <br /> | <br />                                                                                                                                                                                                      |
| space          | string        | <br /> | <br />                                                                                                                                                                                                      |
| limit          | integer       | <br /> | 单页条数。不传 = 全量。传了才按页取，生效值原样回显（不限时为 `null`）                                                                                                                                   |
| offset         | integer       | <br /> | 游标：跳过过滤后的前 N 条匹配（不是第 N 个实体，口径与 `cad.search_text` 一致）                                                                                                                                                     |
| bounds         | object        | <br /> | <br />                                                                                                                                                                                                      |
| name\_regex    | string        | <br /> | <br />                                                                                                                                                                                                      |
| order          | object/string | <br /> | 按字段排序：`{"by": "center_x", "desc": true}`，或字符串 `"-center_x"`（减号=从大到小）。可排字段：`min_x`/`min_y`/`max_x`/`max_y`/`center_x`/`center_y`/`entity_id`/`type`/`layer`/`name`/`index0`。给了它就把筛选出的对象先取完再排序，每行带回 `rank` |
| include\_props | boolean       | <br /> | <br />                                                                                                                                                                                                      |
| include\_total | boolean       | <br /> | true 时即使页满了也会把整个范围打开、把 `total` 数准                                                                                                                                                                           |
| include\_stats | boolean       | <br /> | <br />                                                                                                                                                                                                      |

返回 `data` 里的取数口径字段：`returned` / `limit` / `offset` / `truncated` / `has_more` / `next_offset` / `total`。
`truncated=true` 表示页满后还有对象没打开，此时 `total`   不给  （半程数不如不给）；
接着往下取就把 `offset` 设成 `next_offset`。你要的条数被后端夹了时会多给三个字段：
`cap_arg`（哪个参数）、`cap_requested`（你要的）、`cap_applied`（实际生效的），`cap_clamped: true`，
`hint` 里也直说——真机上出现过"桌面端设 1000、插件夹回 500、双方都不吭声"，用户只能以为设置没生效。
FreeCAD 那档因为对象表在内存里是全量遍历的，
所以它的 `total` 一直给得起、`truncated` 恒 false——那是真话，不是漏报。

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_entities",
    "arguments": {}
  }
}
```

## cad.list\_layers


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_layers",
    "arguments": {}
  }
}
```

## cad.list\_layouts


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_layouts",
    "arguments": {}
  }
}
```

## cad.list\_linetypes


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_linetypes",
    "arguments": {}
  }
}
```

## cad.list\_text\_styles


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.list_text_styles",
    "arguments": {}
  }
}
```

## cad.measure\_area

| 参数         | 类型     | 必填 | 说明     |
| ---------- | ------ | -- | ------ |
| entity\_id | string | Y  | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.measure_area",
    "arguments": {
      "entity_id": ""
    }
  }
}
```

## cad.measure\_distance

| 参数 | 类型     | 必填 | 说明     |
| -- | ------ | -- | ------ |
| x1 | number | Y  | <br /> |
| y1 | number | Y  | <br /> |
| x2 | number | Y  | <br /> |
| y2 | number | Y  | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.measure_distance",
    "arguments": {
      "x1": 0,
      "y1": 0,
      "x2": 0,
      "y2": 0
    }
  }
}
```

## cad.measure\_polyline\_length

| 参数         | 类型     | 必填 | 说明     |
| ---------- | ------ | -- | ------ |
| entity\_id | string | Y  | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.measure_polyline_length",
    "arguments": {
      "entity_id": ""
    }
  }
}
```

## cad.move\_entity

| 参数         | 类型     | 必填 | 说明                 |
| ---------- | ------ | -- | ------------------ |
| entity\_id | string | Y  | 实体 id（Handle） |
| dx         | number | Y  | X 方向增量            |
| dy         | number | Y  | Y 方向增量            |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.move_entity",
    "arguments": {
      "entity_id": "",
      "dx": 0,
      "dy": 0
    }
  }
}
```

## cad.new\_document

| 参数       | 类型     | 必填     | 说明     |
| -------- | ------ | ------ | ------ |
| template | string | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.new_document",
    "arguments": {}
  }
}
```

## cad.ping


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.ping",
    "arguments": {}
  }
}
```

## cad.redo

| 参数    | 类型      | 必填     | 说明     |
| ----- | ------- | ------ | ------ |
| steps | integer | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.redo",
    "arguments": {}
  }
}
```

## cad.rotate\_entity

| 参数         | 类型     | 必填 | 说明                 |
| ---------- | ------ | -- | ------------------ |
| entity\_id | string | Y  | 实体 id（Handle） |
| base\_x    | number | Y  | 基点 X             |
| base\_y    | number | Y  | 基点 Y             |
| angle\_deg | number | Y  | 角度（度）   |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.rotate_entity",
    "arguments": {
      "entity_id": "",
      "base_x": 0,
      "base_y": 0,
      "angle_deg": 0
    }
  }
}
```

## cad.save\_document


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.save_document",
    "arguments": {}
  }
}
```

## cad.save\_document\_as

| 参数           | 类型     | 必填 | 说明     |
| ------------ | ------ | -- | ------ |
| output\_path | string | Y  | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.save_document_as",
    "arguments": {
      "output_path": ""
    }
  }
}
```

## cad.search\_text

| 参数              | 类型      | 必填     | 说明                                                 |
| --------------- | ------- | ------ | -------------------------------------------------- |
| query           | string  | Y      | <br />                                             |
| mode            | string  | <br /> | <br />                                             |
| case\_sensitive | boolean | <br /> | <br />                                             |
| space           | string  | <br /> | <br />                                             |
| include\_blocks | boolean | <br /> | <br />                                             |
| max\_results    | integer | <br /> | 单页条数。不传 = 全量。传了才按页取 |
| offset          | integer | <br /> | 游标：跳过前 N 条匹配（默认 0）。配合返回里的 `next_offset` 逐页取完       |
| include\_total  | boolean | <br /> | true 时扫完整个范围并回 `total_matched`（比只取一页慢；默认 false）    |
| bounds          | object  | <br /> | <br />                                             |

返回 `data` 里的取数口径字段（三端插件与 mock 同一份字段名）：

| 字段                                    | 含义                                                                     |
| ------------------------------------- | ---------------------------------------------------------------------- |
| `matches`                             | 这一页的匹配，条数 = `returned`                                                 |
| `returned` / `offset` / `max_results` | 生效值回显：这一页取到第几条、你设的单页是多少（不传 = `null` = 全量）                              |
| `truncated`                           | 到达你自己设的单页上限就收手了，后面的实体没有再打开（所以总条数未知）；不传参数时它恒为 false                  |
| `has_more`                            | 确定还有没取的匹配；`truncated=true` 时保守给 true                                   |
| `next_offset`                         | 下一次把 `offset` 设成这个数就能接着取（没有更多时为 null）                                  |
| `total_matched`                       | 扫描范围内的总匹配数，只在真的扫完整个范围或 `include_total=true` 时给出——没扫完时给数就是编造 |
| `hint`                                | 截断发生时服务端补的人话出路（接着取用哪个 offset、要总数加什么参数）                                 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.search_text",
    "arguments": {
      "query": ""
    }
  }
}
```

## cad.select\_by\_window

| 参数   | 类型     | 必填     | 说明     |
| ---- | ------ | ------ | ------ |
| x1   | number | Y      | <br /> |
| y1   | number | Y      | <br /> |
| x2   | number | Y      | <br /> |
| y2   | number | Y      | <br /> |
| mode | string | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.select_by_window",
    "arguments": {
      "x1": 0,
      "y1": 0,
      "x2": 0,
      "y2": 0
    }
  }
}
```

## cad.set\_current\_layer

| 参数   | 类型     | 必填 | 说明         |
| ---- | ------ | -- | ---------- |
| name | string | Y  | 图层名 |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.set_current_layer",
    "arguments": {
      "name": ""
    }
  }
}
```

## cad.set\_current\_layout

| 参数   | 类型     | 必填 | 说明     |
| ---- | ------ | -- | ------ |
| name | string | Y  | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.set_current_layout",
    "arguments": {
      "name": ""
    }
  }
}
```

## cad.set\_entity\_layer

| 参数         | 类型     | 必填 | 说明                 |
| ---------- | ------ | -- | ------------------ |
| entity\_id | string | Y  | 实体 id（Handle） |
| layer      | string | Y  | 目标图层名  |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.set_entity_layer",
    "arguments": {
      "entity_id": "",
      "layer": ""
    }
  }
}
```

## cad.set\_layer\_props

| 参数         | 类型      | 必填     | 说明                                    |
| ---------- | ------- | ------ | ------------------------------------- |
| name       | string  | Y      | 图层名                            |
| color\_aci | integer | <br /> | ACI 颜色索引号（0-256）               |
| linetype   | string  | <br /> | 线型名（必须在图纸中已存在） |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.set_layer_props",
    "arguments": {
      "name": ""
    }
  }
}
```

## cad.undo

| 参数    | 类型      | 必填     | 说明     |
| ----- | ------- | ------ | ------ |
| steps | integer | <br /> | <br /> |

示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.undo",
    "arguments": {}
  }
}
```

## cad.zoom\_extents


无参数或 schema 为空。


示例（MCP JSON-RPC `tools/call`）：

```json
{
  "jsonrpc": "2.0",
  "id": "uuid",
  "method": "tools/call",
  "params": {
    "name": "cad.zoom_extents",
    "arguments": {}
  }
}
```

## calc.evaluate

| 参数         | 类型     | 必填     | 说明                       |
| ---------- | ------ | ------ | ------------------------ |
| expression | string | Y      | 例如 `(min_x + max_x) / 2` |
| values     | object | <br /> | 这条式子要用的数字，键就是变量名         |

## calc.map

| 参数         | 类型     | 必填 | 说明                                                  |
| ---------- | ------ | -- | --------------------------------------------------- |
| expression | string | Y  | 例如 `(min_y + max_y) / 2`                            |
| rows       | array  | Y  | 数字对象数组，一次最多 2000 行；行里保留 `entity_id` 的话，它会挨着算出的值一起回传 |

## 几何与坐标计算族（`calc.*`）


## calc.distance

| 参数             | 类型     | 必填     | 说明                                                  |
| -------------- | ------ | ------ | --------------------------------------------------- |
| x1, y1, x2, y2 | number | <br /> | 单对写法的两个端点（与 `pairs` 二选一）                            |
| z1, z2         | number | <br /> | 给了就连 `length_3d`、`dz` 一起算                           |
| pairs          | array  | <br /> | 多对点，每条 `{x1,y1,x2,y2,z1?,z2?}`，一次最多 200 对（与单对写法二选一） |

## calc.coord

| 参数                              | 类型            | 必填     | 说明                                   |
| ------------------------------- | ------------- | ------ | ------------------------------------ |
| base                            | array         | Y      | 起点 `[x, y]` 或 `[x, y, z]`            |
| target                          | array         | <br /> | 反算时的终点（不要和 distance/角同时给）        |
| distance                        | number        | <br /> | 正算的水平距离                              |
| angle\_deg / azimuth\_deg / dms | number/string | <br /> | 正算方向，三者恰好给一个                     |
| axis\_convention                | string        | <br /> | `cad`（默认，X 东 Y 北）或 `survey`（X 北 Y 东） |

## calc.gap

| 参数                   | 类型      | 必填     | 说明                           |
| -------------------- | ------- | ------ | ---------------------------- |
| a, b                 | array   | Y      | 两侧点列 `[x,y]` 或 `[x,y,bulge]` |
| a\_closed, b\_closed | boolean | <br /> | 是否闭合，默认 false                |

## calc.angle

| 参数     | 类型     | 必填 | 说明      |
| ------ | ------ | -- | ------- |
| ax, ay | number | Y  | 一条边的端点  |
| vx, vy | number | Y  | 顶点      |
| bx, by | number | Y  | 另一条边的端点 |

## calc.angle\_convert

| 参数                     | 类型                           | 必填 | 说明          |
| ---------------------- | ---------------------------- | -- | ----------- |
| deg / rad / grad / dms | number 或 string/array/object | Y  | 四者恰好给一个 |

## calc.line\_intersect

| 参数             | 类型     | 必填 | 说明    |
| -------------- | ------ | -- | ----- |
| x1, y1, x2, y2 | number | Y  | 第一条线段 |
| x3, y3, x4, y4 | number | Y  | 第二条线段 |

## calc.circle\_intersect

| 参数           | 类型     | 必填 | 说明        |
| ------------ | ------ | -- | --------- |
| c1x, c1y, r1 | number | Y  | 圆1（半径 >0） |
| c2x, c2y, r2 | number | Y  | 圆2        |

## calc.arc\_intersect

| 参数   | 类型    | 必填 | 说明                                                          |
| ---- | ----- | -- | ----------------------------------------------------------- |
| a, b | array | Y  | 每段写成 `[x1, y1, x2, y2]` 或 `[x1, y1, x2, y2, bulge]`，缺省凸度为 0 |

## calc.circle\_from

| 参数                | 类型     | 必填     | 说明                         |
| ----------------- | ------ | ------ | -------------------------- |
| points            | array  | Y      | 三个点，或两个点 + radius/diameter |
| radius / diameter | number | <br /> | 两点写法时给一个（两个都给会被拒）          |

## calc.arc

| 参数                                                  | 类型      | 必填     | 说明                                   |
| --------------------------------------------------- | ------- | ------ | ------------------------------------ |
| x1, y1, x2, y2                                      | number  | Y      | 弧的两端点                                |
| bulge / sagitta / radius / angle\_deg / arc\_length | number  | Y      | 五者恰好给一个                           |
| clockwise                                           | boolean | <br /> | 除 bulge 外默认逆时针，生效值回显在 `side_applied` |

## calc.arc\_point

| 参数                          | 类型     | 必填 | 说明                                                                           |
| --------------------------- | ------ | -- | ---------------------------------------------------------------------------- |
| 弧的定义                        | —      | Y  | 与 `calc.arc` 同（端点+五者之一），或 `cx,cy,radius,start_angle_deg,end_angle_deg` 五个一起给 |
| fraction / count / interval | number | Y  | 取点方式，三者恰好给一个                                                              |

## calc.sector\_area

| 参数                                         | 类型      | 必填     | 说明                      |
| ------------------------------------------ | ------- | ------ | ----------------------- |
| radius                                     | number  | Y      | 半径                      |
| angle\_deg / arc\_length / sagitta / chord | number  | Y      | 四者恰好给一个              |
| major                                      | boolean | <br /> | 弦长写法时是否取优弧，默认 false 并回显 |

## calc.polyline

| 参数     | 类型      | 必填     | 说明                                |
| ------ | ------- | ------ | --------------------------------- |
| points | array   | Y      | `[x,y]` 或 `[x,y,bulge]`，最多 2000 个 |
| closed | boolean | <br /> | 是否闭合，默认 false                     |

## calc.point\_in\_polygon

| 参数        | 类型     | 必填     | 说明                         |
| --------- | ------ | ------ | -------------------------- |
| ring      | array  | Y      | 环的点列（不闭合会自动补一条并说破）         |
| points    | array  | Y      | 要判定的点列                     |
| tolerance | number | <br /> | 判「压在边界上」的容差，缺省按环尺度给一个小值并回显 |

## calc.bbox

| 参数     | 类型    | 必填     | 说明                                                                                 |
| ------ | ----- | ------ | ---------------------------------------------------------------------------------- |
| boxes  | array | Y      | 每项 `{min_x,min_y,max_x,max_y}`、`{x1,y1,x2,y2}` 或 `[minx,miny,maxx,maxy]`，最多 2000 个 |
| points | array | <br /> | 要判断是否落在并集里的点                                                                       |

## calc.offset\_polyline

| 参数           | 类型      | 必填     | 说明                             |
| ------------ | ------- | ------ | ------------------------------ |
| points       | array   | Y      | `[x,y]` 或 `[x,y,bulge]`        |
| offset       | number  | Y      | 带符号：沿前进方向，左手侧为正，右偏写负数       |
| closed       | boolean | <br /> | 默认 false                       |
| miter\_limit | number  | <br /> | 斜接上限（相对 offset 的倍数），默认 4.0 并回显 |

## calc.simplify\_polyline

| 参数              | 类型      | 必填     | 说明                 |
| --------------- | ------- | ------ | ------------------ |
| points          | array   | Y      | 点列                 |
| tolerance       | number  | Y      | 容差（同单位距离）          |
| keep\_endpoints | boolean | <br /> | 是否保住首尾，默认 true 并回显 |

## calc.polygon

| 参数                                     | 类型      | 必填     | 说明                |
| -------------------------------------- | ------- | ------ | ----------------- |
| sides                                  | integer | Y      | 边数（3\~1024）       |
| circumradius / inradius / side\_length | number  | Y      | 三者恰好给一个       |
| center                                 | array   | <br /> | 中心，缺省 `(0,0)` 并说破 |
| start\_angle\_deg                      | number  | <br /> | 第一个顶点的起始角         |

## calc.grid

| 参数                       | 类型     | 必填     | 说明                                            |
| ------------------------ | ------ | ------ | --------------------------------------------- |
| base, dx, dy, rows, cols | —      | Y\*    | 矩形阵列这一套（`rotate_deg` 可选）                      |
| center, count, radius    | —      | Y\*    | 环形阵列这一套（`start_angle_deg`/`end_angle_deg` 可选） |
| <br />                   | <br /> | <br /> | 两套参数互斥：混给会被拒并点名多余那组                         |

## calc.fillet

| 参数                 | 类型     | 必填 | 说明     |
| ------------------ | ------ | -- | ------ |
| a1x, a1y, a2x, a2y | number | Y  | 第一条线段  |
| b1x, b1y, b2x, b2y | number | Y  | 第二条线段  |
| radius             | number | Y  | 圆角半径 R |

## calc.chamfer

| 参数                       | 类型     | 必填 | 说明                        |
| ------------------------ | ------ | -- | ------------------------- |
| a1x…b2y                  | number | Y  | 两条线段                      |
| distance\_a              | number | Y  | 第一条边上的倒角距离                |
| distance\_b / angle\_deg | number | Y  | 二者恰好给一个（给角时另一边由正弦定理解出） |

## calc.tangent\_to\_circle

| 参数        | 类型     | 必填 | 说明  |
| --------- | ------ | -- | --- |
| px, py    | number | Y  | 外部点 |
| cx, cy, r | number | Y  | 圆   |

## calc.circle\_tangents

| 参数           | 类型     | 必填 | 说明 |
| ------------ | ------ | -- | -- |
| c1x, c1y, r1 | number | Y  | 圆1 |
| c2x, c2y, r2 | number | Y  | 圆2 |

## calc.transform\_points

| 参数             | 类型     | 必填     | 说明                                                          |
| -------------- | ------ | ------ | ----------------------------------------------------------- |
| points         | array  | Y      | `[x,y]` 或 `[x,y,bulge]`                                     |
| mirror         | string | <br /> | `x`、`y`、`both` 或 `axis`（配 `mirror_axis_deg`、`mirror_point`） |
| rotate\_deg    | number | <br /> | 旋转角（逆时针为正），配 `about`                                        |
| scale 或 sx, sy | number | <br /> | 等比或两轴分别缩放，配 `about`（两种写法互斥）                                 |
| dx, dy         | number | <br /> | 平移                                                          |

## calc.fit

| 参数     | 类型     | 必填     | 说明                                |
| ------ | ------ | ------ | --------------------------------- |
| points | array  | Y      | 点列                                |
| kind   | string | <br /> | `line`、`circle` 或 `both`（默认 both） |

## calc.station

| 参数                         | 类型             | 必填     | 说明                                                                                  |
| -------------------------- | -------------- | ------ | ----------------------------------------------------------------------------------- |
| points                     | array          | Y      | 中线点列（可带 bulge，弧长按弧精确累计）                                                             |
| start\_station             | number         | <br /> | 起算桩号，默认 0 并回显                                                                       |
| point / station / interval | —              | Y      | 三种定位方式恰好给一个                                                                     |
| offset                     | number 或 array | <br /> | 偏距（左手为正），可与任一方式同给 → 回 `side_point`；写数组一次拿多个，如 `[3, -3]` → `side_points` 给左右两个边桩 |

## calc.section\_properties

| 参数     | 类型     | 必填     | 说明                                                 |
| ------ | ------ | ------ | -------------------------------------------------- |
| ring   | array  | Y      | 轮廓点列（可带 bulge，按弦逼近并回显偏差）                           |
| axis   | string | <br /> | `centroid`（默认）、`bbox_bottom`、`bbox_top` 或 `origin` |
| origin | array  | <br /> | `axis=origin` 时的轴位置                                |

## calc.units

| 参数                     | 类型               | 必填     | 说明                                                                       |
| ---------------------- | ---------------- | ------ | ------------------------------------------------------------------------ |
| value                  | number           | Y      | 数值                                                                       |
| from, to               | string 或 integer | Y      | 单位名或   INSUNITS 代号  （1=in、2=ft、4=mm、5=cm、6=m、7=km…，与实体 `units_code` 同一套） |
| kind                   | string           | <br /> | `length`（默认）、`area`、`volume`                                             |
| scale + direction      | —                | <br /> | 比例尺（`1:500`、`[1,500]` 或因子）与 `drawing_to_real`/`real_to_drawing`          |
| digits, rounding\_mode | —                | <br /> | 保留位数与修约口径，都回显生效值                                                         |

## calc.offset\_point

| 参数                     | 类型             | 必填     | 说明                                       |
| ---------------------- | -------------- | ------ | ---------------------------------------- |
| points                 | array          | Y      | 参考线点列（可带 bulge）                          |
| point / station        | —              | Y      | 二选一：给点先投影，或直接给桩号                         |
| offset                 | number 或 array | Y      | 偏距，左手侧为正；要一次拿到左右两个边桩就写数组，如 `[3, -3]` |
| angle\_deg             | number         | <br /> | 不给法向而按这个绝对方向偏移                           |
| start\_station, closed | —              | <br /> | 起算桩号与是否闭合，都回显                            |

## calc.coord\_similarity

| 参数                       | 类型     | 必填     | 说明                                                            |
| ------------------------ | ------ | ------ | ------------------------------------------------------------- |
| from\_points, to\_points | array  | Y      | 同一批控制点在两套坐标里的坐标，一一对应（至少 2 对）                                  |
| params                   | string | <br /> | `similarity4`（默认：平移+旋转+尺度）、`rigid3`（不许缩放）、`affine6`（含各向异性与轴斜） |

## calc.setout\_intersect

| 参数                                | 类型     | 必填     | 说明                     |
| --------------------------------- | ------ | ------ | ---------------------- |
| a, b                              | array  | Y      | 两个已知控制点                |
| dist\_a + dist\_b                 | number | <br /> | 距离-距离交会                |
| dist\_a + azimuth\_a\_deg         | number | <br /> | 距离-方位                  |
| azimuth\_a\_deg + azimuth\_b\_deg | number | <br /> | 方位-方位                  |
| angle\_a\_deg + angle\_b\_deg     | number | <br /> | 角度-角度（前方交会，从基线起、顺时针为正） |

## calc.traverse

| 参数                     | 类型     | 必填     | 说明                                                                                                    |
| ---------------------- | ------ | ------ | ----------------------------------------------------------------------------------------------------- |
| start                  | array  | Y      | 起点 `{x, y}`                                                                                           |
| start\_azimuth\_deg    | number | <br /> | 起始方位角（用转折角时必填）                                                                                        |
| legs                   | array  | Y      | 每条边 `{distance, azimuth_deg}` 或 `{distance, angle_left_deg}` 或 `{distance, angle_right_deg}`，最多 200 条 |
| end                    | object | <br /> | 附合终点 `{x, y, azimuth_deg?}`；不给就按闭合导线判                                                                 |
| tolerance\_denominator | number | <br /> | 允许相对闭合差，默认 2000 并回显                                                                                   |

## calc.gauss

| 参数                                           | 类型             | 必填     | 说明                                                                    |
| -------------------------------------------- | -------------- | ------ | --------------------------------------------------------------------- |
| lat\_deg + lon\_deg                          | number         | Y\*    | 正算输入                                                                  |
| x + y                                        | number         | Y\*    | 反算输入（`y` 的形式由 `y_form` 说明）                                            |
| ellipsoid                                    | string 或 array | <br /> | `CGCS2000`（默认）/`WGS84`/`Krassovsky` 或 `[a, f]`，回显 `ellipsoid_applied` |
| zone / central\_meridian\_deg / zone\_number | number         | <br /> | 3 或 6 度带；不给中央子午线就按带号推并回显                                              |
| false\_easting                               | number         | <br /> | 默认 500000，回显 `false_easting_applied`                                  |
| with\_zone\_prefix                           | boolean        | <br /> | 正算是否额外给冠带号的 `y_with_zone`                                             |

