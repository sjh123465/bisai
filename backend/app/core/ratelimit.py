"""限流中间件 — 滑动窗口计数（内存版，单实例足够）

- 匿名请求默认按 IP 每分钟 60 次（RATE_LIMIT_PER_MIN 可配）；
- 已登录请求按 Bearer token 独立计数（同一校园网 NAT 出口下每个学生各有额度），
  并叠加一个 10× 的 IP 总闸，防止伪造随机 token 绕过 IP 限流；
- 豁免: /health、/、/static、/docs、/openapi.json
"""
import hashlib
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

EXEMPT_PREFIXES = ("/static", "/docs", "/openapi.json", "/assets")
EXEMPT_PATHS = {"/", "/health", "/favicon.ico"}


class RateLimiter:
    """独立类，便于单测"""

    # 每 N 次检查清理一次过期桶，避免大量不同 IP 让字典无限增长
    _SWEEP_EVERY = 256

    def __init__(self, limit_per_min: int):
        self.limit = limit_per_min
        self._buckets: dict[str, deque] = defaultdict(deque)
        self._checks = 0

    def _sweep(self, now: float) -> None:
        stale = [key for key, dq in self._buckets.items() if not dq or dq[-1] <= now - 60]
        for key in stale:
            self._buckets.pop(key, None)

    def check(self, key: str) -> tuple[bool, int]:
        """返回 (是否放行, 剩余额度)。窗口 60s 滑动。"""
        now = time.time()
        self._checks += 1
        if self._checks % self._SWEEP_EVERY == 0:
            self._sweep(now)
        dq = self._buckets[key]
        while dq and dq[0] <= now - 60:
            dq.popleft()
        if len(dq) >= self.limit:
            return False, 0
        dq.append(now)
        return True, self.limit - len(dq)


def client_ip(request: Request) -> str:
    """获取客户端 IP。

    默认只信任直连地址；部署在可信反代（Nginx / Cloudflare）后才读取
    X-Forwarded-For 首段，避免客户端伪造请求头绕过限流。
    """
    if get_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64] or "unknown"
    return request.client.host if request.client else "unknown"


def auth_token_key(request: Request) -> str:
    """从 Authorization: Bearer <token> 取限流键（只做哈希，不校验签名）。"""
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return ""
    token = header[7:].strip()
    if not token:
        return ""
    return "tok:" + hashlib.sha1(token.encode("utf-8")).hexdigest()[:16]


class RateLimitMiddleware(BaseHTTPMiddleware):
    # 已登录流量在同一出口 IP 上的总闸倍数：
    # 校园网 / 公司 NAT 下几十个学生共用一个公网 IP，如果只按 IP 限流会集体 429。
    AUTH_IP_BURST_FACTOR = 10

    def __init__(self, app):
        super().__init__(app)
        limit = max(1, int(get_settings().rate_limit_per_min))
        self.limiter = RateLimiter(limit)                                      # 匿名：按 IP
        self.token_limiter = RateLimiter(limit)                                # 已登录：按 token
        self.auth_ip_limiter = RateLimiter(limit * self.AUTH_IP_BURST_FACTOR)  # IP 总闸

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in EXEMPT_PATHS or any(path.startswith(p) for p in EXEMPT_PREFIXES):
            return await call_next(request)

        client_ip_address = client_ip(request)
        token_key = auth_token_key(request)
        if token_key:
            # 已登录按 token 独立计数（同一校园网 NAT 下每人各有额度），
            # 同时保留一个 IP 总闸，避免伪造随机 token 绕过 IP 限流。
            ok_token, remain_token = self.token_limiter.check(token_key)
            ok_ip, remain_ip = self.auth_ip_limiter.check(client_ip_address)
            ok = ok_token and ok_ip
            remaining = min(remain_token, remain_ip) if ok else 0
        else:
            ok, remaining = self.limiter.check(client_ip_address)
        if not ok:
            return JSONResponse(
                {"detail": "请求过于频繁，请稍后再试（限流: 每分钟 "
                           f"{get_settings().rate_limit_per_min} 次）"},
                status_code=429,
                headers={"Retry-After": "60"},
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
