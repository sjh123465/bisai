"""JSON 文件持久化工具 — 原子写入 + 进程内文件锁

背景：users / BKT / 错题本 / 图谱等多个存储都是「读改写整个 JSON 文件」。
直接 open(path, "w") 有两个问题：
1. 进程中途退出会留下半截文件，下次启动直接解析失败；
2. 并发请求各自持有旧副本，后写覆盖先写。

这里提供最小实现：
- 先写同目录临时文件并 fsync，再用 os.replace 原子替换；
- 同一路径共享一把可重入锁，串行化「读-改-写」临界区（单进程内有效，
  多进程部署仍需 SQLite 等具备事务的存储）。
"""
import json
import os
import tempfile
import threading
from typing import Any

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def path_lock(path: str) -> threading.RLock:
    """返回某个文件路径对应的进程内可重入锁。"""
    key = os.path.abspath(path)
    with _locks_guard:
        lock = _locks.get(key)
        if lock is None:
            lock = threading.RLock()
            _locks[key] = lock
        return lock


def atomic_write_json(path: str, data: Any, *, indent: int = 2) -> None:
    """原子写入 JSON：临时文件 + fsync + os.replace。调用方负责持锁。"""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        prefix=os.path.basename(path) + ".", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
