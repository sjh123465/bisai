"""GraphRAG 混合检索 — 图谱多跳 + 向量检索 + 规则/Embedding Reranker

Reranker 策略：
- 有智谱 Key → 用 embedding-3（2048 维）对 Top-K 候选文档重新计算余弦相似度
- 无 Key → 用规则（图谱前置关系权重 + 向量距离）重排
"""
from typing import Optional
import re
from app.services.graph_service import get_graph
from app.services.vector_service import get_vector
from app.services.embedding_service import cosine_sim_remote
from app.core.llm_config import LLMConfig
from app.core.logger import get_logger

logger = get_logger("graphrag")

# 规则重排时，图谱节点在向量相似度之外的权重加成
GRAPH_NODE_WEIGHT = 0.3
# 规则重排时词法相关度权重（其余 1 - LEXICAL_WEIGHT 给向量余弦相似度）
LEXICAL_WEIGHT = 0.35
# embedding-3 Reranker 与规则分数的阈值差（小于此值认为接近，才触发 LLM 裁决）
RERANK_THRESHOLD = 0.1
# 对比类问句：拆成多实体分别检索，避免「A 和 B 的区别」只召回其中一个
_COMPARE_RE = re.compile(r"\s*(?:和|与|跟|vs\.?|对比|比较|区别|差异|不同)\s*", re.IGNORECASE)
_LEX_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]+")


def _lexical_score(query: str, text: str) -> float:
    """轻量词法相关度：中英文按字符二元组重叠，用于混合检索重排。"""
    q_words = _LEX_RE.findall((query or "").lower())
    t_words = _LEX_RE.findall((text or "").lower())
    if not q_words or not t_words:
        return 0.0
    q_grams = {w[i:i + 2] for w in q_words for i in range(max(1, len(w) - 1))}
    t_grams = {w[i:i + 2] for w in t_words for i in range(max(1, len(w) - 1))}
    if not q_grams:
        return 0.0
    return len(q_grams & t_grams) / len(q_grams)


class GraphRAGService:
    def __init__(self, major_id: str = "cs"):
        self.major_id = major_id
        self.graph = get_graph(major_id)
        self.vector = get_vector(major_id)

    async def retrieve(
        self,
        query: str,
        graph_depth: int = 2,
        vector_top_k: int = 5,
        node_top_k: int = 5,
        config: Optional[LLMConfig] = None,
        mode: str = "full",
        graph_weight: float = GRAPH_NODE_WEIGHT,
        lexical_weight: float = LEXICAL_WEIGHT,
    ) -> dict:
        """
        混合检索 + Reranker：
        1. 图谱节点模糊匹配 → 多跳邻居
        2. 向量粗检索 Top-K
        3. Reranker 重排序：有智谱 Key 用 embedding-3，否则规则

        mode 仅用于评测消融，不影响默认链路：
        - vector：只用向量
        - vector_graph：向量 + 图谱扩展（不重排）
        - vector_graph_lexical：向量 + 图谱扩展 + 词法重排（不加图谱权重）
        - full：完整混合重排

        graph_weight / lexical_weight 仅影响规则重排，默认值保持原线上行为；
        由 scripts/tune_retrieval.py 做超参扫描时显式传入。
        """
        if mode not in ("vector", "vector_graph", "vector_graph_lexical", "full"):
            mode = "full"

        # 1. 图谱检索（对比类问句会拆成多实体分别召回）
        matched_nodes = [] if mode == "vector" else self._match_nodes(query, top_k=node_top_k)
        graph_context = []
        seen_ids = set()
        for node in matched_nodes:
            node_id = node["id"]
            if node_id not in seen_ids:
                graph_context.append(node)
                seen_ids.add(node_id)
            neighbors = self.graph.get_neighbors(node_id, max_depth=graph_depth)
            for nb in neighbors:
                if nb["id"] not in seen_ids:
                    graph_context.append(nb)
                    seen_ids.add(nb["id"])

        # 2. 向量粗检索（多取一倍候选，交给混合重排；词法信号可补回向量漏召）
        vector_results = await self.vector.query(query, top_k=vector_top_k * 2)

        # 2.5 用向量片段的 chapter 元数据反哺图谱：
        # 自然语言长问句往往匹配不到节点名（如「最坏 O(n²)」），但向量片段带有 chapter，
        # 可据此把对应知识点及其邻居补进图谱上下文，避免 GraphRAG 退化成纯向量检索。
        for chunk in vector_results:
            if mode == "vector":
                break
            node_id = (chunk.get("metadata") or {}).get("chapter")
            if not node_id or node_id in seen_ids:
                continue
            node = self.graph.get_node(node_id)
            if not node:
                continue
            graph_context.append(node)
            seen_ids.add(node_id)
            for nb in self.graph.get_neighbors(node_id, max_depth=graph_depth):
                if nb["id"] not in seen_ids:
                    graph_context.append(nb)
                    seen_ids.add(nb["id"])

        upstream_map = {}
        downstream_map = {}
        for node in graph_context[:3]:
            upstream_map[node["id"]] = self.graph.get_upstream(node["id"])
            downstream_map[node["id"]] = self.graph.get_downstream(node["id"])

        # 3. Reranker
        vector_results = await self._rerank(
            query, vector_results, config, mode,
            graph_weight=graph_weight, lexical_weight=lexical_weight, node_top_k=node_top_k,
        )

        return {
            "query": query,
            "graph_nodes": graph_context,
            "graph_upstream": upstream_map,
            "graph_downstream": downstream_map,
            "vector_chunks": vector_results,
        }

    def _match_nodes(self, query: str, top_k: int = 5) -> list[dict]:
        """图谱节点匹配：整句优先，对比类问句再按实体拆分补齐。

        「红黑树和 AVL 树有什么区别」这类问题包含两个实体，
        只按整句打分容易让其中一侧挤不进 Top-K，拆开各搜一次更稳。
        """
        nodes = self.graph.search_nodes(query, top_k=top_k)
        seen = {n["id"] for n in nodes}
        if _COMPARE_RE.search(query):
            for part in _COMPARE_RE.split(query):
                part = part.strip()
                if len(part) < 2:
                    continue
                for node in self.graph.search_nodes(part, top_k=2):
                    if node["id"] not in seen:
                        nodes.append(node)
                        seen.add(node["id"])
        return nodes

    async def _rerank(
        self,
        query: str,
        candidates: list[dict],
        config: Optional[LLMConfig],
        mode: str = "full",
        graph_weight: float = GRAPH_NODE_WEIGHT,
        lexical_weight: float = LEXICAL_WEIGHT,
        node_top_k: int = 5,
    ) -> list[dict]:
        """对向量候选重排序。优先用 embedding-3，失败则规则。"""
        if len(candidates) <= 1 or mode in ("vector", "vector_graph"):
            return candidates

        # 尝试 embedding-3 重排（仅完整链路，避免评测消融引入外部变量）
        if config and mode == "full":
            texts = [c["text"] for c in candidates]
            scores = await cosine_sim_remote(query, texts, config)
            if scores and len(scores) == len(candidates):
                lex = [_lexical_score(query, c["text"]) for c in candidates]
                combined = [0.8 * float(s) + 0.2 * lex_score for s, lex_score in zip(scores, lex, strict=False)]
                reranked = sorted(
                    zip(candidates, combined, strict=False), key=lambda x: -x[1]
                )
                logger.info(f"🔁 Hybrid Reranker(embedding-3+lexical): {len(candidates)} 候选已重排")
                return [c for c, _ in reranked]

        # 规则重排：向量相似度 (1 - lexical_weight) + 词法相关度 lexical_weight；
        # 完整链路再叠加图谱节点权重 graph_weight
        graph_ids = set() if mode == "vector_graph_lexical" else set(
            n["id"] for n in self._match_nodes(query, top_k=node_top_k)
        )
        scored = []
        for c in candidates:
            dist = c.get("distance", 1.0)
            base = (1.0 - lexical_weight) * (1.0 - dist) + lexical_weight * _lexical_score(query, c["text"])
            # 如果该文档关联图谱节点，加权重
            chapter = c.get("metadata", {}).get("chapter", "")
            if chapter in graph_ids:
                base += graph_weight
            scored.append((c, base))
        scored.sort(key=lambda x: -x[1])
        logger.info(f"🔁 Hybrid Reranker(规则+lexical): {len(candidates)} 候选已重排")
        return [c for c, _ in scored]

    def format_for_llm(self, retrieved: dict, max_chunks: int = 4) -> str:
        parts = []

        if retrieved["graph_nodes"]:
            parts.append("## 📌 知识图谱匹配节点")
            for node in retrieved["graph_nodes"][:8]:
                line = f"- [{node['id']}] {node.get('name', node['id'])} ({node.get('category', 'concept')})"
                desc = node.get("description", "")
                if desc:
                    line += f"\n  说明: {desc}"
                parts.append(line)

            for nid, ups in retrieved.get("graph_upstream", {}).items():
                if ups:
                    names = [u.get("name", u["id"]) for u in ups]
                    parts.append(f"  ⬅️ [{nid}] 的前置知识: {', '.join(names)}")
            for nid, downs in retrieved.get("graph_downstream", {}).items():
                if downs:
                    names = [d.get("name", d["id"]) for d in downs]
                    parts.append(f"  ➡️ [{nid}] 的后续知识: {', '.join(names)}")

        if retrieved["vector_chunks"]:
            parts.append("\n## 📖 教材相关片段")
            for i, chunk in enumerate(retrieved["vector_chunks"][:max_chunks], 1):
                source = chunk.get("metadata", {}).get("source", "未知")
                parts.append(f"[片段{i} | 来源: {source}]\n{chunk['text']}")

        return "\n".join(parts)


_graphrags: dict[str, GraphRAGService] = {}


def get_graphrag(major_id: str = "cs") -> GraphRAGService:
    """按专业取 GraphRAG 实例；缺省为计算机科学。"""
    if major_id not in _graphrags:
        _graphrags[major_id] = GraphRAGService(major_id)
    return _graphrags[major_id]
