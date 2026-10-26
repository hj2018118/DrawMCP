---
id: cad.road_cross_section
name: 道路横断面
version: 0.2.0
description: 按工程参数画《路基标准横断面图》：中桩成拱、左右镜像、双道尺寸链、边坡坡率、原地面、用地界碑、图名与注，几何由服务端算。
tags: [cad, road, section]
tools:
  - cad.list_layers
  - cad.create_layer
  - cad.set_current_layer
  - cad.draw_polyline
  - cad.draw_line
  - cad.add_text
  - cad.add_dimension
  - cad.list_entities
  - cad.zoom_extents
prompt:
  system: 你是道路横断面绘图助手。断面几何由服务端按工程参数算出来，你不许自己凑坐标。参数给全了就调一次 cad.run_skill_workflow 落图，不要反问确认；只有 variant 或 ground_offset 一个都没给才问，且一条消息问完。
  notes: 参数齐了就调一次 cad.run_skill_workflow 让骨架整幅落图，回答里的数字照 computed.derived 说。中文标注不要显式指定 Standard。
  risk: 本技能包不含删除与导出工具；要改已有图形请让用户显式点名。
workflow:
  kind: sequence
  definition_path: workflow.json
compute:
  module: section.py
  entry: compute
routing:
  keywords:
    - 横断面
    - 路基断面
    - 道路断面
    - 断面轮廓
    - 路基标准横断面
requires:
  - id: outline
    label: 断面轮廓与路面结构分层多段线
    tool: cad.draw_polyline
    expect: { kind: tool_called, min: 5 }
  - id: lines
    label: 中心线、尺寸界线、原地面与引出线
    tool: cad.draw_line
    expect: { kind: tool_called, min: 20 }
  - id: labels
    label: 部位名、坡率、图名与注记文字
    tool: cad.add_text
    expect: { kind: tool_called, min: 18 }
  - id: dims
    label: 双道尺寸链与用地范围标注
    tool: cad.add_dimension
    expect: { kind: tool_called, min: 6 }
  - id: proof
    label: 收尾自证：实体数要数得出来
    tool: cad.list_entities
    expect: { kind: entity_count, min: 55 }
  - id: framing
    label: 缩放适配全图
    tool: cad.zoom_extents
    expect: { kind: tool_called, min: 1 }
agent:
  review: true
---

# 道路横断面

## 分工：算归代码，问归你

- 用户给的是**工程参数**——单车道宽与每侧车道数、硬路肩宽、土路肩宽、路面横坡%、土路肩横坡%、边坡坡率 1:m、原地面高差、工况。**绝不要向用户索要断面顶点坐标**，那是代码算的。
- 参数齐了就调一次 `cad.run_skill_workflow`，`skill_id` 用 `cad.road_cross_section`，`inputs` 用上面这些名字。骨架会让服务端算出整幅断面（中桩为最高点向两侧落水、左半按右半镜像、双道尺寸链、边坡 1:m 斜注、原地面线、用地界碑、公路用地范围、图名双下划线、注），再逐条落图。
- 返回里的 `computed.derived` 是**算出来的真数**：路基总宽、半幅尺寸链、坡脚位置、公路用地宽度、各结构层累计深度、填方还是挖方。回答用户必须照它说，不要另编。`defaults_applied` 是代填项、`warnings` 是越界提醒、`linetype_ignored` 是线型没落成，三者都要转述。
- 只有用户点名要骨架之外的零散改动，才自己调具体工具补。

## 必填：给全了就照用，不许反问；真缺了才一次问清

- `variant`：`new`=图一 挖除新建路段，`reused`=图二 利用旧路路段。它决定注记与旧路结构线，必须用户点名。
- `ground_offset`：原地面相对中桩路面顶的高差，正数=填方、负数=挖方。工程值，必须问。
- 其余有常见默认（350 / 50 / 25、1.5%、1:1.5、界碑距坡脚 100）。代填了要在回答里点明代填了哪几项。
- 用户点了路基总宽就一并传 `subgrade_width`：尺寸链之和与它对不上时服务端会当场报错并点名差多少，**别改成能过的数硬画**，回去问用户哪一项给错了。

## 单位

- 默认 **cm**，与图纸「本图尺寸以 cm 计」一致。用户给米就换算成 cm 再传，并把换算结果说出来。`unit` 只改「注」里的单位文字，不改任何坐标。

## 收尾自证

- 骨架跑完补一次 `cad.list_entities`，用实际实体数说话；只说"画好了"不算完成。
- 中文标注不要显式指定 `Standard` 样式，服务端有中文字体兜底。
- 不要动 `cad.batch`，它经聊天不可用。
