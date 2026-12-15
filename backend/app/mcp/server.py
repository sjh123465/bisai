# -*- coding: utf-8 -*-
"""MCP Server —— 以 stdio JSON-RPC 暴露平台工具

实现 Model Context Protocol 的最小可用子集：
- initialize / notifications/initialized
- tools/list / tools/call
- ping

工具（与站内 Agent 共用服务层，不复制业务逻辑）：
- search_knowledge     GraphRAG 检索知识图谱与教材片段
- analyze_code_ast     Python AST 结构与复杂度分析
- execute_code         沙箱执行 Python 代码
- get_learning_path    按图谱前置/后续关系给学习路径

约束：stdio 通道只输出 JSON-RPC，日志一律走 stderr。
"""
from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "codementor", "version": "1.0.0"}

TOOLS = [
    {
        "name": "search_knowledge",
        "description": "在 CodeMentor 内置专业知识库中检索知识点与教材片段，返回命中节点、前置关系与出处。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要检索的问题或关键词"},
                "top_k": {"type": "integer", "description": "返回片段数，默认 5", "default": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "search_external",
        "description": "查询维基百科外部知识源，返回条目摘要与链接；适合内置知识库未覆盖的最新事实、人物、机构与标准。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要查询的关键词"},
                "limit": {"type": "integer", "description": "返回条目数，1-5，默认 3"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "analyze_code_ast",
        "description": "用 Python AST 分析代码结构、循环嵌套、递归与复杂度，并给出 PEP 8 风格问题。",
        "inputSchema": {
            "type": "object",
            "properties": {"code": {"type": "string", "description": "待分析的 Python 源码"}},
            "required": ["code"],
        },
    },
    {
        "name": "execute_code",
        "description": "在受限沙箱中执行 Python 代码，返回输出、错误与耗时（禁网络、禁写文件、有超时）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "待执行的 Python 源码"},
                "timeout": {"type": "integer", "description": "超时秒数，默认取服务端配置"},
            },
            "required": ["code"],
        },
    },
    {
        "name": "get_learning_path",
        "description": "按知识图谱的前置与后续关系，给出某个知识点的学习路径建议。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "node_id": {"type": "string", "description": "知识节点 id，例如 red_black_tree"},
                "node_name": {"type": "string", "description": "或直接给知识点名称，如「红黑树」"},
            },
        },
    },
]


def _text(value: str) -> dict:
    return {"content": [{"type": "text", "text": value}]}


async def _call_tool(name: str, args: dict) -> str:
    if name == "search_knowledge":
        from app.knowledge.router import get_knowledge_router

        query = str(args.get("query") or "").strip()
        if not query:
            return "缺少 query 参数"
        top_k = int(args.get("top_k") or 5)
        result = await get_knowledge_router().retrieve(query, top_k=top_k)
        formatted = get_knowledge_router().format_for_llm(result)
        return formatted or "未检索到相关内容"

    if name == "search_external":
        from app.services.external_search_service import format_items, search_external

        query = str(args.get("query") or "").strip()
        if not query:
            return "缺少 query 参数"
        result = await search_external(query, limit=int(args.get("limit") or 3))
        if not result.get("ok"):
            return f"外部检索暂不可用：{result.get('error') or '未知错误'}"
        items = result.get("items") or []
        if not items:
            return "外部检索未找到相关条目"
        return f"来源：{result.get('provider') or '外部知识源'}\n" + format_items(items)

    if name == "analyze_code_ast":
        from app.services.ast_service import analyze_code, features_to_text

        code = str(args.get("code") or "")
        if not code.strip():
            return "缺少 code 参数"
        return features_to_text(analyze_code(code))

    if name == "execute_code":
        from app.services.sandbox_service import execute_python

        code = str(args.get("code") or "")
        if not code.strip():
            return "缺少 code 参数"
        timeout = args.get("timeout")
        result = execute_python(code, timeout=int(timeout) if timeout else None)
        parts = [f"success={result.success}", f"耗时={result.execution_time:.3f}s"]
        if result.output:
            parts.append("输出:\n" + result.output)
        if result.error:
            parts.append("错误:\n" + result.error)
        if result.timed_out:
            parts.append("执行超时")
        return "\n".join(parts)

    if name == "get_learning_path":
        from app.services.graph_service import get_graph

        graph = get_graph()
        node_id = str(args.get("node_id") or "").strip()
        node_name = str(args.get("node_name") or "").strip()
        if not node_id and node_name:
            matched = graph.search_nodes(node_name, top_k=1)
            node_id = matched[0]["id"] if matched else ""
        if not node_id:
            return "未找到该知识点，请改用 node_id 或更准确的名称"
        node = graph.get_node(node_id)
        if not node:
            return f"节点不存在: {node_id}"
        ups = graph.get_upstream(node_id)
        downs = graph.get_downstream(node_id)
        lines = [f"知识点：{node.get('name', node_id)}（{node.get('category', '')}）"]
        if node.get("description"):
            lines.append("说明：" + str(node["description"]))
        lines.append("前置：" + ("、".join(u.get("name", u["id"]) for u in ups) or "无"))
        lines.append("后续：" + ("、".join(d.get("name", d["id"]) for d in downs) or "无"))
        return "\n".join(lines)

    raise ValueError(f"未知工具: {name}")


async def handle(request: dict) -> Any:
    method = request.get("method", "")
    req_id = request.get("id")

    def ok(result: Any) -> dict:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        return ok({
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
    if method.startswith("notifications/"):
        return None
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        params = request.get("params") or {}
        name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            output = await _call_tool(name, arguments)
            return ok(_text(output))
        except Exception as exc:  # 工具失败以 isError 返回，不让进程退出
            print(f"[mcp] tool error: {exc}", file=sys.stderr)
            return ok({"content": [{"type": "text", "text": f"工具执行失败：{exc}"}], "isError": True})
    return err(-32601, f"Method not found: {method}")


async def serve() -> None:
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            print("[mcp] invalid json", file=sys.stderr)
            continue
        response = await handle(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()
