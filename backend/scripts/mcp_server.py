# -*- coding: utf-8 -*-
"""MCP Server 入口（stdio）

在支持 MCP 的客户端中配置：
    command: python
    args: ["scripts/mcp_server.py"]
    cwd: backend

验证：echo '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | python scripts/mcp_server.py
"""
import asyncio
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# stdio 通道只能输出 JSON-RPC，日志全部改写 stderr
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

from app.mcp.server import serve  # noqa: E402

if __name__ == "__main__":
    asyncio.run(serve())
