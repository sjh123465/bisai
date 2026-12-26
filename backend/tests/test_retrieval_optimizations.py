"""检索链路工程化测试：Chroma 路径规避、读写锁、HNSW 恢复、查询缓存与指标。

这些用例锁定「中文用户名目录下书架持久化索引加载失败」等已修问题，
并保证并发读锁 / HNSW 重建恢复 / 观测指标不回退。
"""
import asyncio
import os
import threading
import time

import pytest

import app.services.embedding_service as embedding_service
import app.services.vector_service as vector_service
from app.core.retrieval_metrics import RetrievalMetrics, retrieval_metrics


class _Cfg:
    def __init__(self, chroma_dir):
        self.chroma_dir = chroma_dir


def _fake_embed(texts, *, is_query=False):
    base = [0.0, 1.0] if is_query else [1.0, 0.0]
    return [base + [0.0] * 510 for _ in texts]


def _fake_query(text):
    return _fake_embed([text], is_query=True)[0]


# ---------------- 路径归一化 ----------------
def test_chroma_runtime_path_resolves_same_directory(monkeypatch):
    """运行时路径必须是原目录的等价路径；Windows 非 ASCII 绝对路径要换成 ASCII 相对路径。"""
    target = os.path.abspath("./data/chroma_test_runtime")
    monkeypatch.chdir(os.path.dirname(target))
    runtime = vector_service.chroma_runtime_path(target)
    assert os.path.abspath(runtime) == target
    if os.name == "nt" and not target.isascii():
        assert runtime.isascii()


def test_is_hnsw_reader_error_matches_known_messages():
    assert vector_service.is_hnsw_reader_error(
        RuntimeError("Error executing plan: Error constructing hnsw segment reader: Error loading hnsw index")
    )
    assert vector_service.is_hnsw_reader_error(
        RuntimeError("Error creating hnsw segment reader: Nothing found on disk")
    )
    assert not vector_service.is_hnsw_reader_error(RuntimeError("connection reset by peer"))


# ---------------- 读写锁 ----------------
def test_rw_lock_allows_concurrent_readers():
    lock = vector_service.ChromaRWLock()
    holding = threading.Event()
    release = threading.Event()

    def reader():
        with lock.read():
            holding.set()
            release.wait(2)

    t = threading.Thread(target=reader)
    t.start()
    assert holding.wait(2)
    t0 = time.perf_counter()
    with lock.read():  # 另一个读线程不应等待
        pass
    assert time.perf_counter() - t0 < 0.5
    release.set()
    t.join(2)
    assert not t.is_alive()


def test_rw_lock_writer_excludes_and_rejects_upgrade():
    lock = vector_service.ChromaRWLock()
    held = threading.Event()
    released = threading.Event()

    def reader():
        with lock.read():
            held.set()
            released.wait(2)

    t = threading.Thread(target=reader)
    t.start()
    assert held.wait(2)
    done = threading.Event()

    def writer():
        with lock.write():
            done.set()

    wt = threading.Thread(target=writer)
    wt.start()
    time.sleep(0.05)
    assert not done.is_set()  # 读锁未释放前写线程必须等待
    released.set()
    wt.join(2)
    t.join(2)
    assert done.is_set()

    with pytest.raises(RuntimeError):
        with lock.read():
            with lock.write():
                pass

    # 写锁可重入，且写锁内可再取读锁（包含读权限）
    with lock.write():
        with lock.write():
            with lock.read():
                pass


# ---------------- 查询向量缓存 ----------------
def test_embed_query_cache_hits_and_clears(monkeypatch):
    calls = []

    def fake_embed(texts, *, is_query=False):
        calls.append((is_query, list(texts)))
        return _fake_embed(texts, is_query=is_query)

    monkeypatch.setattr(embedding_service, "embed_local", fake_embed)
    embedding_service.clear_query_cache()
    first = embedding_service.embed_query("红黑树")
    second = embedding_service.embed_query("红黑树")
    assert first == second
    assert len(calls) == 1 and calls[0][0] is True
    embedding_service.clear_query_cache()
    embedding_service.embed_query("红黑树")
    assert len(calls) == 2


# ---------------- HNSW reader 失效自动恢复 ----------------
def test_vector_store_recovers_after_hnsw_error(monkeypatch, tmp_path):
    monkeypatch.setattr(vector_service, "get_settings", lambda: _Cfg(str(tmp_path / "chroma")))
    monkeypatch.setattr(vector_service, "embedding_signature", lambda: ("test-model", 512))
    monkeypatch.setattr(vector_service, "embed_local", _fake_embed)
    monkeypatch.setattr(vector_service, "embed_query", _fake_query)

    store = vector_service.VectorStore()
    asyncio.run(store.add_documents([{"id": "d1", "text": "红黑树"}]))

    class FlakyCollection:
        def __init__(self, real):
            self._real = real
            self.calls = 0

        def query(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("Error constructing hnsw segment reader: Error loading hnsw index")
            return self._real.query(*args, **kwargs)

    flaky = FlakyCollection(store.collection)
    store.collection = flaky
    timings = {}
    hits = asyncio.run(store.query("红黑树性质", top_k=1, timings=timings))
    assert hits and hits[0]["id"] == "d1"
    assert flaky.calls == 1  # 只失败一次；重建客户端后重试成功
    assert "embed_ms" in timings and "vector_ms" in timings


# ---------------- 检索观测指标 ----------------
def test_retrieval_metrics_percentiles_and_reset():
    m = RetrievalMetrics()
    for i in range(1, 101):
        m.record("books", float(i), stages={"embed_ms": i / 2})
    snap = m.snapshot()
    books = snap["sources"]["books"]
    assert books["count"] == 100
    assert books["p50_ms"] == 50.0 and books["p95_ms"] == 95.0 and books["p99_ms"] == 99.0
    assert books["max_ms"] == 100.0 and books["errors"] == 0
    assert snap["stages"]["books.embed_ms"]["p50_ms"] == 25.0
    m.record("books", 5.0, error=True)
    assert m.snapshot()["sources"]["books"]["errors"] == 1
    m.reset()
    assert m.snapshot() == {"sources": {}, "stages": {}}


def test_metrics_snapshot_includes_retrieval_section():
    from app.core.metrics import metrics

    retrieval_metrics.reset()
    retrieval_metrics.record("router", 12.3)
    snap = metrics.snapshot()
    assert "retrieval" in snap
    assert snap["retrieval"]["sources"]["router"]["count"] == 1
    retrieval_metrics.reset()
