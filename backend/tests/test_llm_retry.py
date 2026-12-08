"""LLM 瞬时故障重试测试（不发起真实网络请求）。"""
import asyncio

import pytest

import app.services.llm_service as llm_mod
from app.core.llm_config import LLMConfig
from app.services.llm_service import LLMService


class _Resp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or {"ok": True}
        self.text = "error-body"

    def json(self):
        return self._payload


class _FakeClient:
    responses: list = []
    calls = 0

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, *args, **kwargs):
        type(self).calls += 1
        return type(self).responses.pop(0)


def _service() -> LLMService:
    return LLMService(LLMConfig(
        provider="deepseek", api_key="k" * 10, base_url="http://example.test", model="m"
    ))


async def _no_sleep(_seconds):
    return None


def test_retries_on_transient_status(monkeypatch):
    _FakeClient.responses = [_Resp(429), _Resp(503), _Resp(200, {"ok": 1})]
    _FakeClient.calls = 0
    monkeypatch.setattr(llm_mod.httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(llm_mod.asyncio, "sleep", _no_sleep)

    result = asyncio.run(_service().chat([{"role": "user", "content": "hi"}]))

    assert result == {"ok": 1}
    assert _FakeClient.calls == 3


def test_does_not_retry_on_auth_error(monkeypatch):
    _FakeClient.responses = [_Resp(401)]
    _FakeClient.calls = 0
    monkeypatch.setattr(llm_mod.httpx, "AsyncClient", _FakeClient)
    monkeypatch.setattr(llm_mod.asyncio, "sleep", _no_sleep)

    with pytest.raises(RuntimeError):
        asyncio.run(_service().chat([{"role": "user", "content": "hi"}]))
    assert _FakeClient.calls == 1
