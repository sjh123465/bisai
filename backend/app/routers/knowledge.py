"""知识图谱路由 — 支持按专业（cs / math / physics / econ）查询。

读接口公开；写接口仅教师可用，避免任何访问者篡改内置图谱。
"""
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from app.core.security import require_role
from app.knowledge.majors import DEFAULT_MAJOR_ID, MAJORS, get_major, list_majors
from app.services.graph_service import KnowledgeGraph, get_graph

router = APIRouter(prefix="/api/knowledge", tags=["知识图谱"])

_EVAL_FILE = Path(__file__).resolve().parents[2] / "data" / "eval_summary.json"
_ABLATION_FILE = Path(__file__).resolve().parents[2] / "data" / "eval_ablation.json"


class MajorInfo(BaseModel):
    id: str
    name: str
    nodes: int
    edges: int
    documents: int


class MajorsResponse(BaseModel):
    majors: List[MajorInfo]


class GraphStats(BaseModel):
    nodes: int
    edges: int
    categories: Dict[str, int]


class GraphPayload(BaseModel):
    nodes: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]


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


class GapRequest(BaseModel):
    concepts: List[str] = []
    mastery: Dict[str, float] = {}
    majors: Optional[List[str]] = None


def _graph_for(major: Optional[str]) -> KnowledgeGraph:
    """按专业名/ID 取图谱；未知专业返回 404，缺省为计算机科学。"""
    if not major:
        return get_graph(DEFAULT_MAJOR_ID)
    found = get_major(major)
    if found is None:
        raise HTTPException(status_code=404, detail=f"未知专业: {major}")
    return get_graph(found.id)


def _find_node_any(concept_id: str, majors: Optional[list[str]] = None):
    """跨专业查找知识点，返回 (图谱, 节点)；找不到返回 (None, None)。"""
    ids = majors or [m.id for m in MAJORS.values()]
    for raw in ids:
        found = get_major(raw)
        if found is None:
            continue
        graph = get_graph(found.id)
        node = graph.get_node(concept_id)
        if node:
            return graph, node
    return None, None


@router.get("/majors", response_model=MajorsResponse)
async def majors():
    """可选专业列表（前端选择器 / 知识范围面板使用）。"""
    return {"majors": list_majors()}


@router.get("/stats", response_model=GraphStats)
async def graph_stats(major: Optional[str] = None):
    """图谱统计"""
    return _graph_for(major).get_stats()


@router.get("/nodes", response_model=List[Dict[str, Any]])
async def list_nodes(category: Optional[str] = None, top: int = 100,
                     major: Optional[str] = None):
    """列出所有节点，可按 category 过滤"""
    nodes = _graph_for(major).all_nodes()
    if category:
        nodes = [n for n in nodes if n.get("category") == category]
    return nodes[:top]


@router.get("/search", response_model=List[Dict[str, Any]])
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


@router.post("/gaps")
async def knowledge_gaps(req: GapRequest):
    """知识缺口诊断：返回薄弱知识点的前置掌握情况（缺失前置优先）。"""
    gaps = []
    for cid in req.concepts[:8]:
        graph, node = _find_node_any(cid, req.majors)
        if node is None:
            continue
        prereqs = []
        for up in graph.get_upstream(cid)[:3]:
            pid = up.get("id")
            mastery = req.mastery.get(pid)
            missing = mastery is None or float(mastery) < 0.6
            prereqs.append({
                "concept_id": pid,
                "concept_name": up.get("name", pid),
                "mastery": mastery,
                "missing": missing,
            })
        prereqs.sort(key=lambda x: not x["missing"])
        gaps.append({
            "concept_id": cid,
            "concept_name": node.get("name", cid),
            "major": graph.major_id,
            "mastery": req.mastery.get(cid),
            "prerequisites": prereqs,
        })
    return {"gaps": gaps}


@router.get("/eval/summary")
async def eval_summary():
    """返回最近一次检索评测摘要；未运行过评测时 available=false。"""
    if not _EVAL_FILE.exists():
        return {"available": False}
    try:
        data = json.loads(_EVAL_FILE.read_text(encoding="utf-8"))
        return {"available": True, **data}
    except (OSError, json.JSONDecodeError):
        return {"available": False}


@router.get("/eval/ablation")
async def eval_ablation():
    """返回检索消融结果（向量/图谱/词法/完整链路）；未运行过时 available=false。"""
    if not _ABLATION_FILE.exists():
        return {"available": False}
    try:
        data = json.loads(_ABLATION_FILE.read_text(encoding="utf-8"))
        return {"available": True, **data}
    except (OSError, json.JSONDecodeError):
        return {"available": False}


@router.get("/graph", response_model=GraphPayload)
async def export_graph(request: Request, major: Optional[str] = None):
    """导出完整图（前端可视化用）；带 ETag，客户端可条件请求拿到 304。"""
    g = _graph_for(major)
    nodes = [{"id": nid, **attrs} for nid, attrs in g.graph.nodes(data=True)]
    edges = [{"source": u, "target": v, **attrs} for u, v, attrs in g.graph.edges(data=True)]
    raw = json.dumps(
        {"nodes": nodes, "edges": edges},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    etag = '"' + hashlib.sha1(raw.encode("utf-8")).hexdigest() + '"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=raw, media_type="application/json", headers=headers)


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
