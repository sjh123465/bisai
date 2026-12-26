"""对话路由 — 核心 SSE 流式接口"""
import asyncio
import json
import re
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List
from app.agents.agent_service import get_agent, SOURCES_SENTINEL, STATUS_SENTINEL
from app.core.config import get_settings
from app.core.llm_config import LLMConfig, require_llm_config
from app.core.logger import get_logger
from app.core.ratelimit import RateLimiter, client_ip
from app.core.security import get_optional_user
from app.core.sse import HEARTBEAT, stream_with_heartbeat

router = APIRouter(prefix="/api/chat", tags=["对话"])
logger = get_logger("chat")

# 对话接口单独限流：按用户（未登录按 IP），避免用户自己的 Key 被刷
_chat_limiter = RateLimiter(get_settings().chat_rate_limit_per_min)
# 等待 LLM / 工具时的 SSE 心跳间隔（秒），需小于常见反代 60s 空闲超时
HEARTBEAT_SECONDS = 15.0


def _enforce_chat_limit(request: Request, user: Optional[dict]) -> None:
    key = f"user:{user['username']}" if user else f"ip:{client_ip(request)}"
    ok, _remaining = _chat_limiter.check(key)
    if not ok:
        raise HTTPException(
            status_code=429,
            detail=f"对话请求过于频繁，请稍后再试（每分钟 {_chat_limiter.limit} 次）",
            headers={"Retry-After": "60"},
        )


class ChatMessage(BaseModel):
    role: str = Field(..., max_length=16)
    content: str = Field(..., max_length=8000)


class ChatRequest(BaseModel):
    # 上下文字段都设上限：对话接口对游客开放，避免超长 body 占满内存或耗尽用户 Key 额度
    message: str = Field(..., max_length=8000, description="用户当前消息")
    code: Optional[str] = Field(None, max_length=20000, description="可选：用户提交的代码")
    history: Optional[List[ChatMessage]] = Field(None, max_length=40, description="可选：历史对话")
    # 浏览器本地个人学情摘要；仅本次请求用于个性化，服务端不持久化
    profile: Optional[dict] = Field(None, description="可选：本地学情摘要")
    # 本次知识范围：勾选的专业（cs / math / physics / econ），可多选
    majors: Optional[List[str]] = Field(None, max_length=8, description="可选：本次检索的专业列表")
    # 兼容旧客户端的知识源 ID（builtin / books / major:<id>）
    knowledge_sources: Optional[List[str]] = Field(None, max_length=20, description="可选：本次使用的知识源")
    book_ids: Optional[List[str]] = Field(None, max_length=50, description="可选：本次使用的书籍 ID")
    # 教学交互模式：direct=直接讲解（默认）、socratic=苏格拉底引导、teach_back=教回模式，
    # 以及迁移式学习情境 analogy=类比迁移 / transfer=语境迁移训练 / exam=应试冲刺 / project=项目实战
    mode: Optional[str] = Field(
        "direct",
        description="direct / socratic / teach_back / analogy / transfer / exam / project",
    )
    # 苏格拉底提示阶梯 1-4：追问 / 提示 / 反例 / 总结
    hint_level: Optional[int] = Field(1, ge=1, le=4, description="hint level 1-4")


_CITATION_RE = re.compile(r"\[(?:片段|来源)\s*(\d+)\]")
_GRAPH_LINK_RE = re.compile(r"\(graph:[^)]+\)")
# 单次检索最多向模型展示的教材片段数（agent 侧 max_chunks=5），引用编号不得超过它
_MAX_CITATION_INDEX = 5


def _citation_meta(text: str, source_items: list[dict]) -> dict:
    """确定性引用校验：只统计有实际检索来源且编号合理的标注，不做额外的 LLM 调用。"""
    markers = sorted({int(n) for n in _CITATION_RE.findall(text)})
    # 没有任何检索来源时，正文中的片段编号视为模型编造；有来源时编号不得越过实际来源数
    max_index = min(len(source_items), _MAX_CITATION_INDEX) if source_items else 0
    valid_markers = [n for n in markers if 1 <= n <= max_index]
    graph_links = len(_GRAPH_LINK_RE.findall(text))
    return {
        "sources": len(source_items),
        "markers": len(valid_markers),
        "invalid_markers": len(markers) - len(valid_markers),
        "graph_links": graph_links,
        "grounded": bool(valid_markers or graph_links),
    }


def _sse(data: dict) -> str:
    """将 dict 转为 SSE 事件字符串"""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _guarded_stream(source):
    """把上游异常转成可见提示：SSE 响应头已发出，抛异常只会让前端静默卡住。"""
    try:
        async for chunk in source:
            yield chunk
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001 — 需要兜住任意上游失败
        logger.warning("对话流中断: %s", exc, exc_info=True)
        yield "\n\n> ⚠️ 生成中断：上游模型或工具调用失败，请检查模型 Key / 网络后重试。"


@router.post("/stream")
async def chat_stream(
    req: ChatRequest,
    request: Request,
    config: LLMConfig = Depends(require_llm_config),
    user: Optional[dict] = Depends(get_optional_user),
):
    """Agent 驱动的流式对话接口（使用请求携带的用户 Key）"""
    _enforce_chat_limit(request, user)
    agent = get_agent(
        config,
        user_id=(user or {}).get("username"),
        majors=req.majors,
        knowledge_sources=req.knowledge_sources,
        book_ids=req.book_ids,
    )
    history = [{"role": m.role, "content": m.content} for m in (req.history or [])]

    async def event_generator():
        # 开始
        yield _sse({"type": "start"})

        # Agent 流式输出（内部自动调度工具）；空闲时输出心跳，客户端断开即停止
        full_text = ""
        source_items: list[dict] = []
        source = agent.chat_stream(
            req.message, req.code or "", history, req.profile,
            mode=req.mode or "direct", hint_level=req.hint_level or 1,
        )
        async for chunk in stream_with_heartbeat(
            _guarded_stream(source),
            interval=HEARTBEAT_SECONDS,
            is_disconnected=request.is_disconnected,
        ):
            if chunk is HEARTBEAT:
                yield ": ping\n\n"
                continue
            # 检索来源：知识工具执行后下发，前端渲染为「参考来源」
            if chunk.startswith(SOURCES_SENTINEL):
                try:
                    evt = json.loads(chunk[len(SOURCES_SENTINEL):])
                except json.JSONDecodeError:
                    continue
                source_items = evt.get("items", [])
                yield _sse({"type": "sources", "items": source_items})
                continue
            # 旁路思考状态：拦截哨兵，单独以 status 事件下发，不计入正文
            if chunk.startswith(STATUS_SENTINEL):
                try:
                    evt = json.loads(chunk[len(STATUS_SENTINEL):])
                except json.JSONDecodeError:
                    continue
                yield _sse({"type": "status", "stage": evt.get("stage", ""), "detail": evt.get("detail", "")})
                continue
            full_text += chunk
            yield _sse({"type": "chunk", "content": chunk})

        yield _sse({
            "type": "end",
            "full_length": len(full_text),
            "citation": _citation_meta(full_text, source_items),
        })

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
        },
    )


@router.post("/quick")
async def quick_answer(
    req: ChatRequest,
    request: Request,
    config: LLMConfig = Depends(require_llm_config),
    user: Optional[dict] = Depends(get_optional_user),
):
    """快速问答（不走 Agent 工具调度，直接检索 + LLM）"""
    _enforce_chat_limit(request, user)
    agent = get_agent(
        config,
        user_id=(user or {}).get("username"),
        majors=req.majors,
        knowledge_sources=req.knowledge_sources,
        book_ids=req.book_ids,
    )
    answer = await agent.quick_answer(req.message)
    return {"answer": answer}
