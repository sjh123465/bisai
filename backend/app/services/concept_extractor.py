# -*- coding: utf-8 -*-
"""书架知识点抽取 — 离线、无 LLM Key。

从一本书的切片中提取两类「知识点」候选：
1. **章节标题**：解析器识别出的 ``chapter`` 字段清洗编号后作为高置信度知识点；
2. **高频术语**：在切片上统计 CJK 2–4 字 n-gram 与英文单词的文档频次，按
   「文档频次 × 长度权重」打分，过滤虚词边界、过泛 / 过短 / 互为子串的候选后取 Top N。

输出格式（写入 ``data/books/<user_key>/<book_id>/concepts.json``）::

    [{"name": "红黑树", "kind": "chapter"|"term", "chunk_count": 12, "score": 1.23}, ...]

限制：纯统计方法，适合「给书架一个可点击的知识点入口」；不替代人工审校；
长书只抽样前 400 片做术语统计，保证入库时抽取在 1 秒级；章节标题不受抽样影响。
"""
from __future__ import annotations

import re
from typing import Iterable

_CHAPTER_PREFIX_RE = re.compile(
    r"^\s*(?:第\s*[一二三四五六七八九十百千零〇0-9]+\s*[章节部分篇卷讲]"
    r"|chapter\s*\d+"
    r"|\d+(?:\.\d+){0,3}[、.\s]\s*)",
    re.IGNORECASE,
)
_CHAPTER_TRIM_RE = re.compile(r"[（(][^）)]{0,30}[）)]\s*$")
_CJK_RUN_RE = re.compile(r"[一-鿿]+")
_LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+#._-]{2,24}")

# 术语不能以这些虚词 / 代词 / 连词开头或结尾
_BOUNDARY_STOP = set(
    "的了是在和与及或等中为对从到把被将就都也很更最可以这那有没不一个些么什怎样为何我你他她它们"
    "上下左右前后内外之其让给向于而且但然而所以如果因为每各该此所"
)
# 术语内部不应出现的虚词（命中即不是「词」，而是短语碎片）
_INNER_STOP = set("的了是在和与及或等把被将就都也")

_GENERIC_TERMS = {
    "本章", "小结", "习题", "练习", "例题", "如图", "所示", "图所示", "如下", "上述", "下面", "上面",
    "我们", "可以", "一个", "这个", "那个", "以及", "其中", "因此", "如果", "然后", "那么",
    "这时", "此时", "由于", "对于", "通过", "进行", "使用", "需要", "发送", "接收", "采用",
    "实现", "包括", "具有", "提供", "称为", "表示", "不同", "相同", "主要", "一般", "通常",
    "必须", "应该", "能够", "不会", "不能", "没有", "就是", "还是", "或者", "例如", "比如",
    "注意", "注意事项", "问题", "方式", "方法", "情况", "过程", "结果", "内容", "部分", "时间",
    "可能", "一定", "同时", "之后", "之前", "之间", "每个", "各种", "这些", "那些", "这里",
    "那里", "知道", "看到", "得到", "发现", "要求", "说明", "分析", "特点", "优点", "缺点",
    "作用", "意义", "条件", "地址", "分别", "至少", "元素", "函数", "构造", "用法", "示例",
    "假设", "时刻", "设置", "直接", "访问", "返回", "利用", "功能", "信息", "连接", "确认",
    "int", "for", "auto", "cout", "endl", "include", "return", "void", "const", "using",
    "namespace", "main", "std", "new", "delete", "class", "public", "private", "double",
    "float", "char", "bool", "true", "false", "null", "none", "def", "import", "print",
}
# 教材页眉/水印/习题样式的噪声词（命中即丢弃）
_TERM_NOISE_PARTS = ("复习", "考点", "考研", "真题", "讲义", "网课", "课程", "教育", "答案", "解析", "题解")
_GENERIC_CHAPTERS = {"目录", "前言", "序言", "附录", "参考文献", "索引", "后记", "致谢", "习题", "总结", "小结"}
_NUMERIC_TITLE_RE = re.compile(r"^[0-9一二三四五六七八九十百千万亿零〇.．、\s]+$")
_LEADING_BULLET_RE = re.compile(r"^[^\w一-鿿A-Za-z0-9]+")
_CJK_INNER_SPACE_RE = re.compile(r"(?<=[一-鿿])\s+(?=[一-鿿])")
_CHAPTER_NOISE_RE = re.compile(r"(试题|试卷|真题|答案|解析|考点|复习|讲义|习题|例题|解答)")
_CHAPTER_OK_RE = re.compile(r"^[A-Za-z0-9一-鿿][A-Za-z0-9一-鿿 ·\-_+#]{1,23}$")

_TERM_SAMPLE_CHUNKS = 400


def clean_chapter_title(title: str) -> str:
    """清洗章节标题：去编号前缀 / 项目符号 / 末尾括号说明，合并 CJK 内空格；过短过长或纯编号返回空串。"""
    text = re.sub(r"\s+", " ", str(title or "")).strip()
    if not text:
        return ""
    text = _LEADING_BULLET_RE.sub("", text)
    text = _CHAPTER_PREFIX_RE.sub("", text).strip()
    text = re.sub(r"\s*/\s*\d+\s*$", "", text)  # 去掉 PDF 页眉尾部的 "/ 47"
    text = _CHAPTER_TRIM_RE.sub("", text).strip()
    text = _CJK_INNER_SPACE_RE.sub("", text)
    text = text.strip(" -—:：、.。？?！!")
    if len(text) < 2 or len(text) > 24:
        return ""
    if _NUMERIC_TITLE_RE.match(text) or text.lower() in _GENERIC_CHAPTERS:
        return ""
    if _CHAPTER_NOISE_RE.search(text):
        return ""
    if not _CHAPTER_OK_RE.match(text):
        return ""
    cjk_count = len(re.findall(r"[一-鿿]", text))
    alpha_words = re.findall(r"[A-Za-z]{2,}", text)
    if cjk_count < 2 and not alpha_words:
        return ""
    return text


def _is_cjk(term: str) -> bool:
    return bool(term) and all("一" <= ch <= "鿿" for ch in term)


def _extract_chapters(chunks: list[dict], max_chapters: int) -> list[dict]:
    counts: dict[str, int] = {}
    first_seen: dict[str, int] = {}
    for idx, chunk in enumerate(chunks):
        title = clean_chapter_title(str(chunk.get("chapter") or ""))
        if not title or title in _GENERIC_CHAPTERS:
            continue
        if title not in first_seen:
            first_seen[title] = idx
        counts[title] = counts.get(title, 0) + 1
    rows = sorted(counts.items(), key=lambda kv: (-kv[1], first_seen[kv[0]]))[:max_chapters]
    return [
        {"name": title, "kind": "chapter", "chunk_count": count, "score": round(float(count) * 1.5, 2)}
        for title, count in rows
    ]


def _extract_terms(texts: list[str], top_n: int) -> list[dict]:
    sample = texts[:_TERM_SAMPLE_CHUNKS]
    n_chunks = len(sample)
    if n_chunks < 2:
        return []
    df: dict[str, int] = {}
    for text in sample:
        grams: set[str] = set()
        for run in _CJK_RUN_RE.findall(text):
            run_len = len(run)
            if run_len < 2:
                continue
            for size in (2, 3, 4):
                if run_len >= size:
                    for i in range(run_len - size + 1):
                        grams.add(run[i:i + size])
        for word in _LATIN_WORD_RE.findall(text):
            w = word.lower()
            if 2 <= len(w) <= 24:
                grams.add(w)
        for gram in grams:
            df[gram] = df.get(gram, 0) + 1

    # 判断「碎片」：若某个 2/3 字 n-gram 是更高频 4-gram 的子串（频次几乎不变，如
    # 「数据传」「输速率」都是「数据传输」「传输速率」的碎片），则在候选里丢弃。
    longer_support: dict[str, int] = {}
    for gram, count in df.items():
        if len(gram) != 4 or not _is_cjk(gram):
            continue
        for sub_size in (2, 3):
            for i in range(0, 5 - sub_size):
                sub = gram[i:i + sub_size]
                if count > longer_support.get(sub, 0):
                    longer_support[sub] = count

    min_df = max(2, int(n_chunks * 0.02), 3 if n_chunks < 20 else 0)
    max_df = int(n_chunks * 0.7)
    candidates: list[tuple[str, int, float]] = []
    for term, count in df.items():
        if count < min_df or (n_chunks >= 8 and count > max_df):
            continue
        if len(term) < 2 or term in _GENERIC_TERMS:
            continue
        if any(part in term for part in _TERM_NOISE_PARTS):
            continue
        if _is_cjk(term):
            if term[0] in _BOUNDARY_STOP or term[-1] in _BOUNDARY_STOP:
                continue
            if any(ch in _INNER_STOP for ch in term):
                continue
            if len(term) < 4 and longer_support.get(term, 0) >= 0.8 * count:
                continue
        elif term.count("-") >= 2 or term.count(".") >= 2:
            continue  # 十六进制串 / 文件路径样 token
        score = count * (len(term) ** 0.7)
        candidates.append((term, count, score))
    candidates.sort(key=lambda item: (-item[2], item[0]))

    selected: list[tuple[str, int, float]] = []
    for term, count, score in candidates:
        if any(term in chosen or chosen in term for chosen, _, _ in selected):
            continue
        selected.append((term, count, score))
        if len(selected) >= top_n:
            break
    return [
        {"name": term, "kind": "term", "chunk_count": count, "score": round(score, 2)}
        for term, count, score in selected
    ]


def extract_concepts(
    chunks: Iterable[dict],
    *,
    max_concepts: int = 80,
    max_chapters: int = 40,
    max_terms: int = 40,
) -> list[dict]:
    """从切片列表抽取知识点（章节标题优先，其次高频术语，去掉互为子串的重复项）。

    旧版上限是 30（章节 12 + 术语 20）——不是能力上限，只是为了 UI 展示做的保守截断；
    现在上限放宽到 80（章节 40 + 术语 40），配合书架弹层的「展开全部」使用。
    """
    chunk_list = [c for c in (chunks or []) if isinstance(c, dict)]
    if not chunk_list:
        return []
    chapters = _extract_chapters(chunk_list, max_chapters)
    seen = {item["name"].lower() for item in chapters}
    terms: list[dict] = []
    texts = [str(c.get("text") or "") for c in chunk_list if c.get("text")]
    for item in _extract_terms(texts, top_n=max_terms * 3):
        name = item["name"]
        low = name.lower()
        if low in seen or any(name in s or s in name for s in seen):
            continue
        if len(chapters) + len(terms) >= max_concepts:
            break
        seen.add(low)
        terms.append(item)
        if len(terms) >= max_terms:
            break
    return (chapters + terms)[:max_concepts]
