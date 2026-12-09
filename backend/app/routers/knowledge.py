"""知识图谱路由 — 支持按专业（cs / math / physics / econ）查询。

读接口公开；写接口仅教师可用，避免任何访问者篡改内置图谱。
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from app.core.security import require_role
from app.knowledge.majors import DEFAULT_MAJOR_ID, get_major, list_majors
from app.services.graph_service import KnowledgeGraph, get_graph

router = APIRouter(prefix="/api/knowledge", tags=["知识图谱"])


class NodeAdd(BaseModel):
    node_id: str
    name: str
    category: str = "concept"
    description: str = ""
    major: str = DEFAULT_MAJOR_ID


class EdgeAdd(BaseModel):
    source: str
    target: str
    relation: str = "related"
    major: str = DEFAULT_MAJOR_ID


def _graph_for(major: Optional[str]) -> KnowledgeGraph:
    """按专业名/ID 取图谱；未知专业返回 404，缺省为计算机科学。"""
    if not major:
        return get_graph(DEFAULT_MAJOR_ID)
    found = get_major(major)
    if found is None:
        raise HTTPException(status_code=404, detail=f"未知专业: {major}")
    return get_graph(found.id)


@router.get("/majors")
async def majors():
    """可选专业列表（前端选择器 / 知识范围面板使用）。"""
    return {"majors": list_majors()}


@router.get("/stats")
async def graph_stats(major: Optional[str] = None):
    """图谱统计"""
    return _graph_for(major).get_stats()


@router.get("/nodes")
async def list_nodes(category: Optional[str] = None, top: int = 100,
                     major: Optional[str] = None):
    """列出所有节点，可按 category 过滤"""
    nodes = _graph_for(major).all_nodes()
    if category:
        nodes = [n for n in nodes if n.get("category") == category]
    return nodes[:top]


@router.get("/search")
async def search(query: str, top_k: int = 10, major: Optional[str] = None):
    """模糊搜索节点"""
    return _graph_for(major).search_nodes(query, top_k=top_k)


@router.get("/node/{node_id}")
async def get_node_detail(node_id: str, depth: int = 2, major: Optional[str] = None):
    """获取节点详情 + 多跳邻居"""
    g = _graph_for(major)
    node = g.get_node(node_id)
    if not node:
        return {"error": "节点不存在"}
    neighbors = g.get_neighbors(node_id, max_depth=depth)
    upstream = g.get_upstream(node_id)
    downstream = g.get_downstream(node_id)
    return {
        "node": node,
        "upstream": upstream,
        "downstream": downstream,
        "neighbors": neighbors,
    }


@router.get("/graph")
async def export_graph(major: Optional[str] = None):
    """导出完整图（前端可视化用）"""
    g = _graph_for(major)
    nodes = [{"id": nid, **attrs} for nid, attrs in g.graph.nodes(data=True)]
    edges = [{"source": u, "target": v, **attrs} for u, v, attrs in g.graph.edges(data=True)]
    return {"nodes": nodes, "edges": edges}


@router.post("/nodes")
async def add_node(node: NodeAdd, _user: dict = Depends(require_role("teacher"))):
    g = _graph_for(node.major)
    g.add_node(node.node_id, node.name, node.category, description=node.description)
    g.save()
    return {"ok": True, "major": g.major_id}


@router.post("/edges")
async def add_edge(edge: EdgeAdd, _user: dict = Depends(require_role("teacher"))):
    g = _graph_for(edge.major)
    g.add_edge(edge.source, edge.target, edge.relation)
    g.save()
    return {"ok": True, "major": g.major_id}
