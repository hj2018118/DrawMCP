"""文档 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import annotate_truncation, bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_int


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""

    def _tree_hint(src: dict[str, Any]) -> str:
        """这条以前是整条链上唯一"封顶了却一个字都不提"的接口。

        插件按 `max_nodes`（默认 500、硬顶 2000）在遍历到第 N 个节点处 `break`，
        返回体里只有 `tree`——既没有条数也没有 truncated，调用方无从知道树是被剪过的。
        """

        nodes = src.get("nodes")
        cap = src.get("max_nodes")
        parts = []
        if isinstance(nodes, int) and isinstance(cap, int):
            parts.append(f"这棵树只列了 {nodes} 个节点，就到你要的 {cap} 上限了（不传 max_nodes 就是整棵树）。")
        else:
            parts.append("这棵树被剪过（节点数到了上限就停止遍历）。")
        parts.append("要取全：不传 max_nodes 再要一次；"
                     "要逐条取实体改用 cad.list_entities 的 limit/offset，别翻树。")
        return "".join(parts)

    async def get_document_tree(args: dict[str, Any]) -> dict[str, Any]:
        """获取文档相关逻辑。"""

        try:
            max_nodes = get_int(args, "max_nodes", required=False, minimum=1)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.get_document_tree(max_nodes=max_nodes)
        return annotate_truncation(bridge_result(r), hint=_tree_hint)

    reg.register(
        ToolDef(
            name="cad.get_document_tree",
            description=("Get document tree (grouped nodes) for browsing objects/entities. "
                         "No cap by default: omit max_nodes and you get the whole tree; the response echoes "
                         "nodes/max_nodes/truncated — use cad.list_entities paging to enumerate entities one by one."),
            input_schema={
                "type": "object",
                "properties": {
                    "max_nodes": {"type": "integer", "minimum": 1,
                                  "description": "树的节点上限。不传=整棵树；传了才剪"},
                },
                "required": [],
            },
            handler=get_document_tree,
        )
    )

