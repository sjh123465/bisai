"""预热本地检索模型（部署 / 断网演示前执行）。

用法（在 backend 目录下）:
    python scripts/warm_embedding.py
    python scripts/warm_embedding.py --skip-reranker

- 预热 bge-small Embedding（约 91MB）；降级为哈希兜底时退出码 1；
- 预热 cross-encoder 精排（bge-reranker-v2-m3-int8，约 570MB，受 RERANKER_ENABLED 控制）；
  精排模型失败只告警（运行时会自动回退规则重排），不影响退出码。
"""
import argparse
import sys
from pathlib import Path

# 允许直接运行 scripts/ 下的脚本
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.services.embedding_service import embed_local, warm_up  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="预热本地检索模型")
    parser.add_argument("--skip-reranker", action="store_true", help="只预热 Embedding，不预热 cross-encoder")
    args = parser.parse_args()

    cfg = get_settings()
    print(f"模型缓存目录: {cfg.embedding_cache_dir}")
    print(f"下载源(HF_ENDPOINT): {cfg.hf_endpoint}")
    name, dim = warm_up()
    vecs = embed_local(["快速排序", "Red-Black Tree"], is_query=True)
    print(f"后端: {name} | 维度: {dim} | 试编码: {len(vecs)} 条, {len(vecs[0])} 维")
    if name.startswith("hash"):
        print("❌ 模型未就绪，已降级为哈希兜底。请检查网络/缓存后重试。")
        return 1
    print("✅ 本地 Embedding 已就绪，断网环境可直接启动。")

    if not args.skip_reranker:
        from app.services import reranker_service  # noqa: E402

        if reranker_service.is_enabled():
            print(f"正在预热 cross-encoder 精排: {cfg.reranker_model}（首次约 570MB）...")
            ok, message = reranker_service.warm_up()
            print(("✅ " if ok else "⚠️ ") + f"Cross-encoder: {message}")
        else:
            print("ℹ️ Cross-encoder 精排已禁用（RERANKER_ENABLED=0），将使用规则重排。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
