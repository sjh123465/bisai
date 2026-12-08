"""SSE 心跳与断连取消测试。"""
import asyncio

import pytest

from app.core.sse import HEARTBEAT, stream_with_heartbeat


async def _collect(gen):
    return [item async for item in gen]


def test_passes_through_source_items():
    async def source():
        yield "a"
        yield "b"

    items = asyncio.run(_collect(stream_with_heartbeat(source(), interval=0.5)))
    assert items == ["a", "b"]


def test_emits_heartbeat_when_source_is_idle():
    async def source():
        yield "a"
        await asyncio.sleep(0.05)
        yield "b"

    items = asyncio.run(_collect(stream_with_heartbeat(source(), interval=0.01)))
    assert items[0] == "a"
    assert items[-1] == "b"
    assert HEARTBEAT in items


def test_disconnect_stops_consuming():
    produced = []

    async def source():
        for i in range(200):
            produced.append(i)
            await asyncio.sleep(0.005)
            yield i

    async def disconnected():
        return True

    asyncio.run(_collect(stream_with_heartbeat(source(), interval=0.005, is_disconnected=disconnected)))
    assert len(produced) < 200


def test_source_error_propagates():
    async def source():
        yield "a"
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        asyncio.run(_collect(stream_with_heartbeat(source(), interval=0.5)))
