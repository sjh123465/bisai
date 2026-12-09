"""知识图谱服务 — 基于 NetworkX + JSON 持久化

每个专业一份图谱文件（``data/graphs/<major>.json``），按专业缓存实例；
``get_graph()`` 缺省返回计算机科学，保持原有调用方不受影响。
"""
import json
import os
import shutil
import networkx as nx
from typing import Optional
from app.core.config import get_settings
from app.core.jsonio import atomic_write_json, path_lock
from app.core.logger import get_logger
from app.knowledge.majors import MAJORS

logger = get_logger("graph")

DEFAULT_MAJOR_ID = "cs"


class KnowledgeGraph:
    def __init__(self, major_id: str = DEFAULT_MAJOR_ID):
        # 白名单校验：避免任何调用方把原始输入拼进文件名造成路径穿越
        if major_id not in MAJORS:
            raise ValueError(f"未知专业: {major_id}")
        self.cfg = get_settings()
        self.major_id = major_id
        os.makedirs(self.cfg.graph_dir, exist_ok=True)
        self.file = os.path.join(self.cfg.graph_dir, f"{major_id}.json")
        self.graph = nx.DiGraph()
        self._migrate_legacy()
        self._load()

    def _migrate_legacy(self):
        """旧版单文件图谱 → graphs/cs.json（仅迁移一次，保留用户手工添加的节点）。"""
        if (self.major_id != DEFAULT_MAJOR_ID or os.path.exists(self.file)
                or not os.path.exists(self.cfg.graph_file)):
            return
        try:
            shutil.copyfile(self.cfg.graph_file, self.file)
            logger.info(f"📦 已迁移旧图谱 {self.cfg.graph_file} -> {self.file}")
        except OSError as e:
            logger.warning(f"旧图谱迁移失败，将从种子重建: {e}")

    # ---------- 持久化 ----------
    def _load(self):
        if os.path.exists(self.file):
            try:
                with open(self.file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for node in data.get("nodes", []):
                    self.graph.add_node(node["id"], **{k: v for k, v in node.items() if k != "id"})
                for edge in data.get("edges", []):
                    attrs = {k: v for k, v in edge.items() if k not in ("source", "target")}
                    self.graph.add_edge(edge["source"], edge["target"], **attrs)
                logger.info(
                    f"📂 [{self.major_id}] 图谱加载完成: {self.graph.number_of_nodes()} 节点, "
                    f"{self.graph.number_of_edges()} 边"
                )
            except Exception as e:
                logger.error(f"[{self.major_id}] 图谱加载失败: {e}")
                self.graph = nx.DiGraph()
        else:
            logger.info(f"📂 [{self.major_id}] 未找到图谱文件，创建空图谱")

    def save(self):
        data = {
            "nodes": [{"id": nid, **attrs} for nid, attrs in self.graph.nodes(data=True)],
            "edges": [{"source": u, "target": v, **attrs} for u, v, attrs in self.graph.edges(data=True)],
        }
        with path_lock(self.file):
            atomic_write_json(self.file, data)
        logger.info(
            f"💾 [{self.major_id}] 图谱已保存: "
            f"{self.graph.number_of_nodes()} 节点, {self.graph.number_of_edges()} 边"
        )

    # ---------- 基础操作 ----------
    def add_node(self, node_id: str, name: str, category: str = "concept", **attrs):
        self.graph.add_node(node_id, name=name, category=category, **attrs)

    def add_edge(self, source: str, target: str, relation: str = "related"):
        self.graph.add_edge(source, target, relation=relation)

    def get_node(self, node_id: str) -> Optional[dict]:
        if node_id not in self.graph:
            return None
        return {"id": node_id, **self.graph.nodes[node_id]}

    def all_nodes(self) -> list[dict]:
        return [{"id": nid, **attrs} for nid, attrs in self.graph.nodes(data=True)]

    # ---------- 检索 ----------
    def search_nodes(self, query: str, top_k: int = 5) -> list[dict]:
        """模糊搜索节点（ID / name / aliases），支持双向包含。

        既支持「红」→「红黑树」这类短查询，也支持
        「红黑树的五条性质是什么」→「红黑树」这类自然语言长问句：
        后者要求节点名（或别名）出现在问题里，否则整句永远无法成为节点名的子串。

        排序在同分时看「出现在问题中的位置」，越靠前越优先：
        「红黑树和 AVL 树有什么区别」应把红黑树排在 AVL 之前。
        例外是「X的Y」：若 Y 也是具体知识点（操作/算法/结构），X 只是修饰语，
        如「二叉树的中序遍历」应以中序遍历为主；但「堆排序的时间复杂度」里
        「时间复杂度」属于通用概念，主语仍是堆排序。
        """
        q = (query or "").strip().lower()
        if not q:
            return []
        scored = []
        for nid, attrs in self.graph.nodes(data=True):
            nid_l = nid.lower()
            name = str(attrs.get("name", "")).lower()
            aliases = [str(a).lower() for a in attrs.get("aliases") or [] if a]
            score = 0.0
            # 隐含「在问题里出现的位置」，没出现则排到末尾
            pos = len(q) + 1
            hits = []  # 名称/别名在问题中的出现位置
            if q == nid_l or q == name:
                score += 12
                pos = 0
            else:
                if q in nid_l:
                    score += 6
                elif q in name:
                    score += 5
                # 反向包含：节点名/别名出现在问题里（长问句的主要命中路径）
                for term in [name] + aliases:
                    if term and term != q and term in q:
                        spot = q.find(term)
                        score += 6
                        pos = min(pos, spot)
                        hits.append((term, spot))
                if nid_l != q and nid_l in q:
                    score += 5
                    pos = min(pos, q.find(nid_l))
                # 别名作为查询子串：如「邻接表」→ graph_representation
                if any(q in alias for alias in aliases):
                    score += 4
            if score > 0:
                scored.append({
                    "score": score,
                    "pos": pos,
                    "len": len(name),
                    "node": {"id": nid, **attrs},
                    "hits": hits,
                })

        # 「X的Y」消歧：若 Y 是具体知识点，把 X 当修饰语降权
        specific_categories = {"operation", "algorithm", "structure"}
        starts = {}
        for item in scored:
            for _, spot in item["hits"]:
                starts.setdefault(spot, []).append(item)
        for item in scored:
            for term, spot in item["hits"]:
                end = spot + len(term)
                if q[end:end + 1] != "的":
                    continue
                head = end + 1
                while q[head:head + 1].isspace():
                    head += 1
                head_items = starts.get(head) or []
                if any(
                    h is not item and h["node"].get("category") in specific_categories
                    for h in head_items
                ):
                    item["score"] -= 2
                    break

        # 同分时先看出现位置，再让更长的节点名优先，避免「堆」压过「堆排序」
        scored.sort(key=lambda x: (-x["score"], x["pos"], -x["len"]))
        return [item["node"] for item in scored[:top_k]]

    def get_neighbors(self, node_id: str, max_depth: int = 2) -> list[dict]:
        """获取节点的多跳邻居，返回子图节点列表"""
        if node_id not in self.graph:
            return []
        visited = {node_id}
        queue = [(node_id, 0)]
        neighbors = []
        while queue:
            curr, depth = queue.pop(0)
            if depth >= max_depth:
                continue
            # 前驱 + 后继
            for n in list(self.graph.successors(curr)) + list(self.graph.predecessors(curr)):
                if n not in visited:
                    visited.add(n)
                    neighbors.append({"id": n, **self.graph.nodes[n]})
                    queue.append((n, depth + 1))
        return neighbors

    def get_upstream(self, node_id: str) -> list[dict]:
        """获取前置节点（有向图前驱）"""
        if node_id not in self.graph:
            return []
        return [{"id": p, **self.graph.nodes[p]} for p in self.graph.predecessors(node_id)]

    def get_downstream(self, node_id: str) -> list[dict]:
        """获取后继节点（有向图后继）"""
        if node_id not in self.graph:
            return []
        return [{"id": s, **self.graph.nodes[s]} for s in self.graph.successors(node_id)]

    def get_stats(self) -> dict:
        """返回图谱统计"""
        categories = {}
        for _, attrs in self.graph.nodes(data=True):
            cat = attrs.get("category", "unknown")
            categories[cat] = categories.get(cat, 0) + 1
        return {
            "nodes": self.graph.number_of_nodes(),
            "edges": self.graph.number_of_edges(),
            "categories": categories,
        }


_graphs: dict[str, KnowledgeGraph] = {}


def get_graph(major_id: str = DEFAULT_MAJOR_ID) -> KnowledgeGraph:
    """按专业取图谱实例；缺省为计算机科学。"""
    if major_id not in _graphs:
        _graphs[major_id] = KnowledgeGraph(major_id)
    return _graphs[major_id]
