"""模块功能封装。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable


ToolHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

TOOL_ERROR_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "type": {"type": "string"},
        "message": {"type": "string"},
        "details": {"type": "object"},
    },
    "required": ["type", "message"],
}

TOOL_RESULT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "isError": {"type": "boolean"},
        "content": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"type": {"type": "string"}, "text": {"type": "string"}},
                "required": ["type"],
            },
        },
        "data": {"type": ["object", "null"]},
        "error": {"anyOf": [TOOL_ERROR_SCHEMA, {"type": "null"}]},
        "request_id": {"type": ["string", "null"]},
    },
}

# 计算类工具：不碰 CAD、不发请求，只对调用方给来的数字做确定性计算。
# 名单只在这一处定义（READ_ONLY 与 BACKEND_INDEPENDENT 都由它拼出来），
#  `tools/compute/geo.py` 实际注册的名字对账，多一个少一个都红。
CALC_TOOLS: frozenset[str] = frozenset({"calc.evaluate", "calc.map"})

GEOMETRY_COMPUTE_TOOLS: frozenset[str] = frozenset(
    {
        # A 点·距离·方向
        "calc.distance",
        "calc.coord",
        "calc.gap",
        # B 角与格式
        "calc.angle",
        "calc.angle_convert",
        # C 相交
        "calc.line_intersect",
        "calc.circle_intersect",
        "calc.arc_intersect",
        # D 圆与弧
        "calc.circle_from",
        "calc.arc",
        "calc.arc_point",
        "calc.sector_area",
        # E 折线与区域
        "calc.polyline",
        "calc.point_in_polygon",
        "calc.bbox",
        "calc.offset_polyline",
        "calc.simplify_polyline",
        # F 正多边形与阵列
        "calc.polygon",
        "calc.grid",
        # G 圆角·倒角·切线
        "calc.fillet",
        "calc.chamfer",
        "calc.tangent_to_circle",
        "calc.circle_tangents",
        # H 变换与拟合
        "calc.transform_points",
        "calc.fit",
        "calc.station",
        # I 截面与单位
        "calc.section_properties",
        "calc.units",
        # J 坐标换算与放样
        "calc.offset_point",
        "calc.coord_similarity",
        "calc.setout_intersect",
        "calc.traverse",
        "calc.gauss",
    }
)

COMPUTE_TOOLS: frozenset[str] = CALC_TOOLS | GEOMETRY_COMPUTE_TOOLS


# 只读：不改图形、不改文件、不改会话状态
READ_ONLY_TOOLS: frozenset[str] = frozenset(
    {
        "cad.expand_block_reference",
        "cad.get_active_document",
        "cad.get_block_definition",
        "cad.get_document_summary",
        "cad.get_document_tree",
        "cad.get_drawing_info",
        "cad.get_entity",
        "cad.get_layout_info",
        "cad.list_blocks",
        "cad.list_dim_styles",
        "cad.list_documents",
        "cad.list_entities",
        "cad.list_layers",
        "cad.list_layouts",
        "cad.list_linetypes",
        "cad.list_text_styles",
        "cad.measure_area",
        "cad.measure_distance",
        "cad.measure_polyline_length",
        "cad.ping",
        "cad.search_text",
        # 计算类：不碰 CAD、不发请求，只对调用方给来的数字做确定性计算
        "calc.evaluate",
        "calc.map",
    }
) | COMPUTE_TOOLS

# 破坏性：会删实体、覆盖文件、回退/重做用户操作，客户端应先向用户确认
DESTRUCTIVE_TOOLS: frozenset[str] = frozenset(
    {
        "cad.batch",
        "cad.chamfer_lines",
        "cad.close_document",
        "cad.delete_entity",
        "cad.export_pdf",
        "cad.fillet_lines",
        "cad.redo",
        "cad.save_document",
        "cad.save_document_as",
        "cad.undo",
    }
)


KNOWN_WRITE_TOOLS: frozenset[str] = frozenset(
    {
        "cad.activate_document",
        "cad.add_dimension",
        "cad.add_text",
        "cad.copy_entity",
        "cad.create_block",
        "cad.create_layer",
        "cad.draw_arc",
        "cad.draw_circle",
        "cad.draw_line",
        "cad.draw_polyline",
        "cad.draw_rectangle",
        "cad.hatch",
        "cad.insert_block",
        "cad.move_entity",
        "cad.new_document",
        "cad.rotate_entity",
        "cad.select_by_window",
        "cad.set_current_layer",
        "cad.set_current_layout",
        "cad.set_entity_layer",
        "cad.set_layer_props",
        "cad.zoom_extents",
    }
)


# 插件批量分派链认识的操作类型。两份清单必须与两份 C# 源码的两条链逐字同源，门 B42/C5 直接解析 .cs 比对。
# 为什么要在 Python 侧再抄一遍：批量下发只有一条请求能穿过 ~350ms 的单次往返，
# 所以展开完的 N 步必须整批交给插件，插件不认的那一类就得在入口早拒，不能等它回 unsupported tool。
#
# 两条链的差别现在是**性质**而不是实现债：每个操作只有一份实现（XxxCore，在调用方事务里干活），
# 原子链与逐项链都调它，所以原子链不再是"少抄了一遍的短名单"。
# 唯一少的那两类是改视图与切布局——它们本来就不在事务里，硬塞进原子批没有意义。
BATCH_CAPABLE_TOOLS: frozenset[str] = frozenset(
    {
        "cad.add_dimension",
        "cad.add_text",
        "cad.chamfer_lines",
        "cad.copy_entity",
        "cad.create_block",
        "cad.create_layer",
        "cad.delete_entity",
        "cad.draw_arc",
        "cad.draw_circle",
        "cad.draw_line",
        "cad.draw_polyline",
        "cad.draw_rectangle",
        "cad.fillet_lines",
        "cad.hatch",
        "cad.insert_block",
        "cad.move_entity",
        "cad.rotate_entity",
        "cad.set_current_layer",
        "cad.set_current_layout",
        "cad.set_entity_layer",
        "cad.set_layer_props",
        "cad.zoom_extents",
    }
)

# 不在事务里完成的操作：改视口、切布局。原子批（一个事务、失败整批回滚）装不下它们。
BATCH_NON_TRANSACTIONAL_TOOLS: frozenset[str] = frozenset(
    {
        "cad.set_current_layout",
        "cad.zoom_extents",
    }
)

BATCH_ATOMIC_TOOLS: frozenset[str] = BATCH_CAPABLE_TOOLS - BATCH_NON_TRANSACTIONAL_TOOLS


def annotations_for(name: str) -> dict[str, Any]:
    """按工具名给出 MCP annotations；未分类的新工具返回空表，由自检门拦下。"""

    if name in READ_ONLY_TOOLS:
        ann: dict[str, Any] = {"readOnlyHint": True, "destructiveHint": False}
        if name in BACKEND_INDEPENDENT_TOOLS:
            # 「不碰外部世界」在服务端只说这一次：桌面端据此在技能收窄的那一轮仍然保留它们，
            # 免得把 calc.* 说成只许绘图工具、却又悄悄把它从工具面上藏掉
            ann["openWorldHint"] = False
        return ann
    if name in DESTRUCTIVE_TOOLS:
        return {"readOnlyHint": False, "destructiveHint": True}
    if name in KNOWN_WRITE_TOOLS:
        return {"readOnlyHint": False, "destructiveHint": False}
    return {}


# 不碰后端的工具：它们只在服务端算数，任何 CAD 都"不支持不了"它。
# 能力过滤是按后端上报的名单收窄可见性的，插件那份名单只可能列它认识的 CAD 操作——
# 不把这一批摘出来，接上真插件后 calc.* 会被静默藏掉，桌面端根本看不见。
BACKEND_INDEPENDENT_TOOLS: frozenset[str] = COMPUTE_TOOLS


@dataclass(slots=True)
class ToolDef:
    """类型封装。"""
    
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: ToolHandler
    annotations: dict[str, Any] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        if not self.annotations:
            self.annotations = annotations_for(self.name)

    def as_mcp(self) -> dict[str, Any]:
        """工具声明只发四件：名字、说明、入参形状、annotations。

        `outputSchema` 不再逐工具内嵌：88 个工具里它一份 527 字符、内容全同，合计 46,376 字符
        ≈ 整个 `tools/list` 的 43%，而桌面端只读 `name`/`description`/`inputSchema`。
        共享的结果模式仍由 `TOOL_RESULT_SCHEMA` 一处定义（门 A3 拿它校验 `structuredContent`），
        并只在 docs/reference/tools.md 与对外协议文档里写一次。
        """

        out: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }
        if self.annotations:
            out["annotations"] = self.annotations
        return out

class ToolRegistry:
    """类型封装。"""
    
    def __init__(self) -> None:
        """初始化对象。"""
        
        self._tools: dict[str, ToolDef] = {}
        # None = 不过滤（旧插件/未上报能力）；集合 = 仅这些工具可见
        self._visible: set[str] | None = None

    def register(self, tool: ToolDef) -> None:
        """向工具注册表注册本模块提供的工具。"""
        
        self._tools[tool.name] = tool

    def apply_visibility(self, names: set[str] | None) -> None:
        """按后端上报的能力收窄可见工具；传 None 表示全部可用。

        后端那份名单只可能列它认识的 CAD 操作，所以不碰后端的计算类工具要一直留着——
        否则接上真插件的第一刻，`calc.*` 就被静默藏掉了。
        """

        self._visible = (set(names) | set(BACKEND_INDEPENDENT_TOOLS)) if names is not None else None

    def hidden_tools(self) -> list[str]:
        """当前被能力过滤藏起来的工具名，供 /health 排查用。"""
        
        if self._visible is None:
            return []
        return sorted(n for n in self._tools if n not in self._visible)

    def list(self) -> list[dict[str, Any]]:
        """执行list相关逻辑。"""
        
        tools = [t for t in self._tools.values() if self._visible is None or t.name in self._visible]
        return [t.as_mcp() for t in sorted(tools, key=lambda t: t.name)]

    def get(self, name: str) -> ToolDef | None:
        """执行get相关逻辑。"""
        
        tool = self._tools.get(name)
        if tool is None:
            return None
        if self._visible is not None and tool.name not in self._visible:
            return None
        return tool
