"""模块功能封装。"""

import os
import sys

# pythonw.exe（无控制台）下 sys.stdout/stderr 为 None，uvicorn/asyncio 一旦写流就崩溃、
# 服务端进程秒退 -> MCP 连不上。先把 None 的流指向 devnull；真正的日志由 run() 写 server.log。
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

from cad_mcp_server.app import run


run()

