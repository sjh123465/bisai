"""LLM 服务 — 每个请求使用用户自己的远程 API Key。

服务端不读取 .env 中的 LLM Key，也不做任何兜底；Key 仅存在于请求生命周期内。
本地 Embedding 统一由 embedding_service（FastEmbed / bge-small）提供，避免不同
provider 的向量维度不一致导致 ChromaDB 查询失败。
"""
import asyncio
import json
from typing import AsyncGenerator, Optional

import httpx

from app.core.llm_config import LLMConfig
from app.core.logger import get_logger

logger = get_logger("llm")

# 瞬时故障（限流 / 网关抖动）才重试；鉴权失败等 4xx 直接抛给用户
RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3


def _retry_delay(attempt: int) -> float:
    """指数退避：0.5s、1s。"""
    return 0.5 * (2 ** attempt)


class LLMService:
    def __init__(self, config: LLMConfig):
        self.config = config

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    @property
    def _chat_url(self) -> str:
        return f"{self.config.base_url.rstrip('/')}/chat/completions"

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        tools: Optional[list[dict]] = None,
        tool_choice: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> dict:
        """非流式对话，返回完整响应 dict。"""
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice
        if max_tokens:
            payload["max_tokens"] = max_tokens

        async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
            for attempt in range(MAX_ATTEMPTS):
                try:
                    resp = await client.post(self._chat_url, headers=self._headers(), json=payload)
                except httpx.TransportError as exc:
                    if attempt + 1 >= MAX_ATTEMPTS:
                        logger.error("LLM 网络错误（已重试 %s 次）: %s", attempt, exc)
                        raise
                    await asyncio.sleep(_retry_delay(attempt))
                    continue

                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code in RETRYABLE_STATUS and attempt + 1 < MAX_ATTEMPTS:
                    logger.warning(
                        "LLM 暂时失败，第 %s 次重试: provider=%s status=%s",
                        attempt + 1, self.config.provider, resp.status_code,
                    )
                    await asyncio.sleep(_retry_delay(attempt))
                    continue
                logger.error(
                    "LLM 调用失败: provider=%s status=%s body=%s",
                    self.config.provider, resp.status_code, resp.text[:300],
                )
                raise RuntimeError(f"LLM API 错误: {resp.status_code}")

        raise RuntimeError("LLM API 错误: 重试次数用尽")

    async def chat_stream(
        self,
        messages: list[dict],
        temperature: float = 0.7,
        tools: Optional[list[dict]] = None,
    ) -> AsyncGenerator[str, None]:
        """SSE 流式输出，yield 纯文本片段。"""
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools

        headers = {**self._headers(), "Accept": "text/event-stream"}
        timeout = httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            for attempt in range(MAX_ATTEMPTS):
                started = False  # 已向用户输出过内容就不再重试，避免重复文本
                try:
                    async with client.stream("POST", self._chat_url, headers=headers, json=payload) as resp:
                        if resp.status_code != 200:
                            err = await resp.aread()
                            if resp.status_code in RETRYABLE_STATUS and attempt + 1 < MAX_ATTEMPTS:
                                logger.warning(
                                    "LLM 流式暂时失败，第 %s 次重试: provider=%s status=%s",
                                    attempt + 1, self.config.provider, resp.status_code,
                                )
                                await asyncio.sleep(_retry_delay(attempt))
                                continue
                            logger.error(
                                "LLM 流式调用失败: provider=%s status=%s body=%s",
                                self.config.provider, resp.status_code, err[:300],
                            )
                            yield f"[LLM 连接失败: {resp.status_code}]"
                            return
                        async for line in resp.aiter_lines():
                            if line.startswith("data: "):
                                data = line[6:]
                                if data == "[DONE]":
                                    break
                                try:
                                    chunk = json.loads(data)
                                    delta = chunk["choices"][0].get("delta", {})
                                    content = delta.get("content", "")
                                    if content:
                                        started = True
                                        yield content
                                except (json.JSONDecodeError, KeyError, IndexError):
                                    continue
                        return
                except httpx.TransportError:
                    if started or attempt + 1 >= MAX_ATTEMPTS:
                        raise
                    await asyncio.sleep(_retry_delay(attempt))
