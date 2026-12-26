# -*- coding: utf-8 -*-
"""自定义词书 — 按用户隔离的词书上传、解析、列表、读取与删除。

支持三种文本格式（UTF-8 / GBK 自动识别）：
- ``.json``：词条数组（``[{"w"/"word"/"name", "t"/"trans"/"meaning", "p"/"phonetic"}]``）
  或 ``{"name": "...", "words": [...]}``；兼容 qwerty-learner 的 ``trans`` 数组；
- ``.csv``：带表头（``word,meaning[,phonetic]``，中英文表头均可）或不带表头（按 word,meaning[,phonetic]）；
- ``.txt``：每行一条，``word<TAB>释义`` / ``word 释义`` / ``word [音标] 释义`` / ``word,释义``；# 开头为注释。

存储：``data/vocab/<user_key>/<book_id>.json`` + ``index.json``，按用户目录隔离；
词书文件只对上传者本人可见。学习进度仍保存在浏览器本地（与内置词书一致）。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.core.logger import get_logger

logger = get_logger("vocab")

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_WORDS = 20000
MAX_WORD_LEN = 64
MAX_MEANING_LEN = 500
ALLOWED_SUFFIXES = {".json", ".csv", ".txt"}

_WORD_KEYS = ("w", "word", "name", "term", "单词")
_MEAN_KEYS = ("t", "trans", "meaning", "translation", "definition", "def", "cn", "释义", "中文")
_PHONE_KEYS = ("p", "phonetic", "phone", "ipa", "usphone", "ukphone", "音标")
_FREQ_KEYS = ("f", "freq", "frequency", "rank")

_TXT_PHONE_RE = re.compile(
    r"^([A-Za-z][A-Za-z' .-]{0,48}?)\s*[\[/]([^\]/]{1,40})[\]/]\s*(.+)$"
)
_TXT_CJK_RE = re.compile(r"^([A-Za-z][A-Za-z' .-]{0,48}?)\s+([^\x00-\x7f].+)$")
_TXT_SIMPLE_RE = re.compile(r"^([A-Za-z][A-Za-z'\- .]{0,40}?)\s+(.+)$")
_TXT_COMMA_RE = re.compile(r"^([A-Za-z][A-Za-z' .-]{0,40}?)\s*[,，;；:：]\s*")
_CJK_CHAR_RE = re.compile(r"[一-鿿]")


class VocabError(Exception):
    """词书业务错误基类。"""


class VocabNotFoundError(VocabError):
    pass


class VocabValidationError(VocabError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise VocabValidationError("文件编码无法识别（请使用 UTF-8 或 GBK 文本）")


def _pick(item: dict, keys: tuple[str, ...]):
    for key in keys:
        if key in item and item[key] not in (None, ""):
            return item[key]
    return ""


def _make_word(word, meaning, phonetic="", freq=0) -> dict | None:
    w = str(word or "").strip()
    t = str(meaning or "").strip()
    if not w or not t:
        return None
    if len(w) > MAX_WORD_LEN or len(t) > MAX_MEANING_LEN:
        return None
    if not any(ch.isalpha() for ch in w):
        return None
    try:
        f = max(0, int(float(freq or 0)))
    except (TypeError, ValueError):
        f = 0
    return {"w": w, "p": str(phonetic or "").strip()[:80], "t": t, "f": f}


def _dedupe(words: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out: list[dict] = []
    for item in words:
        key = item["w"].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _parse_json(text: str) -> tuple[str, list[dict]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise VocabValidationError(f"JSON 解析失败：{exc.msg}") from exc
    book_name = ""
    if isinstance(data, dict):
        book_name = str(data.get("name") or data.get("title") or "").strip()[:60]
        words = data.get("words")
        data = words if isinstance(words, list) else []
    if not isinstance(data, list):
        raise VocabValidationError("JSON 需要是词条数组，或 {\"words\": [...]} 结构")
    out: list[dict] = []
    for item in data:
        if isinstance(item, str):
            parts = item.split(None, 1)
            if len(parts) == 2:
                entry = _make_word(parts[0], parts[1])
                if entry:
                    out.append(entry)
            continue
        if not isinstance(item, dict):
            continue
        word = _pick(item, _WORD_KEYS)
        meaning = _pick(item, _MEAN_KEYS)
        if isinstance(meaning, (list, tuple)):
            meaning = "\n".join(str(x).strip() for x in meaning if str(x).strip())
        phonetic = _pick(item, _PHONE_KEYS)
        if isinstance(phonetic, (list, tuple)):
            phonetic = phonetic[0] if phonetic else ""
        entry = _make_word(word, meaning, phonetic, _pick(item, _FREQ_KEYS) or 0)
        if entry:
            out.append(entry)
    return book_name, out


def _parse_csv(text: str) -> list[dict]:
    rows = [row for row in csv.reader(io.StringIO(text)) if any(str(c).strip() for c in row)]
    if not rows:
        return []
    header = [str(c).strip().lower() for c in rows[0]]
    w_idx = next((i for i, c in enumerate(header) if c in _WORD_KEYS), None)
    t_idx = next((i for i, c in enumerate(header) if c in _MEAN_KEYS), None)
    p_idx = next((i for i, c in enumerate(header) if c in _PHONE_KEYS), None)
    f_idx = next((i for i, c in enumerate(header) if c in _FREQ_KEYS), None)
    has_header = w_idx is not None and t_idx is not None
    if has_header:
        rows = rows[1:]
    else:
        w_idx, t_idx = 0, 1
        p_idx = 2 if len(rows[0]) > 2 else None
    out: list[dict] = []
    for row in rows:
        if len(row) <= max(w_idx, t_idx):
            continue
        entry = _make_word(
            row[w_idx], row[t_idx],
            row[p_idx] if p_idx is not None and p_idx < len(row) else "",
            row[f_idx] if f_idx is not None and f_idx < len(row) else 0,
        )
        if entry:
            out.append(entry)
    return out


def _parse_txt(text: str) -> list[dict]:
    out: list[dict] = []
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-•*· ").strip()
        if not line or line.startswith("#"):
            continue
        line = _TXT_COMMA_RE.sub(r"\1 ", line, count=1)  # "book, n. 书" → "book n. 书"
        if "\t" in line:
            parts = [p.strip() for p in line.split("\t") if p.strip()]
            if len(parts) >= 2:
                rest = parts[1:]
                phonetic, meaning = "", "，".join(rest)
                if len(rest) >= 2 and (rest[0].startswith("/") or rest[0].startswith("[")):
                    phonetic, meaning = rest[0].strip("[]/"), "，".join(rest[1:])
                entry = _make_word(parts[0], meaning, phonetic)
                if entry:
                    out.append(entry)
                continue
        for pattern in (_TXT_PHONE_RE, _TXT_CJK_RE, _TXT_SIMPLE_RE):
            match = pattern.match(line)
            if not match:
                continue
            groups = match.groups()
            if pattern is _TXT_PHONE_RE:
                entry = _make_word(groups[0], groups[2], groups[1])
            else:
                entry = _make_word(groups[0], groups[1])
            if pattern is _TXT_SIMPLE_RE and not _CJK_CHAR_RE.search(groups[1]):
                # 纯 ASCII 的 "no valid words" 这类行不当作词条
                continue
            if entry:
                out.append(entry)
                break
    return out


def parse_wordbook(raw: bytes, filename: str) -> tuple[str, list[dict]]:
    """解析上传的词书文件，返回 (词书名, 词条列表)；失败抛 VocabValidationError。"""
    if len(raw) > MAX_FILE_BYTES:
        raise VocabValidationError(f"词书文件过大（上限 {MAX_FILE_BYTES // 1024 // 1024}MB）")
    suffix = Path(str(filename or "")).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise VocabValidationError("仅支持 .json / .csv / .txt 词书文件")
    text = _decode(raw)
    if suffix == ".json":
        name, words = _parse_json(text)
    elif suffix == ".csv":
        name, words = "", _parse_csv(text)
    else:
        name, words = "", _parse_txt(text)
    words = _dedupe(words)
    if not words:
        raise VocabValidationError("没有解析到有效词条（每条需要包含单词与释义）")
    if len(words) > MAX_WORDS:
        raise VocabValidationError(f"词书过大（最多 {MAX_WORDS} 词，当前 {len(words)} 词）")
    fallback = Path(str(filename or "自定义词书")).stem.strip() or "自定义词书"
    return (name or fallback)[:60], words


class VocabService:
    def __init__(self):
        self.cfg = get_settings()
        self.base_dir = Path(self.cfg.vocab_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    @staticmethod
    def user_key(user: str) -> str:
        return hashlib.sha1(str(user or "").lower().encode("utf-8")).hexdigest()[:12]

    def _user_dir(self, user: str) -> Path:
        directory = self.base_dir / self.user_key(user)
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def _index_path(self, user: str) -> Path:
        return self._user_dir(user) / "index.json"

    def _book_path(self, user: str, book_id: str) -> Path:
        return self._user_dir(user) / f"{book_id}.json"

    def _load_index(self, user: str) -> dict[str, dict]:
        path = self._index_path(user)
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            books = data.get("books") if isinstance(data, dict) else {}
            return {k: v for k, v in (books or {}).items() if isinstance(v, dict)}
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_index(self, user: str, books: dict[str, dict]) -> None:
        path = self._index_path(user)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"version": 1, "books": books}, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def list_books(self, user: str) -> list[dict]:
        with self._lock:
            books = self._load_index(user)
        rows = sorted(books.values(), key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return [dict(row) for row in rows]

    def create_book(self, user: str, filename: str, raw: bytes) -> dict:
        if len(raw) > MAX_FILE_BYTES:
            raise VocabValidationError(f"词书文件过大（上限 {MAX_FILE_BYTES // 1024 // 1024}MB）")
        name, words = parse_wordbook(raw, filename)
        book_id = uuid.uuid4().hex[:12]
        meta = {
            "id": book_id,
            "name": name,
            "filename": os.path.basename(str(filename or ""))[:120],
            "count": len(words),
            "created_at": _now(),
        }
        payload = {**meta, "source": "upload", "words": words}
        with self._lock:
            path = self._book_path(user, book_id)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, path)
            books = self._load_index(user)
            books[book_id] = meta
            self._save_index(user, books)
        logger.info(f"📚 自定义词书导入: {user} / {name} ({len(words)} 词)")
        return meta

    def get_book(self, user: str, book_id: str) -> dict:
        with self._lock:
            books = self._load_index(user)
            meta = books.get(book_id)
            if not meta:
                raise VocabNotFoundError("词书不存在")
            try:
                payload = json.loads(self._book_path(user, book_id).read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise VocabNotFoundError("词书文件缺失或损坏") from exc
        return {"book": meta, "words": payload.get("words") or []}

    def delete_book(self, user: str, book_id: str) -> None:
        with self._lock:
            books = self._load_index(user)
            if book_id not in books:
                raise VocabNotFoundError("词书不存在")
            books.pop(book_id, None)
            self._save_index(user, books)
            try:
                self._book_path(user, book_id).unlink(missing_ok=True)
            except OSError:
                pass
        logger.info(f"🗑️ 删除自定义词书: {user} / {book_id}")


_vocab_service: VocabService | None = None


def get_vocab_service() -> VocabService:
    global _vocab_service
    if _vocab_service is None:
        _vocab_service = VocabService()
    return _vocab_service
