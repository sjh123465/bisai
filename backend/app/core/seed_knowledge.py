"""种子数据初始化 — 按专业灌入图谱与向量库。

每个专业独立存储：图谱写入 ``data/graphs/<major>.json``，
Chroma 使用独立集合 ``major_<id>``，互不干扰。
"""
import asyncio

from app.core.logger import get_logger
from app.knowledge.majors import MAJORS
from app.services.graph_service import get_graph
from app.services.vector_service import get_vector

logger = get_logger("seed")


async def init_knowledge_base():
    """初始化全部专业的图谱与向量库（幂等）。"""
    for major in MAJORS.values():
        # 1. 图谱节点与关系（add_node 幂等，已有数据目录也能补上别名）
        g = get_graph(major.id)
        for nid, name, cat, desc in major.nodes:
            g.add_node(nid, name, category=cat, description=desc,
                       aliases=major.aliases.get(nid, []))
        for src, tgt, rel in major.edges:
            if g.get_node(src) and g.get_node(tgt):
                g.add_edge(src, tgt, relation=rel)
        # 清理旧版本遗留、当前版本已合并/精简的节点
        for nid in major.obsolete:
            if nid in g.graph:
                g.graph.remove_node(nid)
        g.save()
        logger.info(f"✅ {major.name}图谱初始化完成: {g.get_stats()}")

        # 2. 教材片段
        v = get_vector(major.id)
        existing = v.count()
        if existing == 0:
            await v.add_documents(major.vector_docs)
            logger.info(f"✅ {major.name}向量库初始化完成: {v.count()} 条文档")
        else:
            logger.info(f"📚 {major.name}向量库已有 {existing} 条文档，跳过初始化")


if __name__ == "__main__":
    asyncio.run(init_knowledge_base())
