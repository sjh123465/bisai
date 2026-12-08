"""全局 logger 配置 — 每条日志携带请求 ID，便于串联一次请求的多条日志"""
import contextvars
import logging

# 由 RequestID 中间件写入；异步任务会继承创建时的上下文
request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_var.get()
        return True


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(request_id)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
for _handler in logging.getLogger().handlers:
    _handler.addFilter(_RequestIdFilter())


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
