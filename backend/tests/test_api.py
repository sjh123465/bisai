"""API 集成测试 — 健康检查 / 认证流 / 权限守卫 / 限流响应头"""
import pytest
from pydantic import ValidationError

from app.routers.chat import ChatRequest


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_cors_does_not_mix_wildcard_with_credentials(client):
    """规范禁止 allow_origins=["*"] 与 allow_credentials=True 同时生效"""
    r = client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers.get("access-control-allow-origin") == "*"
    assert "access-control-allow-credentials" not in r.headers


def test_request_id_is_echoed_and_generated(client):
    r = client.get("/health", headers={"X-Request-ID": "trace-abc"})
    assert r.headers["X-Request-ID"] == "trace-abc"

    r2 = client.get("/health")
    generated = r2.headers.get("X-Request-ID", "")
    assert generated and generated != "trace-abc"


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", json={"username": "teacher", "password": "nope"})
    assert r.status_code == 401


def test_register_and_login(client):
    r = client.post("/api/auth/register", json={"username": "t_new_user", "password": "abc12345"})
    assert r.status_code == 200
    r2 = client.post("/api/auth/login", json={"username": "t_new_user", "password": "abc12345"})
    assert r2.status_code == 200


def test_register_duplicate(client):
    client.post("/api/auth/register", json={"username": "t_dup", "password": "abc12345"})
    r = client.post("/api/auth/register", json={"username": "t_dup", "password": "abc12345"})
    assert r.status_code == 400


def test_me_requires_token(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401


def test_teacher_dashboard_requires_auth(client):
    r = client.get("/api/teacher/classes/not-exist/dashboard")
    assert r.status_code == 401


def test_teacher_dashboard_forbidden_for_student(client, student_headers):
    r = client.get("/api/teacher/classes/not-exist/dashboard", headers=student_headers)
    assert r.status_code == 403


def test_teacher_dashboard_ok(client, teacher_headers):
    r = client.post("/api/classes", headers=teacher_headers, json={"name": "API 测试班"})
    assert r.status_code == 200, r.text
    class_id = r.json()["id"]
    r = client.get(f"/api/teacher/classes/{class_id}/dashboard", headers=teacher_headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "heatmap" in data and "class_summary" in data


def test_teacher_registration_blocked(client):
    r = client.post("/api/auth/register", json={
        "username": "t_evil_teacher", "password": "abcdef123", "role": "teacher",
    })
    assert r.status_code == 403


def test_personal_learning_routes_removed(client):
    assert client.get("/api/bkt/mastery/anyone").status_code == 404
    assert client.get("/api/wrongbook/list/anyone").status_code == 404


def test_llm_endpoints_require_user_key(client):
    assert client.post("/api/chat/stream", json={"message": "你好"}).status_code == 400
    assert client.post("/api/exam/generate", json={"concept": "数组"}).status_code == 400
    assert client.get("/api/settings/llm/providers").status_code == 200


def test_exam_rejects_unknown_major(client):
    """出题请求里的专业必须是已登记的知识库，避免静默回退到计算机。"""
    r = client.post(
        "/api/exam/generate",
        json={"concept": "导数", "major": "nope"},
        headers={"X-LLM-Provider": "deepseek", "X-LLM-Key": "sk-test-12345678"},
    )
    assert r.status_code == 400
    assert "未知专业" in r.json()["detail"]


def test_metrics_requires_teacher(client, student_headers, teacher_headers):
    assert client.get("/api/metrics").status_code == 401
    assert client.get("/api/metrics", headers=student_headers).status_code == 403
    r = client.get("/api/metrics", headers=teacher_headers)
    assert r.status_code == 200
    assert "total_requests" in r.json()


def test_knowledge_search_open(client):
    r = client.get("/api/knowledge/search?query=快速排序&top_k=3")
    assert r.status_code == 200


def test_sandbox_execute_requires_login(client, student_headers):
    # 执行接口在本机跑真实代码，必须登录；匿名一律 401
    payload = {"code": "print('api ok')", "language": "python"}
    assert client.post("/api/code/execute", json=payload).status_code == 401
    r = client.post("/api/code/execute", json=payload, headers=student_headers)
    assert r.status_code == 200
    data = r.json()
    assert "api ok" in (data.get("output") or data.get("result", {}).get("output", ""))


def test_code_analyze_stays_public(client):
    # 纯静态分析不执行代码，游客可用
    r = client.post("/api/code/analyze", json={"code": "for i in range(3):\n    print(i)"})
    assert r.status_code == 200


def test_chat_request_rejects_oversized_payload():
    """对话接口对游客开放，消息与历史必须有上限，避免超长 body 占满内存"""
    with pytest.raises(ValidationError):
        ChatRequest(message="x" * 8001)
    with pytest.raises(ValidationError):
        ChatRequest(message="ok", history=[{"role": "user", "content": "hi"}] * 41)
    # 边界内应正常通过
    assert ChatRequest(message="ok").message == "ok"


def test_ratelimit_header_present(client):
    r = client.get("/health")
    # /health 豁免限流，无该头；换一个业务接口验证
    r = client.get("/api/knowledge/search?query=链表&top_k=1")
    assert "X-RateLimit-Remaining" in r.headers
