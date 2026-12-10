# -*- coding: utf-8 -*-
"""检索质量评测：按专业计算 Recall@5 与 MRR

运行：
    cd backend && python scripts/eval_retrieval.py            # 全部专业
    cd backend && python scripts/eval_retrieval.py --major math

数据：question -> 期望命中的知识图谱节点 id
说明：不使用任何外部 Key，走本地 bge-small 向量 + 图谱召回 + 规则重排，
      与「学生未配置智谱 Key」时的真实链路一致。
"""
import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.seed_knowledge import init_knowledge_base  # noqa: E402
from app.services.graphrag_service import get_graphrag  # noqa: E402

TOP_K = 5

# 尽量使用自然语言而不是节点名，避免“照着名字搜”的高估
CASES = {
    "cs": [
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
    ],
    "math": [
        ("两个重要极限分别是什么", "important_limit"),
        ("等价无穷小替换什么时候不能用", "equivalent_infinitesimal"),
        ("洛必达法则的使用条件", "lhopital"),
        ("拉格朗日中值定理的结论", "lagrange_mvt"),
        ("泰勒公式的拉格朗日余项", "taylor_formula"),
        ("函数在一点可导为什么一定连续", "differentiability_continuity"),
        ("牛顿莱布尼茨公式怎么用", "newton_leibniz"),
        ("变上限积分求导法则", "variable_upper_limit"),
        ("一阶线性微分方程的积分因子", "linear_first_order"),
        ("交错级数的莱布尼茨判别法", "alternating_series"),
        ("幂级数的收敛半径怎么求", "convergence_radius"),
        ("二重积分极坐标下的面积元", "polar_coordinates"),
        ("条件极值怎么用拉格朗日乘数法", "lagrange_multiplier"),
        ("二元函数极值的判别方法", "multivariable_extremum"),
        ("无穷小和无穷大的关系", "infinitesimal"),
        ("曲线拐点的判定", "inflection"),
        ("分部积分法适用什么积分", "integration_by_parts"),
        ("二阶常系数齐次方程的特征方程", "characteristic_equation"),
    ],
    "physics": [
        ("牛顿第二定律适用于什么参考系", "newton_laws"),
        ("动量守恒的条件是什么", "momentum_conservation"),
        ("简谐振动的周期由什么决定", "simple_harmonic"),
        ("单摆周期公式", "simple_pendulum"),
        ("驻波的波节间距是多少", "standing_wave"),
        ("热力学第一定律的表达式", "first_law_thermo"),
        ("卡诺循环的效率", "carnot_cycle"),
        ("高斯定理怎么求电场强度", "gauss_law"),
        ("安培环路定理的内容", "ampere_loop_law"),
        ("法拉第电磁感应定律", "faraday_law"),
        ("杨氏双缝干涉条纹间距", "young_double_slit"),
        ("单缝衍射暗纹条件", "single_slit_diffraction"),
        ("光电效应的截止频率", "photoelectric_effect"),
        ("不确定关系说明什么", "uncertainty_principle"),
        ("洛伦兹力的方向怎么判断", "lorentz_force"),
        ("熵增原理", "entropy"),
    ],
    "econ": [
        ("市场均衡价格是怎么形成的", "equilibrium_price"),
        ("需求价格弹性和总收入的关系", "demand_elasticity"),
        ("预算线与无差异曲线相切表示什么", "consumer_equilibrium"),
        ("边际效用递减规律", "diminishing_marginal_utility"),
        ("边际成本与平均成本的关系", "marginal_cost"),
        ("完全竞争厂商长期利润为什么为零", "perfect_competition"),
        ("垄断厂商怎么定价", "monopoly"),
        ("纳什均衡和囚徒困境", "nash_equilibrium"),
        ("负外部性为什么导致市场失灵", "externality"),
        ("公共物品为什么供给不足", "public_goods"),
        ("GDP和GNP的区别", "gnp"),
        ("CPI衡量什么", "cpi"),
        ("乘数效应怎么计算", "multiplier_effect"),
        ("央行提高存款准备金率的影响", "reserve_requirement"),
        ("菲利普斯曲线", "phillips_curve"),
        ("比较优势理论", "comparative_advantage"),
    ],
}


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


async def eval_major(major_id: str) -> tuple[int, int, float]:
    graphrag = get_graphrag(major_id)
    cases = CASES[major_id]
    hits = 0
    rr_sum = 0.0
    print(f"\n===== {major_id}（{len(cases)} 条）=====")
    for question, expected in cases:
        data = await graphrag.retrieve(question, vector_top_k=TOP_K)
        ranked = combined_ranking(data)
        top = ranked[:TOP_K]
        hit = expected in top
        rank = ranked.index(expected) + 1 if expected in ranked else 0
        hits += 1 if hit else 0
        rr_sum += (1.0 / rank) if rank else 0.0
        print("%s %-34s expect=%-22s rank=%s" % (
            "✓" if hit else "✗", question, expected, rank or "-"))
    total = len(cases)
    recall = hits / float(total)
    mrr = rr_sum / float(total)
    print("用例数: %d" % total)
    print("Recall@%d: %.1f%% (%d/%d)" % (TOP_K, recall * 100, hits, total))
    print("MRR: %.3f" % mrr)
    return hits, total, mrr


async def main() -> None:
    parser = argparse.ArgumentParser(description="按专业评测 GraphRAG 检索质量")
    parser.add_argument("--major", default="all", choices=["all", *CASES.keys()])
    parser.add_argument(
        "--fail-under", type=float, default=0.0,
        help="总体 Recall@K 低于该值时以退出码 1 结束（供 CI 冒烟使用）",
    )
    args = parser.parse_args()

    # 保证图谱与向量库已就绪（幂等，首次运行会写入教材片段向量）
    await init_knowledge_base()

    majors = list(CASES) if args.major == "all" else [args.major]
    total_hits = total_cases = 0
    mrr_sum = 0.0
    per_major = {}
    for major_id in majors:
        hits, total, mrr = await eval_major(major_id)
        per_major[major_id] = {
            "recall": round(hits / float(total), 4) if total else 0.0,
            "mrr": round(mrr, 3),
            "total": total,
        }
        total_hits += hits
        total_cases += total
        mrr_sum += mrr * total
    print("\n===== 总计 =====")
    print("用例数: %d" % total_cases)
    overall_recall = total_hits / float(total_cases)
    print("Recall@%d: %.1f%% (%d/%d)" % (
        TOP_K, overall_recall * 100, total_hits, total_cases))
    overall_mrr = mrr_sum / float(total_cases)
    print("MRR: %.3f" % overall_mrr)

    summary = {
        "recall_at_5": round(overall_recall, 4),
        "mrr": round(overall_mrr, 3),
        "total": total_cases,
        "top_k": TOP_K,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "majors": per_major,
    }
    out = Path(__file__).resolve().parent.parent / "data" / "eval_summary.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("评测摘要已写入:", out)

    if args.fail_under and overall_recall < args.fail_under:
        print("❌ Recall@%d 低于阈值 %.0f%%，退出码 1" % (TOP_K, args.fail_under * 100))
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
