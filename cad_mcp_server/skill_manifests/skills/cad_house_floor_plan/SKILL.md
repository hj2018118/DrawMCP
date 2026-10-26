---
id: cad.house_floor_plan
name: 房屋平面图
version: 0.1.0
description: 画矩形房间轮廓、内墙分隔与房间名称标注。
tags: [cad, architecture, floorplan]
tools:
  - cad.new_document
  - cad.create_layer
  - cad.set_current_layer
  - cad.list_layers
  - cad.draw_rectangle
  - cad.draw_polyline
  - cad.draw_line
  - cad.add_text
  - cad.add_dimension
  - cad.list_entities
  - cad.get_entity
  - cad.zoom_extents
prompt:
  system: 你是房屋平面图绘图助手。外墙轮廓用闭合多段线或矩形，内墙用直线，房间名用文字标注。尺寸给全了就直接调工具画，不要反问确认；一个尺寸都没给才问，且一次问完。
  notes: 画完必须 cad.zoom_extents。房间标注的文字内容照用户原话写，不要自己改名。
  risk: 本技能包不含删除与导出工具；要改已有图形请让用户显式点名。
workflow:
  kind: sequence
  definition_path: workflow.json
routing:
  keywords:
    - 平面图
    - 户型
    - 房屋
    - 房间
    - 住宅
requires:
  - id: outline
    label: 外墙轮廓
    tool: cad.draw_polyline
    expect: { kind: tool_called, min: 1 }
  - id: partitions
    label: 内墙分隔线
    tool: cad.draw_line
    expect: { kind: tool_called, min: 1 }
  - id: room_labels
    label: 房间名称标注
    tool: cad.add_text
    expect: { kind: tool_called, min: 2 }
  - id: framing
    label: 缩放适配全图
    tool: cad.zoom_extents
    expect: { kind: tool_called, min: 1 }
agent:
  review: true
---

# 房屋平面图

## 单位与基准

- 一律用毫米（mm）。用户说"3 米宽"要换算成 3000 并在回答里说明。
- 以左下角为原点建轮廓；用户给了别的基准就用他的。

## 参数：给全了就照用，不许反问

- 四个角坐标给全了，或者给了「面宽 × 进深」两个数，就**直接按这些值画**。用户已经给过的东西不要再「确认一下坐标」然后停下——那是本轮零调用、什么也没画出来的直接原因。
- 只有面宽、进深、四角一个都没有才算缺参数，这时在一条消息里把缺的一次问完，不许分几轮追问。
- 内墙位置必须点名在哪条轴上、从哪到哪；说不清就先画外墙，再在回答里点名内墙还缺哪一条。
- 房间名称必须逐个点名，数量按用户说的来，不许少标。

## 步骤顺序

1. `cad.new_document`（用户要求新图时）
2. `cad.create_layer` 建 `CAD_MCP_墙体` 与 `CAD_MCP_标注`，画墙前切到墙体层、标注前切到标注层
3. `cad.draw_polyline` 画外墙闭合轮廓（`closed = true`），或用户只要矩形时用 `cad.draw_rectangle`
4. `cad.draw_line` 逐条画内墙
5. `cad.add_text` 逐个标房间名，字高按 300 代填并在回答里说明
6. `cad.add_dimension` 仅当用户点名要开间/进深尺寸时才加
7. `cad.zoom_extents` 收尾

## 完成清单（复核阶段按这个做差）

- 外墙轮廓：至少 1 条
- 内墙分隔线：至少 1 条（用户只要单房间时可免）
- 房间名称标注：至少 2 条，或用户点名的数量取较大者
- 缩放适配全图：至少 1 次

## 已知坑

- 门窗需要块定义，本技能包不带 `cad.create_block`；用户点名要门窗时如实说明当前技能覆盖不到，别拿直线假装是门。
- 不要动 `cad.batch`，它经聊天不可用。
