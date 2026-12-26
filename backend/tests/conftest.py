"""pytest 全局夹具 — 在导入 app 前重定向数据目录，保证测试隔离"""
import os
import shutil
import tempfile

_TMP = tempfile.mkdtemp(prefix="codementor_test_")
_DATA = os.path.join(_TMP, "data")

# 拷贝真实 data 中的用户/班级等业务数据；图谱与向量库由启动种子流程重建，
# 避免复制 Chroma 目录后再写入导致的索引不一致，也保证各专业规模与种子一致。
_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
if os.path.isdir(_SRC):
    shutil.copytree(
        _SRC, _DATA, dirs_exist_ok=True,
        # models/ 是约 91MB 的 Embedding 缓存；图谱与向量库不复制
        ignore=shutil.ignore_patterns("models", "chroma", "graphs", "knowledge_graph.json"),
    )
else:
    os.makedirs(_DATA, exist_ok=True)

os.environ["DATA_DIR"] = _DATA
os.environ["CHROMA_DIR"] = os.path.join(_DATA, "chroma")
os.environ["GRAPH_DIR"] = os.path.join(_DATA, "graphs")
os.environ["GRAPH_FILE"] = os.path.join(_DATA, "knowledge_graph.json")
os.environ["EMBEDDING_CACHE_DIR"] = os.path.join(_SRC, "models")
os.environ["BOOKS_DIR"] = os.path.join(_DATA, "books")
os.environ["VOCAB_DIR"] = os.path.join(_DATA, "vocab")
os.environ["RATE_LIMIT_PER_MIN"] = "100000"   # API 测试不受限流干扰
os.environ["CHAT_RATE_LIMIT_PER_MIN"] = "100000"
os.environ["SANDBOX_MODE"] = "subprocess"      # 测试环境无 Docker 依赖
os.environ["AUTH_SECRET"] = "test-secret"
# 测试默认不加载 570MB cross-encoder 模型；精排相关用例通过 monkeypatch 注入假模型
os.environ["RERANKER_ENABLED"] = "0"

# 说明：此处必须在设置环境变量之后再导入 app 相关模块，
# 否则配置会在正确的数据目录生效前被缓存。
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def teacher_headers(client):
    r = client.post("/api/auth/login", json={"username": "teacher", "password": "123456"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def student_headers(client):
    r = client.post("/api/auth/login", json={"username": "student", "password": "123456"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}
