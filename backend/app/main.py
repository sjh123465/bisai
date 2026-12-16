"""CodeMentor 主入口 — FastAPI 应用"""
import os
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES

from app.core.config import get_settings
from app.core.logger import get_logger, request_id_var
from app.core.metrics import MetricsMiddleware, metrics
from app.core.ratelimit import RateLimitMiddleware
from app.routers import routers_list

logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时初始化知识图谱 + 向量库"""
    cfg = get_settings()
    os.makedirs(cfg.data_dir, exist_ok=True)

    # 未配置 AUTH_SECRET 时用的是固定开发密钥，Token 可被伪造，必须显式告警
    from app.core.security import using_default_secret
    if using_default_secret():
        logger.warning(
            "⚠️ 未配置 AUTH_SECRET，正在使用内置开发密钥；仅限本地演示，"
            "对公网开放前请在 backend/.env 设置随机 AUTH_SECRET"
        )

    # 延迟导入避免循环
    try:
        from app.core.seed_knowledge import init_knowledge_base
        await init_knowledge_base()
    except Exception as e:
        logger.error(f"知识库初始化失败（请检查 ChromaDB / 数据目录 / 依赖安装）: {e}")
        logger.warning("⚠️ 知识库可能为空；个人练习与班级作业仍可使用，图谱/向量功能会受限")

    yield
    logger.info("👋 CodeMentor 关闭")


app = FastAPI(
    title="CodeMentor — Agent + GraphRAG 助学平台",
    description="懂代码、知图谱、能动手的 AI 导师",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS（前端开发跨域）
# 认证走 Authorization 头而不是 Cookie，所以通配来源时必须关闭 credentials：
# 规范禁止 allow_origins=["*"] 与 allow_credentials=True 同时生效，浏览器会直接拒绝带凭证的响应。
# 需要限定来源时在 .env 配置 CORS_ORIGINS=https://a.com,https://b.com
_cfg = get_settings()
_cors_origins = [o.strip() for o in _cfg.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ["*"],
    allow_credentials=bool(_cors_origins),
    allow_methods=["*"],
    allow_headers=["*"],
)

# L4 安全层：限流 + 监控（顺序：CORS 最外层 → 限流 → 监控）
app.add_middleware(RateLimitMiddleware)
app.add_middleware(MetricsMiddleware)


class SSESafeGZipMiddleware(GZipMiddleware):
    """传输压缩，但强制跳过 SSE 流式响应。

    GZip 按 zlib 块缓冲数据，对 text/event-stream 会把逐字输出攒成一大块，
    前端表现为「卡住数秒后整段蹦出来」，与流式交互相悖。
    Starlette 新版默认已排除该类型，这里显式声明，防止依赖版本变化后行为回退。
    """

    def __init__(self, app, **kwargs) -> None:
        kwargs["exclude_content_types"] = tuple(DEFAULT_EXCLUDED_CONTENT_TYPES) + ("text/event-stream",)
        super().__init__(app, **kwargs)


# 传输压缩：JS/CSS/JSON 体积可降到 1/3 左右，低带宽环境首屏明显更快
app.add_middleware(SSESafeGZipMiddleware, minimum_size=800)

# 注册路由
for r in routers_list:
    app.include_router(r)

# 静态文件（前端）
# 本地运行: backend/app/../../frontend == 仓库根/frontend
# Docker:   /app/app/../frontend      == /app/frontend
_here = os.path.dirname(os.path.abspath(__file__))
_frontend_candidates = [
    os.path.abspath(os.path.join(_here, "..", "..", "frontend")),
    os.path.abspath(os.path.join(_here, "..", "frontend")),
    os.path.abspath(os.path.join(os.getcwd(), "frontend")),
]
frontend_dir = next((p for p in _frontend_candidates if os.path.isdir(p)), None)
if frontend_dir:
    app.mount("/static", StaticFiles(directory=frontend_dir), name="frontend")
else:
    logger.warning("⚠️ 未找到 frontend 目录，/static 前端将不可用")


@app.middleware("http")
async def static_cache_policy(request, call_next):
    """静态资源缓存策略：第三方依赖长缓存，应用代码协商缓存

    - /static/vendor/*：版本稳定，缓存 7 天并允许复用，避免每次访问重复下载约 1.6 MB；
    - 其余 /static（HTML / 业务 JS / CSS）：no-cache 协商，改完刷新即生效，避免读到旧模块。
    """
    resp = await call_next(request)
    path = request.url.path
    if path.startswith("/static/vendor/"):
        resp.headers["Cache-Control"] = "public, max-age=604800"
    elif path.startswith("/static"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.middleware("http")
async def request_id_middleware(request, call_next):
    """为每个请求分配 ID：写入日志上下文并回显到响应头，便于排查一次请求的全链路日志。"""
    rid = (request.headers.get("x-request-id") or uuid.uuid4().hex)[:32]
    token = request_id_var.set(rid)
    try:
        response = await call_next(request)
    except Exception:
        request_id_var.reset(token)
        raise
    request_id_var.reset(token)
    response.headers["X-Request-ID"] = rid
    return response


@app.get("/")
async def root():
    """根路径直接进前端；API 文档在 /docs，健康检查在 /health。"""
    return RedirectResponse(url="/static/index.html")


@app.get("/health")
async def health():
    """健康检查（含运行指标摘要，无需鉴权，供探活）"""
    snap = metrics.snapshot()
    return {
        "status": "ok",
        "uptime_seconds": snap["uptime_seconds"],
        "total_requests": snap["total_requests"],
        "error_rate": snap["error_rate"],
    }


if __name__ == "__main__":
    import uvicorn
    cfg = get_settings()
    uvicorn.run(
        "app.main:app",
        host=cfg.host,
        port=cfg.port,
        reload=False,
        log_level="info",
    )
