"""全局配置 — 从 .env 加载"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    # 模型 Key 由请求头 X-LLM-* 提供，服务端不保存、不读取任何 LLM Key。

    # Sandbox
    sandbox_timeout: int = 5
    # 沙箱隔离模式: auto(有 Docker 用 Docker，否则 subprocess) / docker / subprocess
    sandbox_mode: str = "auto"
    sandbox_docker_image: str = "python:3.11-slim"

    # 安全
    auth_secret: str = ""                      # HMAC 签名密钥，留空用开发默认
    rate_limit_per_min: int = 60               # 每 IP 每分钟请求上限
    chat_rate_limit_per_min: int = 20          # 每用户（未登录按 IP）每分钟对话请求上限
    trust_proxy_headers: bool = False          # 部署在可信反代后时，用 X-Forwarded-For 取真实 IP
    # CORS 允许来源，逗号分隔；留空表示任意来源（仅适合本地/演示，且不携带 Cookie）
    cors_origins: str = ""

    # Data
    data_dir: str = "./data"
    chroma_dir: str = "./data/chroma"
    # 每个专业一个图谱文件：<graph_dir>/<major>.json
    graph_dir: str = "./data/graphs"
    # 旧版单文件图谱，仅在 graphs/cs.json 不存在时迁移一次
    graph_file: str = "./data/knowledge_graph.json"

    # 用户书架（上传的电子书）
    books_dir: str = "./data/books"
    book_max_mb: int = 200                     # 单个文件上限（MB）
    book_max_chunks: int = 20000               # 单本书最大切片数
    book_chunk_size: int = 500                 # 目标切片字数
    book_chunk_overlap: int = 80               # 切片重叠字数
    book_embed_batch: int = 32                 # 编码/入库批大小
    book_ocr_mode: str = "auto"                # PDF 本地 OCR: auto(缺字页) / off / force
    book_ocr_dpi: int = 150                    # OCR 页面渲染 DPI
    book_ocr_max_pages: int = 1000             # 单本 PDF 最多 OCR 页数

    # 自定义词书（背单词 · 四六级）— 按用户隔离，文件与索引存这里
    vocab_dir: str = "./data/vocab"

    # Embedding 模型下载源（国内默认走镜像，官方源可设为 https://huggingface.co）
    hf_endpoint: str = "https://hf-mirror.com"
    # FastEmbed 模型缓存目录（首次启动下载 bge-small，约 91MB）
    embedding_cache_dir: str = "./data/models"

    # 本地 cross-encoder 精排（FastEmbed TextCrossEncoder）：首次使用下载约 570MB（INT8）
    # 测试 / CI / 低配机器可设 RERANKER_ENABLED=0 回退规则重排
    reranker_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-v2-m3-int8"
    reranker_top_n: int = 4        # 只精排原排序的前 N 个候选（CPU 上约 45ms/篇，默认 4 篇≈180ms）
    reranker_weight: float = 0.7   # 精排分与原分数融合权重（其余 1 - weight 给原分数）

    # 查询扩展（使用请求携带的用户 LLM Key）：生成 2-3 条检索式并行检索后 RRF 融合
    # 无 Key、超时（秒）、解析失败或设为 0 时自动回退为单路检索
    query_expansion_enabled: bool = True
    query_expansion_timeout: float = 4.0
    query_expansion_max: int = 3

    # Server
    port: int = 8000
    host: str = "0.0.0.0"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
