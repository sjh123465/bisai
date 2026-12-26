"""书架知识点抽取（离线，无 LLM）测试。"""
from app.services.concept_extractor import clean_chapter_title, extract_concepts


def test_clean_chapter_title_strips_numbering_and_noise():
    assert clean_chapter_title("第1章 树结构") == "树结构"
    assert clean_chapter_title("第1章 树") == ""           # 单字章节名过短
    assert clean_chapter_title("2.2 向量 vector") == "向量 vector"
    assert clean_chapter_title("第 3 节  排序算法（补充）") == "排序算法"
    assert clean_chapter_title("1 前言") == ""            # 通用章节名过滤
    assert clean_chapter_title("1万") == ""               # 纯数字/单位
    assert clean_chapter_title("应 用层") == "应用层"      # 合并 CJK 内空格
    assert clean_chapter_title("408计算机网络试题（2024年） / 47") == ""  # 试题噪声
    assert clean_chapter_title("") == ""


def test_extract_concepts_chapters_first_and_terms():
    chunks = []
    for i in range(6):
        chunks.append({
            "chapter": "第1章 红黑树",
            "text": "红黑树是一种自平衡二叉查找树。红黑树的根节点是黑色，插入与删除需要旋转调整。",
        })
    for i in range(6):
        chunks.append({
            "chapter": "第2章 哈希表",
            "text": "哈希表通过哈希函数把键映射到数组下标，哈希冲突可用链地址法解决。",
        })
    concepts = extract_concepts(chunks)
    names = [c["name"] for c in concepts]
    assert names[0] == "红黑树" and concepts[0]["kind"] == "chapter"
    assert "哈希表" in names
    # 术语候选：章节已包含的词不重复出现，且带 chunk_count / score
    terms = [c for c in concepts if c["kind"] == "term"]
    assert terms and all(c["chunk_count"] >= 2 for c in terms)
    assert not any(c["name"] in ("红黑树", "哈希表") for c in terms)


def test_extract_concepts_handles_empty_and_tiny_input():
    assert extract_concepts([]) == []
    one = extract_concepts([{"chapter": "", "text": "只有一段很短的话"}])
    assert isinstance(one, list)
