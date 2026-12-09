"""知识图谱自然语言检索测试。"""
from app.knowledge.majors.computer_science import ALIASES
from app.services.graph_service import get_graph


def _ensure_aliases():
    """测试数据目录可能来自旧版本图谱，这里补齐别名，保证检索逻辑可独立验证"""
    g = get_graph()
    for nid, aliases in ALIASES.items():
        if g.get_node(nid) is not None:
            g.graph.nodes[nid]["aliases"] = aliases


def test_search_nodes_matches_natural_language_query():
    ids = [n["id"] for n in get_graph().search_nodes("红黑树的五条性质是什么", top_k=5)]
    assert ids[0] == "red_black_tree"


def test_search_nodes_matches_alias_instead_of_node_name():
    _ensure_aliases()
    ids = [n["id"] for n in get_graph().search_nodes("邻接矩阵和邻接表怎么选", top_k=5)]
    assert ids[0] == "graph_representation"


def test_search_nodes_comparison_prefers_first_entity():
    ids = [n["id"] for n in get_graph().search_nodes("红黑树和 AVL 树有什么区别", top_k=5)]
    assert ids[0] == "red_black_tree"


def test_search_nodes_matches_english_acronyms_in_query():
    ids = [n["id"] for n in get_graph().search_nodes("DFS 和 BFS 有什么区别", top_k=5)]
    assert {"dfs", "bfs"} <= set(ids[:2])


def test_search_nodes_treats_modifier_before_de_as_context():
    ids = [n["id"] for n in get_graph().search_nodes("二叉树的中序遍历顺序", top_k=5)]
    assert ids[0] == "inorder"


def test_search_nodes_keeps_short_query_behavior():
    ids = [n["id"] for n in get_graph().search_nodes("红", top_k=5)]
    assert "red_black_tree" in ids
