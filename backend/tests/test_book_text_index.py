"""书架词法索引（SQLite FTS5 + CJK bigram）单元测试。"""
from app.services.book_text_index import (
    BookTextIndex,
    build_match_query,
    cjk_tokens,
    index_stats,
    tokenize_for_index,
)


def test_cjk_tokens_bigram_and_latin():
    toks = cjk_tokens("红黑树 TCP/IP 三次握手")
    assert "红黑" in toks and "黑树" in toks
    assert "三次" in toks and "次握" in toks and "握手" in toks
    assert "tcp" in toks and "ip" in toks
    # 单字不会变成两字 gram 之外的脏 token
    assert cjk_tokens("树") == ["树"]


def test_tokenize_for_index_is_space_separated():
    text = tokenize_for_index("红黑树是一种自平衡二叉查找树，支持 O(log n) 查询")
    assert " " in text
    assert "红黑" in text and "log" in text and "查询" in text


def test_build_match_query_filters_question_stopwords():
    query = build_match_query("红黑树的性质是什么")
    assert '"红黑"' in query and '"黑树"' in query
    assert '"什么"' not in query and '"的是"' not in query
    # 纯疑问词时回退为全部 token，而不是空查询
    assert build_match_query("什么") != ""


def test_book_text_index_upsert_search_remove(tmp_path):
    idx = BookTextIndex(tmp_path / "fts.sqlite3")
    chunks_a = [
        {"index": 0, "text": "红黑树是一种自平衡二叉查找树，根节点是黑色。", "chapter": "树", "page": 12},
        {"index": 1, "text": "快速排序采用分治思想，平均时间复杂度 O(n log n)。", "chapter": "排序", "page": 30},
    ]
    chunks_b = [{"index": 0, "text": "萨奇图用于分析自动控制系统的增益与相位关系。", "chapter": "频域", "page": 5}]
    idx.upsert_book("a", "数据结构", chunks_a)
    idx.upsert_book("b", "工程控制论", chunks_b)
    assert idx.count_book("a") == 2 and idx.count_book("b") == 1

    hits = idx.search("红黑树的性质", ["a"], top_k=5)
    assert hits and hits[0]["chunk_key"] == "a:0"
    assert hits[0]["title"] == "数据结构" and hits[0]["page"] == 12
    # 两字中文词也能命中（重叠 bigram 的意义）
    assert idx.search("萨奇", ["b"], top_k=5)[0]["book_id"] == "b"
    # 英文大小写不敏感
    assert idx.search("O(N LOG N)", ["a"], top_k=5)
    # book_ids 过滤：只查 a 时不返回 b 的内容
    assert all(h["book_id"] == "a" for h in idx.search("红黑树 萨奇图", ["a"], top_k=10))
    # 无命中返回空；空查询返回空
    assert idx.search("不存在的术语zzz", ["a"], top_k=5) == []
    assert idx.search("", ["a"], top_k=5) == []

    # 重新入库一本书 = 覆盖旧切片
    idx.upsert_book("a", "数据结构", chunks_a[:1])
    assert idx.count_book("a") == 1
    assert all("快速排序" not in h["text"] for h in idx.search("排序", ["a"], top_k=5))

    idx.remove_book("b")
    assert idx.count_book("b") == 0
    assert idx.search("萨奇", ["b"], top_k=5) == []

    stats = index_stats(tmp_path / "fts.sqlite3")
    assert stats and stats["chunks"] == 1 and stats["books"] == 1
    idx.close()
