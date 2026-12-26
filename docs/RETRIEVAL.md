# 检索强化与性能基准（RETRIEVAL）

> 命令均在 `backend/` 目录下执行；质量口径见 [docs/eval-report.md](eval-report.md)，赛题对照见 [docs/COMPETITION.md](COMPETITION.md)。
> 本轮基准环境：Windows 11 / AMD64（32 逻辑核）/ 16.8 GB RAM / Python 3.13.2 / chromadb 1.5.9 / numpy 2.5.5。
> 所有数字均为本机可复跑结果（`scripts/benchmark_retrieval.py`），不同硬件会有差异，看相对趋势即可。

## 1. 检索链路

```text
Agent / KnowledgeRouter.retrieve（多知识源并行，记录 router 总耗时）
├─ major:<id>  MajorKnowledgeSource → GraphRAGService.retrieve
│    ├─ 图谱节点匹配 + 多跳邻居扩展（NetworkX，内存）
│    ├─ VectorStore.query → Chroma HNSW + 查询向量 LRU 缓存
│    └─ 规则 + 词法重排（有智谱 Key 时升级 embedding-3 重排）
└─ books       BookKnowledgeSource → BookService.query
     ├─ 向量候选：Chroma HNSW（filter book_id $in，fetch_k = max(top_k*6, 40)）
     ├─ 词法候选：SQLite FTS5（应用层 CJK bigram；fts5vocab 选稀有词 + AND 组合）
     ├─ FTS-only 候选回查向量余弦 → 统一打分 (cos + 0.6×词法覆盖) / 1.6
     └─ FTS 索引随入库维护；老书首次查询自动补齐（懒迁移）
```

## 2. 这轮解决了什么

### 2.1 修复：Windows 中文绝对路径导致持久化 HNSW 加载失败

- **现象**：书架有 1139 个切片（超过持久化阈值 1000）后，新进程里 `BookService.query` 100% 失败：
  `Error executing plan: Error constructing hnsw segment reader: Error loading hnsw index`；重试（重建客户端）也无效，查询静默返回空。
- **根因**：Chroma 1.5.9 的持久化 HNSW 在 Windows 上，当持久化目录传入**含非 ASCII 字符的绝对路径**
  （本仓库 `C:\Users\杨文才\...\backend\data\chroma`）且集合已经写过 `index_metadata.pickle` 时，`load_index` 失败；
  同一目录用**相对路径**（路径字符串为 ASCII）访问正常。专业库只有 10–14 条，不到持久化阈值，靠日志重放重建，所以没有暴露。
- **修复**（`app/services/vector_service.py`）：`chroma_runtime_path()` 在 Windows 上把非 ASCII 绝对路径优先换算为相对当前工作目录的
  路径（常见布局下就是 `data\chroma`），仍为 ASCII 时直接使用；换算后仍非 ASCII 才退 8.3 短路径 / 原路径。
  缓存键仍用规范绝对路径，不影响不同数据目录隔离。
- **自动恢复**：`is_hnsw_reader_error()` 同时识别 `Nothing found on disk`、`segment reader`、`Loading hnsw index`；
  读写锁外重建客户端并刷新集合句柄后重试一次（`VectorStore._refresh_handle` / `BookService._ensure_collection` 句柄缓存按 client 身份自动失效）。
- 回归测试：`tests/test_retrieval_optimizations.py::test_vector_store_recovers_after_hnsw_error` 等。

### 2.2 并发与延迟

| 改动 | 说明 |
| --- | --- |
| 读写锁 `ChromaRWLock` | 替代全局 RLock：读查询可并发、写入（入库 / 删除 / 重建）独占；写优先防饥饿；同线程可重入；禁止读锁内升级写锁（显式报错避免死锁）。HNSW 失效恢复时在读锁外按写锁重建后重试。 |
| 集合句柄缓存 | `BookService._collections[user] = (client, collection)`，命中时不再每次 `get_or_create_collection`；client 变化自动失效。 |
| 查询不再 `count()` | Chroma 在 `n_results` 大于集合数时直接返回实际数量；省掉每次查询一次跨 FFI 调用。 |
| 查询向量 LRU 缓存 | `embedding_service.embed_query()`：512 条、线程安全；重试 / 评测 / 多知识源并行检索同一问句不再重复 ONNX 编码。 |
| 跳过过泛词法扫描 | FTS5 查询先用 `fts5vocab` 看词频；最稀有查询词仍 > 4000 篇（词法无区分度）时跳过 BM25 排序，交给向量召回。 |
| 入库进度节流 | 大书进度只在整数百分比变化时写 `index.json`。 |
| 观测指标 | `GET /api/metrics` 新增 `retrieval`：`router` / `major:<id>` / `books` 的 count、errors、avg、p50/p95/p99、max，以及 embed / 检索 / 重排 / FTS 分阶段耗时。 |

实测（本机真实书架 3 本书 / 1139 片，10 个问句）：**p50 12.8ms / p95 15.5ms**（嵌入 + 向量 + FTS + 重排全链路）；
专业 GraphRAG：**p50 2.1ms / p95 2.6ms**。并发 16 路 `major:cs + books` 检索可稳定在 ~100ms/请求内。

### 2.3 大规模召回与词法补召回

**HNSW 参数**（只对新创建的集合生效；`vector_service.HNSW_META`，写入 collection metadata）：
`M=32`、`construction_ef=200`、`search_ef=2000`、`batch_size=200`、`sync_threshold=2000`。

同一 10 万级合成语料（512 维聚类向量，noise=0.15）调参实测：

| search_ef | ANN Recall@10 | 单线程 p50 |
| ---: | ---: | ---: |
| 300 | 0.463 | 4.63 ms |
| 1000 | 0.815 | 10.16 ms |
| **2000（生产）** | **0.945** | **15.83 ms** |

**书架 FTS5 词法索引**（`app/services/book_text_index.py`）：
- 每个用户一个 SQLite 文件 `data/books/<user_key>/fts.sqlite3`（WAL，读写连接分离；写入锁串行）；
- 中文采用**应用层 CJK 重叠 bigram 预分词** + 标准 `unicode61` FTS5：不依赖原生扩展/编译器，跨平台开箱即用；
  与第三方 `cjk` / `cjk_bigram` tokenizer 的语义一致（SQLite 3.45 内置没有 cjk 分词器；第三方 `sqlite-cjk-fts`
  只带 macOS 动态库，Windows/Linux 需要现场编译，因此没有采用）；
- 查询：`fts5vocab` 查词频 → 按稀有度取前 3 词做 `AND`（匹配集受最稀有词上界约束）→ 不足再放宽到 2 词 / 1 词；
  过泛词直接跳过（见 2.2）；
- 向量候选与 FTS 候选按 chunk_key 合并去重；FTS-only 候选补查一次向量余弦，统一用
  `(余弦 + 0.6×词法覆盖) / 1.6` 打分，与旧公式一致、便于跨知识源融合；
- 入库时同步写 FTS；删除 / 重建同步清理；旧书（升级前上传）首次查询时按 `chunks.json` 自动补齐。

### 2.4 cross-encoder 精排与查询扩展

| 能力 | 说明 |
| --- | --- |
| 本地 cross-encoder 精排 | `app/services/reranker_service.py`：FastEmbed `TextCrossEncoder`（`bge-reranker-v2-m3-int8`，约 570MB，首次使用下载）。只对原排序前 `RERANKER_TOP_N=4` 个候选、每篇前 180 字做精排（实测约 45ms/篇 → 单次约 180ms），按 `0.7×sigmoid(logit) + 0.3×归一化原分` 融合；模型不可用 / 推理失败 / `RERANKER_ENABLED=0` 时自动回退规则重排。 |
| 查询扩展（多查询 RRF） | `app/services/query_expansion_service.py`：带用户 LLM Key 时用小 Prompt 改写 2–3 条检索式（同义 / 术语 / 英文缩写），原问句 + 改写并行检索后按 RRF（k=60）融合；4 秒超时、LRU 256 / 30 分钟缓存；无 Key / 失败 / `QUERY_EXPANSION_ENABLED=0` 时回退单路检索。 |

> 精排与查询扩展都是「可关闭的增强」：质量优先开启，延迟优先可关；`eval_ablation.py` 固定 `use_cross_encoder=False`，保持消融口径可比。

## 3. 基准结果（可复跑）

```bash
cd backend
python scripts/benchmark_retrieval.py --quick      # ~10 秒（CI 冒烟）
python scripts/benchmark_retrieval.py              # 1 万 / 5 万 / 10 万级 + FTS 10 万 + 端到端
python scripts/benchmark_retrieval.py --scales 100000 --queries 60 --search-ef 2000
```

输出：`backend/data/eval/retrieval_benchmark.json`（`--quick` 写 `retrieval_benchmark_quick.json`）。
基准数据为固定种子的合成语料（不读写真实知识库）；HNSW 用 512 维聚类向量（聚类中心 + 噪声 0.15，归一化），
FTS 用 ~3400 字中文词表随机拼出的切片，并约 2% 切片嵌入 500 个随机三字「专名」做稀有词查询。

### 3.1 HNSW 规模基准（生产参数）

| 片段数 | 入库 | 入库速率 | 单线程 p50 | p95 | ANN Recall@10 | 16 线程 QPS | 并发 p95 | 按 book_id 过滤 p95 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 2.7 s | 3,694 vec/s | 3.24 ms | 4.20 ms | 1.000 | 1020.7 | 15.34 ms | 7.50 ms |
| 50,000 | 35.6 s | 1,403 vec/s | 11.80 ms | 12.84 ms | 1.000 | 352.1 | 56.82 ms | 53.65 ms |
| 100,000 | 107.0 s | 935 vec/s | 15.83 ms | 16.85 ms | 0.945 | 209.7 | 87.72 ms | 88.25 ms |

> 说明：入库耗时是「直接写入预计算向量到 Chroma」的耗时，不包含文本 embedding（真实入库主要耗时在 bge-small 编码）；
> 合成数据是困难场景（簇内噪声高、边界近邻多），真实语料上的 ANN 召回通常更高；
> 过滤查询是 `book_id $in [3 个]` 的 10 万级集合，5 万级过滤 p95 也从 44.96ms（ef=1000）升到 53.65ms（ef=2000），仍远低于 300ms 目标。

### 3.2 FTS5 词法索引（10 万切片）

| 指标 | 数值 |
| --- | ---: |
| 建索引耗时 / 速率 | 3.9 s / 25,721 chunk/s |
| 索引体积（含 WAL） | 62.25 MB |
| 稀有专名查询 p95（20 条，20/20 命中） | 0.54 ms |
| 常见词查询 p95（走阈值跳过） | 6.17 ms |

### 3.3 端到端（本机真实数据）

| 链路 | 规模 | p50 | p95 |
| --- | --- | ---: | ---: |
| `BookService.query`（embed + 向量 + FTS + 重排） | 3 本书 / 1139 片 / 10 问句 | 12.83 ms | 15.49 ms |
| `GraphRAGService.retrieve`（cs） | 14 片段 + 80 节点图谱 / 10 问句 | 2.12 ms | 2.60 ms |

> 上表为规则重排（`RERANKER_ENABLED=0`）。**默认开启 cross-encoder 精排**（`RERANKER_TOP_N=4`、前 180 字）后：
> 书架 **p50 211ms / p95 243ms**，专业 GraphRAG **p50 165ms / p95 235ms**；
> 84 题评测仍为 Recall@5 98.8% / MRR 0.925（排序微调不改变覆盖率/MRR）。

> 首次查询会有一次性成本：embedding 模型加载（约 0.5s，已在 `warm_embedding.py` 预热）、老书 FTS 懒迁移（约 0.4s/千片）。

## 4. 质量评测（未降级）

```bash
cd backend
python scripts/eval_retrieval.py     # 84 题：Recall@5 98.8% (83/84)，MRR 0.925
python scripts/eval_ablation.py      # 纯向量 38.1% → 图谱扩展 98.8%（与之前一致）
```

## 5. 观测：`GET /api/metrics` 新增 `retrieval`

```json
{
  "retrieval": {
    "sources": {
      "router":   { "count": 12, "errors": 0, "avg_ms": 14.2, "p50_ms": 12.9, "p95_ms": 22.1, "p99_ms": 22.1, "max_ms": 22.1 },
      "books":    { "count": 12, "errors": 0, "avg_ms": 13.8, "p50_ms": 12.8, "p95_ms": 15.5, "p99_ms": 15.5, "max_ms": 15.5 },
      "major:cs": { "count": 12, "errors": 0, "avg_ms": 2.2, "p50_ms": 2.1, "p95_ms": 2.6, "p99_ms": 2.6, "max_ms": 2.6 }
    },
    "stages": {
      "books.embed_ms": { "count": 12, "avg_ms": 2.9, "p50_ms": 2.9, "p95_ms": 3.2, "max_ms": 3.2 },
      "books.fts_ms":   { "count": 12, "avg_ms": 0.6, "p50_ms": 0.5, "p95_ms": 1.0, "max_ms": 1.0 },
      "books.rerank_ms": { "count": 12, "avg_ms": 2.6, "p50_ms": 2.5, "p95_ms": 3.4, "max_ms": 3.4 }
    }
  }
}
```

（上面为示意结构，字段：`count / errors / avg_ms / p50_ms / p95_ms / p99_ms / max_ms`；每个来源保留最近 1000 条样本。）

## 6. 调参与限制

- **HNSW 参数只对新创建的集合生效**：老集合（`major_*` 14 条、已有用户书架）保持原参数；
  已有书架若要套用新参数，可在书架点「重建索引」（`needs_reindex` 同样走重建）。
- **cross-encoder 精排**：`RERANKER_ENABLED`（默认 1）、`RERANKER_MODEL`、`RERANKER_TOP_N`（默认 4，约 45ms/篇）、`RERANKER_WEIGHT`（默认 0.7）；模型约 570MB，断网演示前可用 `python scripts/warm_embedding.py` 预热；测试 / CI 默认 `RERANKER_ENABLED=0`。
- **查询扩展**：`QUERY_EXPANSION_ENABLED`（默认 1）、`QUERY_EXPANSION_TIMEOUT`（4s）、`QUERY_EXPANSION_MAX`（3）；同一问句 30 分钟内不重复消耗 token；`eval_ablation.py` 固定 `use_cross_encoder=False`。
- `--search-ef` 可覆盖基准中的 search_ef 做调参实验；`--min-recall` 是 CI 门禁用（`--quick --min-recall 0.9`）。
- 合成基准的聚类数/噪声是人为设定，**不是对真实语料召回的承诺**；质量结论以 `eval_retrieval.py`（84 题人工标注）为准。
- FTS 只补「稀有 / 精确术语」召回；泛化问句交给向量 + 重排（这是有意的取舍：避免 10 万级 BM25 全扫描的慢查询）。
- 词法索引与 Chroma 各自独立：删除书本 / 重建索引会同步清理两者；单进程 SQLite WAL 适用于当前单 Uvicorn worker 部署。
- `p50/p95` 样本是进程内最近 1000 次请求；重启后清零（`/api/metrics` 同生命周期）。

## 7. 容量与规模边界（2026-12-26 压测）

环境同前：32 逻辑核 / 16.8GB RAM / Windows 11 / Python 3.13。以下数字均为本机实测（合成语料），用于回答「数据量上来顶不顶得住」。

### 7.1 向量规模：10 万 → 20 万片段

| 片段数 | 入库耗时（仅写向量） | 入库速率 | 单线程 p50 | p95 | ANN Recall@10 | 16 线程 QPS | 过滤查询 p95 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 2.7 s | 3,694 vec/s | 3.24 ms | 4.20 ms | 1.000 | 1,020.7 | 7.5 ms |
| 50,000 | 35.6 s | 1,403 vec/s | 11.80 ms | 12.84 ms | 1.000 | 352.1 | 53.7 ms |
| 100,000 | 107.0 s | 935 vec/s | 15.83 ms | 16.85 ms | 0.945 | 209.7 | 88.3 ms |
| 200,000 | 284.4 s | 703 vec/s | 19.76 ms | 21.95 ms | 0.882 | 154.3 | 183.3 ms |

- 延迟随规模近似对数增长：**20 万片段仍是 ~20ms 单查 / 16 线程 154 QPS**，检索延迟不是先撞墙的地方。
- **召回**在 20 万时掉到 0.882（仍用 `search_ef=2000`）；20 万+ 建议把新集合的 `hnsw:search_ef` 提到 3000–4000（代价是 p50 约 +5–10ms），或按书/领域分集合。
- 建库（只写向量，不含文本 embedding）20 万约 4.7 分钟；500k–1M 需要更长建库时间与更大内存（索引常驻内存，估算 1M×512 维向量本体约 2GB，另加 HNSW 图）。
- 未测到「硬上限」；按趋势 20 万以内是舒适区，50 万+ 需评估 `search_ef`、分片与内存。

### 7.2 大书入库（单本 9,215 切片 / 6.8MB 文本 / 1,843 章节）

| 阶段 | 结果 |
| --- | --- |
| 总耗时 | 186.5 s（约 49 切片/s；其中向量化占大头） |
| 峰值内存 | 367 MB（含 bge-small 模型 ~208MB） |
| 章节/术语抽取、FTS 建索引 | 合计 < 2 s（25k 切片/s 级），不是瓶颈 |
| 入库后按书查询（reranker 关） | p50 56.4 ms / p95 65.0 ms（9,215 切片过滤查询） |

- **瓶颈是 CPU embedding**：长切片（~400 字）逐条（`batch_size=1`）推理约 **70 docs/s**（整批只有 30 docs/s，已优化）；单个文件上限 20,000 切片 → 约 **6–7 分钟**（后台任务，上传后不阻塞页面）。
- 多本大书同时入库会与在线查询抢 CPU（embedding 会用满多核）；生产上建议加**入库队列/并发上限**（当前未做）。
- 扫描版 PDF 的 OCR 另计：1000 页上限，实际耗时取决于渲染 DPI 与页数。

### 7.3 并发检索与 cross-encoder 精排（已加并发保护）

`KnowledgeRouter.retrieve`（专业 + 书架，真实小数据）并发对比：

| 模式 | 顺序 p50 | 4 并发 p95 | 8 并发 p95 | 16 并发 p95 | 16 并发 QPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| `RERANKER_ENABLED=0` | 18 ms | 36 ms | 55 ms | 99 ms | 161.5 |
| 精排开 · 保护前（TOP_N=4） | 371 ms | 1,638 ms | 3,436 ms | 6,886 ms | 2.3 |
| 精排开 · 保护后（TOP_N=4） | 202 ms | 242 ms | 245 ms | 480 ms | 33.3 |

- **保护前**：精排是 CPU 密集型，多个请求同时精排会把 CPU 占满，16 并发时每个请求要等 6.9s，检索从「丝滑」变成「卡死」。
- **保护后**（`reranker_service._infer_slot`）：同一时刻只跑一个精排，其它请求直接跳过精排、保持原排序（best-effort）。结果：**16 并发 p95 480ms**，吞吐恢复 ~33 QPS；单请求时只精排其中一个知识源（另一源跳过），顺序延迟也从 371ms 降到 202ms。
- 需要极致吞吐/低内存时设 `RERANKER_ENABLED=0`：单查 18ms、16 并发 p95 99ms、161 QPS。

### 7.4 内存占用与部署建议

| 状态 | 常驻内存（Working Set） |
| --- | ---: |
| 空进程（未加载模型） | ~14 MB |
| 加载 bge-small（FastEmbed/ONNX） | ~208 MB |
| 再加载 cross-encoder 精排 | ~1,026 MB（精排额外 ~800 MB） |

- **4C8G** 可支撑 10 万–20 万片段 + 几十并发检索（对话场景 LLM 流式等待占大头）；**2GB 内存机器建议 `RERANKER_ENABLED=0`**。
- 未把 Chroma 索引内存算进上表：它会随被查询过的集合规模常驻，10 万级约百 MB 级；每用户一个书架 collection，随活跃用户数增长。
- 单进程边界仍在：Uvicorn 单 worker；`users.json` / `classroom.json` / `books/index.json` 为整文件原子重写；多本大书入库与查询争抢 CPU。**班级 / 小院系规模（几十用户、总量 10–20 万切片）足够；全校多租户需迁移 SQLite/PostgreSQL + 独立向量服务（或分片多 worker）+ 入库队列。**

### 7.5 多用户共用出口 IP 的限流（已修）

- 旧行为：所有请求按「IP 每分钟 60 次」限流；校园网 NAT 下 40 个学生共用一个公网 IP 会集体 429（E2E 一轮 60+ 请求也复现过）。
- 新行为：**已登录请求按 Bearer token 独立计数**（每人 60/min），并叠加 **10× 的 IP 总闸**（600/min，防伪造随机 token 绕过 IP 限流）；匿名请求仍按 IP 60/min。`RATE_LIMIT_PER_MIN` 配置的是每 token / 匿名 IP 的额度。
