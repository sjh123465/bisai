"""JSON 原子写入与文件锁测试。"""
import json
import os
import threading

from app.core.jsonio import atomic_write_json, path_lock


def test_write_and_read_back(tmp_path):
    path = str(tmp_path / "data.json")
    atomic_write_json(path, {"a": 1, "中文": "值"})
    with open(path, "r", encoding="utf-8") as f:
        assert json.load(f) == {"a": 1, "中文": "值"}


def test_overwrite_keeps_file_valid(tmp_path):
    path = str(tmp_path / "data.json")
    atomic_write_json(path, {"n": 1})
    atomic_write_json(path, {"n": 2})
    with open(path, "r", encoding="utf-8") as f:
        assert json.load(f) == {"n": 2}


def test_concurrent_writes_never_leave_broken_json(tmp_path):
    path = str(tmp_path / "data.json")
    atomic_write_json(path, {"seed": True})
    errors = []

    def writer(n):
        try:
            for i in range(20):
                with path_lock(path):
                    atomic_write_json(path, {"writer": n, "i": i, "pad": "x" * 2000})
        except Exception as exc:  # pragma: no cover - 失败时才触发
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)     # 能解析即说明没有半截文件
    assert data["pad"] == "x" * 2000
    assert not [name for name in os.listdir(tmp_path) if name.endswith(".tmp")]


def test_path_lock_is_reentrant_and_stable():
    lock = path_lock("x/y.json")
    assert lock is path_lock("x/y.json")
    with lock:
        with lock:
            assert True
