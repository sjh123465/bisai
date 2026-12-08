"""GZip 与 SSE 流式响应兼容性测试

背景：开启 GZip 压缩后，若对 text/event-stream 也压缩，逐字输出会被缓冲成块，
前端表现为「卡住几秒再整段出现」。本测试锁定：SSE 不压缩、普通 JSON 仍压缩。
"""
from fastapi import FastAPI
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.testclient import TestClient

from app.main import SSESafeGZipMiddleware, app as main_app


def _build_client() -> TestClient:
    app = FastAPI()
    app.add_middleware(SSESafeGZipMiddleware, minimum_size=1)

    @app.get("/sse")
    async def sse():
        async def gen():
            for i in range(3):
                yield f"data: {i}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/json")
    async def json_large():
        return JSONResponse({"blocks": ["x" * 2000]})

    return TestClient(app)


def test_event_stream_is_not_gzipped():
    client = _build_client()
    # TestClient 默认携带 Accept-Encoding: gzip
    resp = client.get("/sse", headers={"Accept-Encoding": "gzip"})

    assert resp.status_code == 200
    assert "text/event-stream" in resp.headers["content-type"]
    assert "content-encoding" not in resp.headers
    assert resp.text == "data: 0\n\ndata: 1\n\ndata: 2\n\n"


def test_large_json_still_compressed():
    client = _build_client()
    resp = client.get("/json", headers={"Accept-Encoding": "gzip"})

    assert resp.status_code == 200
    assert resp.headers.get("content-encoding") == "gzip"


def test_app_uses_sse_safe_middleware():
    """防止有人把中间件改回会压缩 SSE 的普通 GZipMiddleware"""
    assert any(m.cls is SSESafeGZipMiddleware for m in main_app.user_middleware)
