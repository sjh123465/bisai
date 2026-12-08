"""SSE 流式辅助 — 心跳保活与断连取消

Agent 工具调度阶段可能十几秒没有正文输出，公网反向代理（Nginx / Cloudflare）
通常在 60s 空闲后掐断连接，前端会表现为「回答突然中断」。这里在等待上游时
周期性产出一个心跳标记，由调用方输出为 SSE 注释帧（`: ping`）。

同时每次取数据前检查客户端是否已断开：用户关掉页面后立即停止生成，
避免继续消耗 LLM 额度。
"""
import asyncio
from contextlib import suppress

# 心跳标记：调用方看到它时输出 SSE 注释帧
HEARTBEAT = object()


async def stream_with_heartbeat(source, *, interval: float = 15.0, is_disconnected=None):
    """包装一个异步数据源，在空闲超过 interval 秒时产出 HEARTBEAT。

    Args:
        source: 异步可迭代对象（如 agent.chat_stream(...)）
        interval: 心跳间隔（秒）
        is_disconnected: 可选的无参协程函数，返回 True 表示客户端已断开
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def pump():
        try:
            async for item in source:
                await queue.put(("data", item))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # 交给消费端抛出，保留原始堆栈
            await queue.put(("error", exc))
        finally:
            await queue.put(("end", None))

    producer = asyncio.create_task(pump())
    try:
        while True:
            try:
                kind, payload = await asyncio.wait_for(queue.get(), timeout=interval)
            except asyncio.TimeoutError:
                if is_disconnected is not None and await is_disconnected():
                    return
                yield HEARTBEAT
                continue

            if kind == "end":
                return
            if kind == "error":
                raise payload
            if is_disconnected is not None and await is_disconnected():
                return
            yield payload
    finally:
        producer.cancel()
        with suppress(asyncio.CancelledError):
            await producer
