# 工程化约定与校验（ENGINEERING）

> 目标：任何人克隆仓库后，都能用一条命令知道「代码是好的」；改动前后有一致的规范与门禁。
> 检索性能与评测量化见 [docs/RETRIEVAL.md](RETRIEVAL.md)；赛题对照见 [docs/COMPETITION.md](COMPETITION.md)。

## 1. 一键校验

| 范围 | 命令 | 内容 |
| --- | --- | --- |
| 前端（本地） | `npm run verify` | ESLint → `tsc`（checkJs + TS build）→ Prettier → Vitest |
| 后端（本地） | `cd backend && python scripts/verify.py` | pycodestyle（app / tests / scripts）→ pytest 全量（当前 **233 项**） |
| 检索基准冒烟 | `npm run bench:retrieval`（或 `cd backend && python scripts/benchmark_retrieval.py --quick`） | 5 千级 HNSW + FTS5，约 10 秒；`--min-recall 0.9` 可做门禁 |
| 端到端 | `npm run test:e2e` | Playwright 8 条：首页 / 知识图谱画布 / 画布出题判分 / 学习模式互斥 / 公式按需加载 / 登录 / 背单词（含自定义词书导入） |
| 性能基线 | `cd backend && python scripts/eval_retrieval.py` | 84 题检索质量 Recall@5 98.8% / MRR 0.925 |

CI（`.github/workflows/ci.yml`）在 push / PR 时执行同样的门禁：
ruff、pycodestyle（含 scripts）、pytest + 覆盖率 ≥ 65%、检索 Recall@5 ≥ 90%、**检索基准 ANN Recall@10 ≥ 0.9**、
ESLint / tsc / Prettier / Vitest / `npm audit` / Vite 生产构建；独立 E2E job 跑真实后端 + Lighthouse 告警基线。

## 2. 代码规范

- **行尾与缩进**：`.gitattributes` 统一 LF（`*.bat/*.ps1` 保留 CRLF）；`.editorconfig` 统一 UTF-8、2 空格、Python 4 空格。
  `.prettierrc` 使用 `endOfLine: "auto"`，Windows 上用 `core.autocrlf=true` 检出为 CRLF 时也不会误报格式失败。
- **前端**：`frontend/src/**`（核心 / 组件 / 视图模板 / 状态）为严格 TypeScript，编译产物提交在 `frontend/js/**`；
  其余手写 JS 通过 `jsconfig.json` 的 `checkJs` 与 JSDoc 检查，`tsc` 0 错误；ESLint 0 error。
  改了 `frontend/src` 必须 `npm run build:frontend`；改了静态资源要递增 `frontend/sw.js` 的 `CACHE` 版本（当前 `cm-static-v9`）。
- **后端**：PEP 8（行宽 120）+ ruff（E/F/B）；`app/{agents,core,routers,services,plugins}` 分层；关键函数带类型标注与中文 docstring。
- **测试**：新增功能同时补测试；测试不得依赖外部网络与真实 API Key（LLM 用假响应，检索评测走本地 bge-small）。
- **提交**：`feat:` / `fix:` / `docs:` / `refactor:` 前缀 + 中文说明。

## 3. 性能与可观测性预算

| 项目 | 预算 / 现状 |
| --- | --- |
| 专业 GraphRAG 检索 | p50 ≈ 2.1ms / p95 ≈ 2.6ms（本机，14 片段） |
| 书架混合检索（1139 片） | p50 ≈ 12.8ms / p95 ≈ 15.5ms（embed + 向量 + FTS + 重排） |
| 10 万片段 HNSW | 单线程 p50 15.8ms / p95 16.9ms；ANN Recall@10 0.945；16 线程并发 ~210 QPS |
| 10 万片段 FTS5（稀有术语） | p95 0.54ms，索引 62MB，建索引 ~3.9s |
| cross-encoder 精排（默认开启，Top-4×180 字，best-effort 并发保护） | 顺序 p50 ~202ms；16 并发 p95 0.48s（保护前 6.9s）；关精排 18ms / 16 并发 161 QPS；模型常驻 ~800MB |
| 查询扩展（带用户 Key） | 额外一次小 LLM 调用（4s 超时，30 分钟缓存）；失败自动回退单路检索 |
| 观测 | `GET /api/metrics`（teacher）→ `retrieval.sources` / `retrieval.stages` 的 count、errors、p50/p95/p99 |

基准脚本：`backend/scripts/benchmark_retrieval.py`；结果 JSON 写入 `backend/data/eval/`（运行时数据，不入库）。

## 4. 前端工程化路线（决策记录）

赛题推荐现代前端框架（React + Next.js 14+ 等），但本仓库当前是「零构建原生 ES Modules + 核心/视图/状态层 TypeScript」。
经过对比后**本轮选择「全面硬化 + 渐进迁移」，不在赛前一次性重写**：

- 现状优势：断网单机可运行、免 Node 运行时；Lighthouse 性能 97–98；已有 55 个 Vitest + 8 条 E2E；
  核心层 / 视图模板 / 状态已是严格 TypeScript；`npm run build:prod` 已有 Vite 压缩分包。
- 一次性迁移到 Vue 3 / React 的代价：需重写 5 个工作区 + 10 个弹层（约 9k 行 DOM 逻辑），当前 E2E 仅覆盖 8 条主路径，
  赛前回归风险不可控。
- 已落地的工程化底座：`.gitattributes` / `.editorconfig` / `endOfLine:auto`、`npm run verify`、CI 检索基准门禁、
  检索观测指标、`docs/RETRIEVAL.md` / 本文件。

后续迁移路线（strangler，按 tab 渐进，不中断现有功能）：

1. 把已有纯逻辑模块（`src/core/*`、`src/state/store.ts`、`src/features/*View.ts`）继续作为框架无关层保留；
2. 引入 Vite + Vue 3（或 React）+ TypeScript，先迁移「学情」或「练一练」这类模板已纯函数化的工作区；
3. 每迁一个工作区，保留同样的 DOM id / 文案，沿用现有 Playwright 用例与 CSS，新增对应 E2E；
4. 全部迁移完成后再移除旧入口，保持 `/static/index.html` 路径与离线构建产物不变。

## 5. 运行环境

- Python 3.11–3.13（已在 3.13.2 验证）；Node 20+ 仅开发/构建时需要（运行时不依赖 Node）。
- 可选 ffmpeg（视频关键帧）、Docker（编排）。
- 数据目录 `backend/data/` 是运行时数据（图谱、向量库、书架、评测输出），**不入 Git**；
  随仓库分发的静态种子在 `backend/app/knowledge/`（如 `external_refs.json`）。
