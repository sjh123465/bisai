# -*- coding: utf-8 -*-
"""检索质量评测：30 条人工标注问题，计算 Recall@5 与 MRR

运行：cd backend && python scripts/eval_retrieval.py
数据：question -> 期望命中的知识图谱节点 id
说明：不使用任何外部 Key，走本地 bge-small 向量 + 图谱召回 + 规则重排，
      与「学生未配置智谱 Key」时的真实链路一致。
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.graphrag_service import get_graphrag  # noqa: E402

TOP_K = 5

# 30 条问题：尽量使用自然语言而不是节点名，避免“照着名字搜”的高估
CASES = [
    ("数组和链表在随机访问上的差别", "array"),
    ("单链表怎样在 O(1) 时间插入节点", "singly_linked_list"),
    ("双向链表比单链表多了什么", "doubly_linked_list"),
    ("栈和队列分别适合什么场景", "stack"),
    ("循环队列怎么判断队满", "queue"),
    ("双端队列支持哪些操作", "deque"),
    ("二叉搜索树查找一个值的过程", "binary_search_tree"),
    ("BST 删除有两个孩子的节点怎么办", "bst_delete"),
    ("AVL 树如何通过旋转保持平衡", "avl_rotation"),
    ("红黑树和 AVL 树有什么区别", "red_black_tree"),
    ("红黑树插入后颜色怎么调整", "rbt_insert"),
    ("堆排序的时间复杂度是多少", "heap_sort"),
    ("完全二叉树和满二叉树的区别", "complete_binary_tree"),
    ("二叉树的中序遍历顺序", "inorder"),
    ("层序遍历需要借助什么数据结构", "level_order"),
    ("邻接矩阵和邻接表怎么选", "graph_representation"),
    ("DFS 和 BFS 的区别", "dfs"),
    ("Dijkstra 为什么不能处理负权边", "dijkstra"),
    ("Floyd 算法的时间复杂度", "floyd"),
    ("Kruskal 和 Prim 的适用场景", "kruskal"),
    ("并查集怎么做路径压缩", "union_find"),
    ("拓扑排序能解决什么问题", "topological_sort"),
    ("归并排序的空间复杂度", "merge_sort"),
    ("快速排序最坏情况为什么是 O(n^2)", "quick_sort"),
    ("二分查找的边界条件怎么写", "binary_search"),
    ("动态规划和贪心的区别", "dynamic_programming"),
    ("回溯法怎么剪枝", "backtracking"),
    ("进程和线程的区别", "process"),
    ("死锁的四个必要条件", "deadlock"),
    ("TCP 三次握手为什么不能是两次", "tcp_handshake"),
    ("B+ 树为什么适合做数据库索引", "b_plus_tree"),
    ("事务的 ACID 特性", "acid"),
    ("HTTP 和 HTTPS 的区别", "http"),
    ("虚拟内存和页面置换算法", "virtual_memory"),
]


def combined_ranking(data: dict) -> list:
    """把「图谱节点 + 向量片段所属章节」按模型实际看到的顺序合并成一条排名"""
    ranked = []
    for node in data.get("graph_nodes", []):
        nid = node.get("id")
        if nid and nid not in ranked:
            ranked.append(nid)
    for chunk in data.get("vector_chunks", []):
        nid = (chunk.get("metadata") or {}).get("chapter")
        if nid and nid not in ranked:
            ranked.append(nid)
    return ranked


async def main() -> None:
    graphrag = get_graphrag()
    hits = 0
    rr_sum = 0.0
    rows = []
    for question, expected in CASES:
        data = await graphrag.retrieve(question, vector_top_k=TOP_K)
        ranked = combined_ranking(data)
        top = ranked[:TOP_K]
        hit = expected in top
        rank = ranked.index(expected) + 1 if expected in ranked else 0
        hits += 1 if hit else 0
        rr_sum += (1.0 / rank) if rank else 0.0
        rows.append((question, expected, rank, hit, top))
        print("%s %-34s expect=%-22s rank=%s" % ("✓" if hit else "✗", question, expected, rank or "-"))

    total = len(CASES)
    recall = hits / float(total)
    mrr = rr_sum / float(total)
    print("\n用例数: %d" % total)
    print("Recall@%d: %.1f%% (%d/%d)" % (TOP_K, recall * 100, hits, total))
    print("MRR: %.3f" % mrr)


if __name__ == "__main__":
    asyncio.run(main())
