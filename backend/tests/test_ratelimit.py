"""限流器单元测试"""
from starlette.requests import Request

import app.core.ratelimit as rl_mod
from app.core.ratelimit import RateLimiter, client_ip


def test_allows_within_limit():
    rl = RateLimiter(3)
    assert rl.check("ip1")[0] is True
    assert rl.check("ip1")[0] is True
    assert rl.check("ip1")[0] is True


def test_blocks_over_limit():
    rl = RateLimiter(3)
    for _ in range(3):
        rl.check("ip2")
    ok, _ = rl.check("ip2")
    assert ok is False


def test_per_ip_isolation():
    rl = RateLimiter(1)
    assert rl.check("a")[0] is True
    assert rl.check("b")[0] is True      # 另一个 IP 不受影响
    assert rl.check("a")[0] is False     # a 已达上限


def _request(headers=None, client=("1.2.3.4", 1234)):
    raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "headers": raw, "client": client})


def test_client_ip_ignores_forwarded_header_by_default(monkeypatch):
    monkeypatch.setattr(rl_mod, "get_settings", lambda: type("C", (), {"trust_proxy_headers": False})())
    assert client_ip(_request({"X-Forwarded-For": "9.9.9.9"})) == "1.2.3.4"


def test_client_ip_uses_first_forwarded_for_when_trusted(monkeypatch):
    monkeypatch.setattr(rl_mod, "get_settings", lambda: type("C", (), {"trust_proxy_headers": True})())
    req = _request({"X-Forwarded-For": "9.9.9.9, 10.0.0.1"})
    assert client_ip(req) == "9.9.9.9"


def test_grade_endpoint_limits_guests(client):
    """判题接口对游客开放且会执行提交代码，需按 IP 单独限流。"""
    from app.routers import exam as exam_mod

    exam_mod._grade_limiter._buckets.clear()
    body = {"question": {"type": "choice", "answer": "A"}, "answer": "A"}
    try:
        for _ in range(exam_mod.GRADE_RATE_LIMIT_PER_MIN):
            assert client.post("/api/exam/grade", json=body).status_code == 200
        assert client.post("/api/exam/grade", json=body).status_code == 429
    finally:
        exam_mod._grade_limiter._buckets.clear()


def test_auth_token_key_hashes_bearer_token():
    assert rl_mod.auth_token_key(_request()) == ""
    k1 = rl_mod.auth_token_key(_request({"Authorization": "Bearer abc123"}))
    k2 = rl_mod.auth_token_key(_request({"Authorization": "Bearer abc124"}))
    assert k1.startswith("tok:") and k1 != k2
    assert rl_mod.auth_token_key(_request({"Authorization": "Basic xyz"})) == ""
