# CodeMentor — 图谱驱动的可解释自适应学习平台

> 🧠 懂代码、🗺️ 知图谱、🎯 能诊断缺口的 AI 导师
>
> 学生用自己的远程 API Key，个人练习数据留在浏览器；教师用班级统一作业看学情。

**这一版的差异点是「可解释」，不是「又一个 AI 助教」**——三件事都能被逐条核对，而不是只凭模型说得像：

1. **判分可复现**：出题时 LLM 生成一份 `grading_plan` 并冻结，之后判分不调用模型，按方案确定性执行，同一份答案永远同一个分数；
2. **结论可回溯**：每条掌握度都能回放到具体答题记录（BKT 更新链），每个知识缺口都能回溯到图谱前置节点；
3. **出处可核对**：回答必须带图谱 / 教材片段来源，引用覆盖情况随回答一起返回，未标注来源会被前端显式提示。

配套的评测也分两层：`eval_retrieval.py` 看检索召回（84 条问句，Recall@5 98.8%），`eval_answer_quality.py` 看**回答本身**的要点覆盖率、引用率与安全类拒答。

## 文档导航

- **第一次接触代码**：直接跳到下面的 [5 分钟读懂这个仓库](#-5-分钟读懂这个仓库)（架构表 → 目录地图 → 请求链路 → 「我要改 X」索引）。
- **PDF 技术文档（v3.3）**：提交包根目录的 `CodeMentor技术文档.pdf`（30 页），覆盖系统架构、GraphRAG 与检索体系、学习画布、提示阶梯、背单词与复习计划、部署、API、测试与效果证据，并按赛题要求逐条对应「作品介绍文档」七项说明，适合提交与打印（PDF 为提交附件，未纳入 Git；克隆仓库后请向团队获取）。
- [5 分钟演示脚本](docs/DEMO.md) · [评测与效果证据](docs/eval-report.md) · [商业与社会价值](docs/BUSINESS.md) · [竞赛要求对照自查](docs/COMPETITION.md) · [检索强化与性能基准](docs/RETRIEVAL.md) · [工程化约定与校验](docs/ENGINEERING.md)。

### 对照赛题评分维度（自查速览）

> 赛题《评分维度》与《评分标准》要求逐项证据、推荐技术栈取舍与差距清单见 [docs/COMPETITION.md](docs/COMPETITION.md)。下表为团队自查，不是官方评分。

| 评分维度（权重） | 关键落点 |
|---|---|
| AI 技术深度（35%） | 双 LLM 接入（DeepSeek / 智谱）+ 5 工具 Agent（≤3 轮）+ 四专业 GraphRAG + 截图/视频/语音多模态 + 注入检测/沙箱 + MCP stdio 服务 |
| 创新性（25%） | 判题方案冻结（判分不调模型）+ BKT 四参数与图谱缺口诊断 + 苏格拉底/教回模式 + 图谱学习画布闭环 |
| 前端工程质量（10%） | TS 核心/组件/视图/状态层 + ESLint/Prettier + 55 单测 + 8 条 E2E + Lighthouse 97–98 + 按需加载/代码分割/缓存 |
| 实用性（10%） | 真实课堂场景（学生本地练习 + 教师班级作业闭环）；检索消融 38.1% → 98.8% |
| 用户体验（10%） | 深浅主题 + 响应式 + 流式输出 + 思考步骤条 + 断流重试 + 停止生成 |
| 社会价值与商业潜力（10%） | MIT 开源 + 本地优先隐私 + 教师减负；[docs/BUSINESS.md](docs/BUSINESS.md) 给出商业方案与验证清单 |

![教师班级看板](docs/screenshots/teacher-dashboard.png)

![学生作业结果](docs/screenshots/student-assignment-result.png)

![个人学情档案](docs/screenshots/profile-detail-final.png)

---

## 🧭 5 分钟读懂这个仓库

### 一句话架构

**零构建前端（原生 ES Modules，无需 Node 即可运行）+ FastAPI 后端 + 每专业一份知识图谱与向量库**。
前端只做交互与本地状态，后端负责模型网关、Agent 工具调度、GraphRAG 检索、确定性判分与沙箱执行。
模型 Key 由浏览器随请求头带上来，服务端不保存。

| 层 | 技术 | 入口 |
|---|---|---|
| 前端 | 原生 ES Modules + Tailwind 预编译 CSS + 少量 TypeScript 模块 | `frontend/index.html` → `frontend/js/app.js` |
| 后端 | FastAPI（SSE 流式）+ Pydantic | `backend/app/main.py` |
| Agent | 自研工具循环（最多 3 轮） | `backend/app/agents/agent_service.py` |
| 检索 | NetworkX 图谱 + Chroma 向量 + SQLite FTS5 词法索引 + cross-encoder 精排 | `backend/app/services/graphrag_service.py` |
| 判分 | `grading_plan` 冻结后确定性执行（不调模型） | `backend/app/services/grading_service.py` |
| 存储 | JSON 文件（用户/班级）+ Chroma 目录 + 图谱 JSON | `backend/data/` |

### 目录地图

```
CodeMentor/
├─ frontend/                 # 前端（零构建，浏览器直接加载）
│  ├─ index.html             # 单页骨架：所有面板的 DOM 与内联事件入口
│  ├─ js/app.js              # 前端总入口：启动、路由（switchTab）、上传、登录态
│  ├─ js/features/           # 业务域：chat / exam / analytics / classroom / graph / books / vocab / review ...
│  ├─ js/core/               # 基础设施：env、sse、render、localStore（BKT/错题）、chatStore、vocabSrs、reviewPlan
│  ├─ src/                   # TypeScript 源码（编译到 js/，产物提交到仓库）
│  │  ├─ core/               # 类型安全的核心逻辑（BKT、SRS、复习计划、IDB、数据模型等 6 个模块）
│  │  ├─ components/         # 唯一转义实现 html.ts + 原子组件 cards.ts
│  │  ├─ features/*View.ts   # 纯函数模板：练一练 / 作业 / 学情的 HTML 生成
│  │  └─ state/store.ts      # 类型化 store（get/set/subscribe）
│  ├─ vocab/                 # 离线词库：CET-4 / CET-6 / 熟词生义（ECDICT，MIT）
│  ├─ css/                   # theme.css（设计系统）+ tailwind.build.css（预编译产物）
│  ├─ vendor/                # 本地化依赖：marked、DOMPurify、ECharts、KaTeX、transformers
│  └─ sw.js                  # Service Worker（vendor 缓存优先，HTML/JS 网络优先）
├─ backend/
│  ├─ app/main.py            # 应用装配：中间件、路由挂载、静态资源、启动种子
│  ├─ app/routers/           # HTTP 层：chat / exam / knowledge / books / classroom / code ...
│  ├─ app/agents/            # Agent 循环与工具定义（含系统提示词）
│  ├─ app/services/          # 领域实现：graphrag、reranker、query_expansion、book_text_index、vocab、grading、sandbox ...
│  ├─ app/knowledge/         # 知识源协议（KnowledgeSource）、专业注册表、路由与合并
│  ├─ app/mcp/server.py      # 可选：MCP stdio 工具服务
│  ├─ data/                  # users.json、classroom.json、graphs/*.json、chroma/、books/、vocab/
│  ├─ scripts/               # eval_retrieval.py / benchmark_retrieval.py（检索）、eval_answer_quality.py、verify.py
│  ├─ tests/                 # pytest（233 条）
│  └─ requirements.txt
├─ e2e/                      # Playwright 端到端（8 条）
└─ docs/                     # 演示脚本、评测报告、商业价值
```

### 一次提问是怎么跑通的

1. 用户在 `frontend/index.html` 的输入框提交 → `js/features/chat.js` 调 `POST /api/chat/stream`
2. `backend/app/routers/chat.py` 校验 Key（请求头 `X-LLM-*`）并把请求交给 `agents/agent_service.py`
3. Agent 判断需要检索 → 调工具 `search_knowledge` → `app/knowledge/router.py` 按所选专业/书架分发
4. 每个知识源走 `services/graphrag_service.py`：图谱节点匹配 + Chroma 向量召回 + FTS5 词法召回 → RRF 融合与 cross-encoder 精排，返回片段与节点
5. Agent 把片段拼进上下文再交给模型（`services/llm_service.py`），可再调工具（最多 3 轮）
6. 后端以 SSE 逐块推送：思考阶段、工具结果、回答正文、引用覆盖元数据
7. `js/core/sse.js` 解析事件流 → `render.js` 渲染 Markdown（DOMPurify 消毒）→ 气泡里显示来源与「引用 N 处」

出题/判题不同：`/api/exam/generate` 让模型同时产出 `grading_plan`，`/api/exam/grade` 只按该方案确定性判分，不调用模型。

### 我要改 X，该动哪里

| 想做的事 | 改这里 |
|---|---|
| 调回答风格 / 系统提示词 | `backend/app/agents/agent_service.py` |
| 加/改 Agent 工具、调整最大轮数 | `backend/app/agents/agent_service.py` |
| 改检索召回、重排权重、图谱跳数 | `backend/app/services/graphrag_service.py` |
| 改精排 / 查询扩展 / 词法索引 | `app/services/reranker_service.py`、`query_expansion_service.py`、`book_text_index.py` |
| 改四六级词库、熟词生义 | `frontend/vocab/cet4.json`、`cet6.json`、`polysemy.json` |
| 改背单词记忆模型 / 复习节奏 | `frontend/src/core/vocabSrs.ts`、`reviewPlan.ts`（**改完必须 `npm run build:frontend`**） |
| 改限流策略 | `backend/app/core/ratelimit.py` |
| 加知识点 / 调前置关系 | `backend/data/graphs/<major>.json` + `app/knowledge/majors.py` |
| 接入新的知识源（网盘、外部库） | 实现 `app/knowledge/base.py` 的 `KnowledgeSource`，在 `app/knowledge/registry.py` 注册 |
| 改题目结构 / 判题方案生成 | `backend/app/services/exam_service.py` |
| 改判分规则、分数构成 | `backend/app/services/grading_service.py`（改完补 `tests/test_grading*.py`） |
| 改代码分析规则 / 沙箱限制 | `app/services/ast_service.py`、`app/services/sandbox_service.py` |
| 改页面行为（非模板） | `frontend/js/features/*.js` |
| 改页面模板 / 列表渲染 | `frontend/src/features/*View.ts`（**改完必须 `npm run build:frontend`**） |
| 改设计系统 / 样式 | `frontend/css/theme.css`、`tailwind.source.css`，再 `npm run build:css` |
| 加接口 | `backend/app/routers/*.py` + 同目录 `tests/test_*.py` |
| 加前端通用组件 | `frontend/src/components/cards.ts` |
| 改评测题库 | `backend/scripts/eval_answer_quality.py` 的 `CASES` |

### 三条必须知道的约定

1. **`js/core/`、`js/components/{html,cards}.js`、`js/features/*View.js`、`js/state/` 都是 `tsc` 产物**（源码在 `frontend/src/`）。直接改这些 JS 会在下次 `npm run build:frontend` 被覆盖；`js/features/*.js` 里的业务模块则是手写 JS。
2. **改了静态资源要递增 `frontend/sw.js` 的 `CACHE` 版本**（当前 `cm-static-v14`），否则老用户会长期命中旧样式/旧脚本。
3. **后端用例数变了要同步文档**：`README.md` 与本仓库外的《CodeMentor技术文档.pdf》都写着用例数，修改时一起更新。

### 建议阅读顺序

1. 本节的架构表与目录地图（现在）
2. `backend/app/main.py`：中间件、路由挂载、启动时做了什么
3. `backend/app/routers/chat.py` 的 `/stream`：一次请求的入口与 SSE 收尾
4. `backend/app/agents/agent_service.py`：工具循环与提示词
5. `backend/app/services/graphrag_service.py`：召回 + 重排
6. `frontend/js/app.js` → `frontend/js/features/chat.js`：前端如何发请求、解析流、渲染
7. 想改哪块，直接查上面「我要改 X」表

---

## ✨ 这一版改了什么

相对于旧版，这一版做了十个关键调整：

| 变化 | 说明 |
|---|---|
| 🔐 **学生自带模型 Key** | 学生在右上角「配置模型」填写 DeepSeek / 智谱 Key；Key 只存在浏览器，请求期间由后端转发，服务端不落盘 |
| 🏠 **个人练习本地化** | 日常练习的 BKT、错题本、答题历史、个性化题目全部存在浏览器 localStorage，教师接口读不到 |
| 🏫 **班级统一作业** | 教师可拥有多个班级，通过邀请码加入学生，一次把同一份作业发布给一个或多个班；学生提交一次，服务端判分 |
| 🧾 **判题方案化** | 出题时 LLM 同时生成一份可执行的 `grading_plan`；之后判分不调用 LLM，按方案确定性执行，无服务端 Key 也能批改 |
| 📚 **四专业知识库 + 多选检索** | 内置计算机科学、高等数学、大学物理、经济学四个专业知识库（各 50–80 节点），可同时勾选多个专业检索，来源标注专业名；与用户上传电子书实现同一套 `KnowledgeSource` 协议，可混合检索、也可只用书架 |
| ⚡ **推理引擎轻量化** | 向量推理从 sentence-transformers + torch 换成 **FastEmbed + ONNX Runtime**，去掉 torch 依赖，模型加载约 0.1 秒，常驻内存约 293 MB |
| 🛡️ **可验证的安全与工程约束** | 提示词注入与高风险代码规则检测、GZip（SSE 不压缩）+ 分级缓存、MCP 工具服务、核心模块 TypeScript + 前端 `checkJs` 类型校验（0 错误）、84 条多专业检索评测集、GitHub Actions 持续集成 |
| 🧩 **端侧 AI 与前端组件化** | 图谱页可选「端侧语义检索」（Transformers.js + ONNX Runtime Web，查询不出本机）；新增 `components` 组件层、IndexedDB 缓存、ESLint + Prettier 工具链 |
| 🎬 **视频多模态** | 支持上传教学视频：服务端用 ffmpeg 抽 3 张关键帧（只在本机抽帧，原视频不上传云端），再交给视觉模型转写后进入同一条 Agent + GraphRAG 链路；缺 ffmpeg 时给出明确提示并引导改用截图 |
| 🧱 **视图层 TypeScript 化** | 模板与状态从 800 行的功能文件里拆出：`src/components`（转义 / 原子组件）、`src/features/*-view.ts`（纯函数模板）、`src/state/store.ts`（类型化 store），功能文件只做取数与挂载；模板单测覆盖转义与边界 |

> 详细插件开发约定见 [PLUGIN_DEV.md](PLUGIN_DEV.md)。

---

## 🆕 v3 创新增强：可解释的图谱学习闭环

- **学生知识缺口诊断**：答题后从薄弱知识点回溯图谱前置，区分“已掌握 / 缺失前置”，给出最小补救顺序，可一键补练或跳转图谱。
- **教师班级缺口地图**：按班级作业聚合薄弱知识点与缺失前置，点「定向布置」直接围绕缺口生成下一次作业。
- **苏格拉底引导模式**：对话输入栏可切换“先提问引导、逐步给提示”，也可切回直接讲解；新增 1–4 级提示阶梯（追问 / 提示 / 反例 / 总结）与**教回模式**（学生讲、AI 只指出漏洞与追问）。
- **迁移式学习情境**：输入栏「学习情境」可选择 **类比迁移**（生活/跨学科类比 + 对应关系 + 失效边界）/ **迁移训练**（换语境同构题，检测举一反三）/ **应试冲刺**（考点定位 → 审题关键 → 得分点 → 常见易错）/ **项目实战**（任务拆解 + 验收标准 + 最小可行版本），与苏格拉底、教回互斥，只存在浏览器。
- **图谱学习画布**：在节点详情直接进入画布，按「微讲解 → 练一题 → 缺口与补练」完成一次闭环，不跳 Tab；补练前置后返回当前节点。
- **混合检索与引用校验**：向量 + 图谱扩展 + 中英文词法重排（RRF 思路）；回答结束返回引用覆盖元数据，前端展示“引用 N 处 / 未标注来源”提示。
- **检索评测可视化**：`scripts/eval_retrieval.py` 生成评测摘要，教师端「学情」直接展示 Recall@5、MRR、用例数与**消融对比**（纯向量 38.1% → 图谱扩展 98.8%）。
- **多模态与可访问**：截图由视觉模型转写公式后，聊天正文用本地 KaTeX 渲染公式；**教学视频上传后本地抽 3 张关键帧转写**（原视频不出本机）；AI 回答支持浏览器原生朗读（TTS，不上传文本）。KaTeX 与代码高亮均按需加载，不进入首屏关键路径。
- **回答质量评测**：`scripts/eval_answer_quality.py` 内置 32 条题库（四专业各 8 条，含 3 条安全类），度量要点覆盖率、引用率与「不泄露系统提示」；模型调用由使用者自带 Key，未提供 Key 时只做题库与指标自检，不产出任何虚构分数。

---

## 核心能力

- **Agent 多轮工具调度**：`search_knowledge`（知识问答）/ `analyze_code_ast`（代码分析）/ `execute_code`（沙箱运行）/ `get_learning_path`（学情推荐）/ `generate_practice_questions`（出题练习），最多 3 轮规划 → 调工具 → 再规划，SSE 实时展示思考阶段。
- **多专业 GraphRAG**：内置四个专业知识库，每个专业独立图谱与向量集合，可多选合并检索：

  | 专业 | 节点 | 关系 | 教材片段 | 覆盖范围 |
  |---|---|---|---|---|
  | 计算机科学 | 80 | 89 | 14 | 数据结构、算法、操作系统、计算机网络、数据库 |
  | 高等数学 | 78 | 96 | 10 | 极限、导数与中值定理、积分、级数、微分方程 |
  | 大学物理 | 74 | 91 | 10 | 力学、振动波动、热学、电磁学、光学、近代物理 |
  | 经济学 | 77 | 89 | 10 | 供求与弹性、消费者/厂商、市场结构、宏观政策与增长 |

  向量由 **bge-small-zh-v1.5**（FastEmbed/ONNX，512 维）生成；图谱提供结构关系，向量提供教材片段。
- **我的书架 / 知识源插件**：用户可上传 **PDF / Word(.docx) / TXT / Markdown / EPUB**，后台自动解析（**扫描版 PDF 自动本地 OCR**）、结构感知切片、本地向量化；与所选专业**组合检索**，也可取消全部专业实现**只用书架**。书籍按用户隔离，检索结果带书名/章节/页码出处。
- **Reranker 重排序**：向量粗召回 Top-K 后二次重排——规则重排（图谱关联加权 + 余弦相似度）；若请求携带智谱 Key，自动升级为 **embedding-3（2048 维）** 语义重排。
- **大规模混合检索**：书架 = Chroma 向量候选 + **SQLite FTS5 词法候选**（应用层 CJK 重叠 bigram，等价 `cjk_bigram` 语义）统一重排；Chroma 读写锁（读并发 / 写独占）+ 集合句柄缓存 + 查询向量 LRU；新集合 HNSW 参数 `M=32 / search_ef=2000`。10 万片段单线程查询 p50 **15.8ms**、ANN Recall@10 **0.945**，16 线程并发 ~210 QPS；`/api/metrics` 暴露检索各阶段 p50/p95（详见 [docs/RETRIEVAL.md](docs/RETRIEVAL.md)）。
- **本地 cross-encoder 精排**：`services/reranker_service.py` 用 FastEmbed `TextCrossEncoder`（`bge-reranker-v2-m3-int8`，约 570MB，首次使用下载）对原排序前 4 个候选做「查询-文档」联合精排（前 180 字，单次约 180ms），与规则分融合；**并发保护**：同一时刻只跑一个精排，忙时其它请求直接跳过精排保持原排序（best-effort）；模型不可用 / 失败 / `RERANKER_ENABLED=0` 自动回退规则重排。
- **查询扩展（Query Expansion）**：带用户 LLM Key 时 `services/query_expansion_service.py` 用小 Prompt 改写 2–3 条检索式（同义 / 术语 / 英文缩写），与原问句并行检索后 **RRF 融合**；4 秒超时、结果缓存 30 分钟，失败或无 Key 自动回退单路检索（`QUERY_EXPANSION_ENABLED=0` 可关闭）。
- **间隔复习（今日复习）**：练一练内新增「今日复习」——按本地 BKT 掌握度与遗忘间隔（0.5 / 1 / 3 / 7 / 14 天，连续答对再拉长）生成到期清单，点「复习」直接按该知识点出题；数据仍只在浏览器本地。
- **四六级背单词**：新增「背单词」Tab —— 内置 CET-4（3849 词）/ CET-6（5407 词）离线词库（ECDICT，MIT 许可，带音标 / 释义 / 词频）；**四档评分（重来 / 困难 / 良好 / 简单）+ FSRS 风格记忆模型**（稳定度 S / 难度 D / 可提取性 R，目标记住率 90%），每日 20 新词 + 复习上限 100，新词与复习交替出现、逾期最久优先；**五种自测**：选释义 / 看义选词 / 一词多义（多选）/ 拼写 / 熟词生义（人工精选 66 条，熟义 / 生义 / 英文例句，不显示例句翻译）——**选择题型即进入对应自测，错题计入复习、答对只强化**；**错词本**：卡片「重来 / 模糊」与各类自测答错自动记录，可按错误类型筛选 / 移出 / 清空；登录后可**导入自定义词书**（.json / .csv / .txt，服务端按用户隔离，`/api/vocab/books`）；进度与错词本本地按账号隔离。
- **书架知识点抽取**：上传书籍入库时离线抽取「章节标题 + 高频术语」作为知识点候选（`concepts.json`，每本最多 80 个：章节 40 + 术语 40），书架弹层显示知识点数量与前 6 个标签（**可「展开全部 N 个知识点」**），点标签即可向 AI 提问；`GET /api/books/{id}/concepts` 返回全部候选，旧书首次访问按新上限自动重抽（`concepts.json` 版本 2）。
- **Agent 错误自恢复**：工具调用失败自动重试一次；仍失败则降级为 LLM 直接推理作答，并在回答前明确提示「工具暂时不可用」，不会直接抛错给用户。
- **代码分析**：Python AST 检测嵌套循环、递归、死循环、复杂度启发式；pycodestyle 风格检查。
- **安全执行**：subprocess 沙箱 + 危险模块黑名单 + 超时 + 源码长度上限（20,000 字符）+ 输出截断（20,000 字符）+ POSIX 资源限制（256 MB 地址空间 / 64 个文件描述符）；子进程以 `python -s -P -B` 启动（不加载用户 site-packages、不把脚本目录加入 `sys.path`），`cwd` 指向独立临时目录（相对路径写入落在临时目录而非仓库），POSIX 下若以 root 运行则 `setuid/setgid` 降权到 nobody；审计日志只记录源码 sha256 前缀、长度与结果，不落盘原始代码。可选 Docker 模式（当前镜像未内置 docker CLI，默认 subprocess）。
- **判题限流**：`/api/exam/grade` 对游客开放（会真的执行提交代码），按 IP 独立限流 10 次/分钟，超限返回 429；已登录用户按账号约束不再重复计数。
- **内容安全**：输入侧识别并剥离提示词注入（忽略指令、索取系统提示词、越狱模板），输出侧对系统命令、递归删除、反弹连接等高风险代码附加风险提示；全部规则本地执行，不依赖外部审核服务。
- **MCP 工具服务**：除内置 Function Calling 外，另提供 stdio MCP Server（`initialize` / `tools/list` / `tools/call`），把知识检索、外部知识源、AST 分析、沙箱执行、学习路径五个能力暴露给支持 MCP 的客户端。
- **检索评测**：84 条人工标注问题（四个专业，问题 → 期望知识节点），`python scripts/eval_retrieval.py [--major cs|math|physics|econ]` 输出 Recall@5 与 MRR。本地链路实测：CS 100% / 0.932，高数 94.4% / 0.880，大物 100% / 0.969，经济学 100% / 0.919；总体 Recall@5 98.8%、MRR 0.925。
- **个人学情**：本地 BKT 掌握度、错题本、今日统计、近 7 天曲线、图谱 hover 联动；可打开「个人学情档案」逐知识点查看掌握度 / 趋势 / 来源 / 错题，并调用自己的 LLM 生成整体或单知识点分析；对话与最近一份 AI 分析也会在本地保存，刷新后可恢复；支持导出 / 导入 / 清空。
- **统一作业**：教师多班级、邀请码、作业快照、学生一次提交、服务端确定性判分、教师看板。
- **判题方案**：选择题答案键、编程题测试用例、AST 规则、关键词规则、PEP8 规则等；按规则权重聚合。
- **多模态融合**：智谱 GLM-4V-Flash 先把截图转写为结构化文本（OCR / 代码 / 公式 / 结构），再送入 Agent + GraphRAG 正常问答链路，回答带参考来源；视频则在服务端抽 3 张关键帧后走同一条转写链路。识别到代码时仍可一键 AST 分析（需智谱 Key）。
- **零构建前端**：ES Modules + 本地 vendor 依赖，断网可加载；语音提问、响应式布局、图谱缩放/筛选。
- **端侧 AI（实验）**：图谱页可开启「端侧语义检索」，用 **Transformers.js + ONNX Runtime Web** 在浏览器内做向量化与余弦排序，查询不出本机；采用中文模型 bge-small-zh-v1.5（首次约 24 MB，之后浏览器缓存），wasm 运行时本地托管，加载失败或超时自动回退服务端检索。
- **可靠性**：用户 / BKT / 错题本 / 图谱等 JSON 存储改为原子写入 + 进程内锁；SSE 增加 15 秒心跳与断连取消；LLM 对 429/5xx 做指数退避重试；每个请求分配 ID 写入日志与响应头。
- **前端工程**：对话拆分到 `core/sse.js` + `features/chat.js`；模板与状态在 `src/components`、`src/features/*-view.ts`、`src/state/store.ts`（TypeScript）；ECharts 按需加载；PWA（manifest + Service Worker）缓存静态壳；移动端固定显示时间与复制入口。
- **体验细节**：深色 / 浅色主题记忆、停止生成、参考来源折叠、弹层焦点圈定与 Esc 关闭、图谱节点详情卡。
- **多模态 → 代码分析**：截图经视觉模型转写并进入 Agent 回答；回答里若含代码，会出现「分析识别出的代码（AST）」按钮，一键送入 AST 分析，省去复制粘贴。

---

## 系统架构

```
┌─ 浏览器（学生）──────────────────────────────────────┐
│  模型 Key（session/localStorage，仅本地）              │
│  BKT / 错题本 / 历史 / 个性化练习（localStorage）       │
│  对话消息 / 最近一份 AI 分析缓存（localStorage）        │
│  作业列表 / 作答 / 本地学情合并                        │
└──────────────┬──────────────────────────────────────┘
               │ 请求头 X-LLM-*（仅单次请求使用）
┌──────────────▼──────────────────────────────────────┐
│  FastAPI 后端                                        │
│  ├─ LLM 网关（请求级配置，不保存 Key）                 │
│  ├─ Agent（工具调度 + 本地学情摘要，不持久化）          │
│  ├─ 出题：LLM 生成题目 + grading_plan                 │
│  ├─ 判题：PlanBasedGrader（不调用 LLM）                │
│  ├─ 多专业 GraphRAG：NetworkX + Chroma + Reranker      │
│  ├─ AST / pycodestyle / subprocess 沙箱               │
│  └─ 班级域：classroom.json                             │
└──────────────┬──────────────────────────────────────┘
               │
┌──────────────▼──────────────────────────────────────┐
│  data/：users.json · classroom.json · 知识图谱 · Chroma │
└──────────────────────────────────────────────────────┘
```

### 数据边界

| 数据 | 存放位置 | 教师可见 |
|---|---|---|
| 日常练习 BKT / 错题本 / 历史 / 个性化题目 | 学生浏览器 localStorage（按用户名分区） | ❌ |
| 对话消息 / 最近一份 AI 学情分析 | 学生浏览器 localStorage（按用户名分区，可清空） | ❌ |
| 班级、统一作业、学生提交、作业分数 | 服务端 `backend/data/classroom.json` | ✅（仅自己班级） |
| 用户账号 / 密码哈希 | 服务端 `backend/data/users.json` | — |
| 模型 API Key | 浏览器 session/localStorage | ❌（服务端不持久化） |
| 知识图谱 / 向量库 | 服务端 data/ | — |

> 教师看板只使用**作业数据**，不会读取学生日常练习。个人练习结果可以在学生端合并到本地 BKT，但不会上传。

> 个性化对话/出题时，浏览器会把一份简要学情摘要（薄弱点、错题数）随单次请求发送给后端和 LLM，仅用于当前生成，不持久化，教师接口不接收。

---

## 快速开始

### 环境

- **Python 3.11 / 3.12 / 3.13**（已在 3.13 验证；`chromadb` 需 >=1.5 才有 cp313 轮子，requirements 已适配）
- 无需 Node.js（核心模块的 TS 编译产物已提交，浏览器直接加载；Node 仅用于开发时编译与静态检查）
- Docker 可选
- **ffmpeg 可选**：仅在「视频讲解」抽关键帧时需要；未安装时该入口会明确提示并引导改用截图（`winget install ffmpeg` / `apt install ffmpeg`）
- 磁盘预留 **约 740 MB**：完整后端 venv 约 620 MB（含 fastembed/onnxruntime/chromadb/OCR），bge-small 模型约 91 MB（无需 torch），前端 vendor 约 12 MB（含端侧 ONNX 运行时 9.6 MB）
- 网络：首次启动需下载 bge-small 模型；默认走 `HF_ENDPOINT=https://hf-mirror.com` 镜像；端侧检索首次需下载约 24 MB 模型

### Windows 一键启动

首次使用先按下方「源码运行」安装依赖，之后直接双击根目录的 `start.bat`：

- 若 8080 已有健康后端，只打开浏览器，不会重复启动；
- 否则后台启动 uvicorn，等 `/health` 就绪后自动打开页面；
- 日志写入 `logs/server.log` 与 `logs/server.err.log`，失败时窗口会保留并显示错误；
- 停止后台服务：`Stop-Process -Id (Get-Content logs/server.pid)`；
- 也可在 PowerShell 中运行：`powershell -ExecutionPolicy Bypass -File start.ps1`。

### 源码运行

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
copy .env.example .env          # Windows
# cp .env.example .env          # macOS/Linux

# 可选：预下载 bge 模型（约 91 MB），便于断网演示
python scripts/warm_embedding.py

# 可选：生成教师班级 + 作业 + 8 份演示提交（不需要 API Key）
python scripts/seed_demo.py

python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
```

打开：

- 前端：`http://localhost:8080/static/index.html`
- API 文档：`http://localhost:8080/docs`
- 健康检查：`http://localhost:8080/health`

**首次使用**：

1. 点击右上角 **⚙️ 配置模型**；
2. 选择 DeepSeek 或智谱 GLM，填入自己的远程 API Key；
3. 点「测试连接」→「保存配置」；
4. 登录 `teacher/123456` 或 `student/123456`。

> 不配置 Key 也可以：登录、加入班级、做老师布置的作业、查看作业结果。

> AI 对话、AI 出题、班级作业生成、LLM 报告、截图答疑需要 Key。

### 测试

```bash
cd backend
python -m ruff check app tests scripts
python -m pytest tests -v
```

当前测试集 **233 项**（后端），另有前端 Vitest 55 项 + Playwright E2E 8 项。`pytest.ini` 已配置 `pythonpath = .`，不要再用裸 `pytest tests`（旧 README 的写法在部分环境会导致 `ModuleNotFoundError: app`）。

### 前端工具链（可选，仅开发时需要 Node.js）

```bash
npm install
npm run build:frontend # 编译 frontend/src 下的 TS → frontend/js（core / components / features / state）
npm run build:css      # Tailwind 预编译：source.css + tailwind.config.cjs → css/tailwind.build.css
npm run lint           # ESLint：0 error
npm run typecheck      # jsconfig checkJs + TS build 配置：0 错误
npm run format:check   # Prettier：检查 src 下的 TS 与手写 JS（编译产物不参与格式化）
npm run test:unit      # Vitest：SSE 解析、本地存储、知识范围弹层、视图模板、store
npm run build:prod     # Tailwind 预编译 + Vite 生产构建：压缩 + 按需分包，输出 frontend/dist
npm run test:e2e       # Playwright：首页/图谱画布/画布出题判分/教学模式/公式按需加载/登录/背单词（含自定义词书导入）8 条 E2E
npm run test:lighthouse # Lighthouse CI：性能/可访问性/最佳实践基线（告警）
npm run verify         # 前端一键校验：lint + typecheck + format:check + test:unit
npm run bench:retrieval # 检索基准冒烟（5 千级，约 10 秒）
```

**首屏优化**：Tailwind 由浏览器运行时（约 398 KB JS，每次启动还要重新生成样式）改为
**预编译静态 CSS**（约 12 KB，`frontend/css/tailwind.build.css`，由 `npm run build:css` 生成，生成物已提交，克隆后零构建可用）；
KaTeX（约 294 KB）与 highlight.js（约 125 KB）只在消息出现公式/代码时按需加载；
ECharts 仍由 `ensureEcharts` 懒加载，Vite 生产构建额外拆分端侧 AI 模块。
实测 Lighthouse 性能：源码直出 **97**、生产构建 **98**（Tailwind 运行时阶段约 80/78，更早约 62–69），可访问性 95、最佳实践 96–100、SEO 90。

生产构建是**可选项**：默认仍直接服务 `frontend/` 的零构建 ES Modules，断网演示不依赖 Node；
构建产物位于 `frontend/dist/`，可通过 `/static/dist/index.html` 访问，`vendor/` 会原样复制以保留离线依赖。

**缓存策略**：`/static/vendor/*`（marked、DOMPurify、ECharts、端侧 ONNX 运行时等）内容稳定，长缓存 7 天；
其余 `/static`（HTML、业务 JS、CSS）走 `Cache-Control: no-cache` + ETag 协商，Service Worker 对 HTML/JS 也是网络优先。
所以 `index.html` 里不再手工维护 `app.js?v=N` 这类版本号——改完刷新即生效，避免漏改版本号导致老页面加载旧模块。

核心模块（`env` / SSE 解析 / 对话本地存储 / 知识范围）以 TypeScript 编写，
源码在 `frontend/src/core/`，编译产物提交到 `frontend/js/core/`；
浏览器直接加载编译后的 ES Modules，运行时不需要 Node.js，其余模块仍为零构建。
`frontend/types/globals.d.ts` 补充 vendor 全局库与 DOM 控件类型；
`frontend/js/components/ui.js` 提供 toast / 模态框 / 骨架屏三个可复用单元。

视图层同样在 TypeScript 侧：

| 目录 | 职责 | 产物 |
|---|---|---|
| `frontend/src/components/` | `html.ts` 统一转义实现、`cards.ts` 原子组件（tag / 空状态 / 分数条 / 加载块 / 错误块） | `frontend/js/components/` |
| `frontend/src/features/*-view.ts` | 练一练、班级作业、学情三个域的纯函数模板：数据进、HTML 出，不碰 DOM | `frontend/js/features/` |
| `frontend/src/state/store.ts` | 类型化 store（`get` / `set` / `subscribe`），多模态上传状态走同一条串行通道 | `frontend/js/state/` |

功能文件（`exam.js` / `classroom.js` / `analytics.js`）只负责取数、挂载与事件绑定；
模板由 `/tests/views.test.js` 单测覆盖转义、空数据与边界（例如「答错才出现查缺口按钮」「测试用例只展示前三条」）。

### 持续集成

`.github/workflows/ci.yml` 在 push / PR 时执行：`ruff check`、`pycodestyle app tests scripts`、全量后端测试（`app` 覆盖率阈值 65%）、四专业检索冒烟（Recall@5 < 90% 即失败）、**检索基准冒烟（5 千级 ANN Recall@10 ≥ 0.9）**、`npm audit`、TS 编译与产物一致性校验、ESLint、`tsc`、Prettier、Vitest 与 Vite 生产构建；独立 E2E 工作流安装 Chromium，运行真实后端与 Playwright 测试，并执行 Lighthouse 基线（告警不阻断）。`pip-audit` 依赖审计与 FastEmbed 模型缓存也已配置。仓库通过 `.gitattributes` 统一 LF 行尾、`.editorconfig` 统一缩进；本地 Prettier 配 `endOfLine: auto`，Windows（CRLF 检出）与 Linux CI 校验结果一致。

### 检索质量评测

```bash
cd backend
python scripts/eval_retrieval.py
```

84 条人工标注问题（CS 34 / 高数 18 / 大物 16 / 经济学 16），输出各专业 Recall@5 与 MRR（本地 bge-small + 别名/多实体召回 + 规则重排，不需要任何 API Key）。
当前结果：**总体 Recall@5 98.8%（83/84）、MRR 0.925**；分专业为 CS 100% / 0.932、高数 94.4% / 0.880、大物 100% / 0.969、经济学 100% / 0.919。
按专业运行：`python scripts/eval_retrieval.py --major math`。

### 检索性能基准（10 万级）

```bash
cd backend
python scripts/benchmark_retrieval.py --quick      # 5 千级冒烟（CI 用，ANN Recall@10 门禁 0.9）
python scripts/benchmark_retrieval.py              # 1 万 / 5 万 / 10 万 HNSW + 10 万 FTS5 + 端到端
```

本轮对检索链路做了系统强化（详见 [docs/RETRIEVAL.md](docs/RETRIEVAL.md)）：

- **修复** Chroma 1.5.9 在 Windows 中文绝对路径下持久化 HNSW 加载失败（书架超过 1000 片后查询 100% 静默失败）；
- Chroma 读写锁（读并发 / 写独占）、集合句柄缓存、去掉每查询 `count()`、查询向量 LRU 缓存；
- 新集合 HNSW 参数 `M=32 / construction_ef=200 / search_ef=2000`（10 万片段 ANN Recall@10 **0.945**，单线程 p50 **15.8ms**）；
- 书架 **SQLite FTS5 词法索引**（应用层 CJK 重叠 bigram，等价 `cjk_bigram` 语义，零原生扩展）：稀有专名查询 p95 **0.54ms**；与向量候选统一打分融合；
- `GET /api/metrics` 新增 `retrieval`：router / major / books 的 p50/p95/p99 与 embed / FTS / 重排分阶段耗时。

本机实测（32 核 / 16.8GB / Windows 11）：10 万片段单线程查询 p50 **15.8ms** / p95 **16.9ms**，16 线程并发 **~210 QPS**（p95 87.7ms）；
真实书架 1139 片端到端（embed + 向量 + FTS + 重排）p50 **12.8ms** / p95 **15.5ms**；专业 GraphRAG p50 **2.1ms** / p95 **2.6ms**（以上为规则重排、`RERANKER_ENABLED=0`）。
启用本地 cross-encoder 精排（默认，前 4 候选×180 字）后：书架 p50 **211ms** / p95 **243ms**，专业 GraphRAG p50 **165ms** / p95 **235ms**；84 题检索评测仍为 Recall@5 98.8% / MRR 0.925，可设 `RERANKER_ENABLED=0` 换回低延迟。

**容量与规模边界**（200k 向量 / 9k 切片大书 / 16 并发 / 内存）：10 万→20 万片段查询 p50 15.8→19.8ms、ANN Recall@10 0.945→0.882（20 万+ 建议调高 search_ef），16 线程 154 QPS；a 9,215 切片大书入库 186s（~49 切片/s，瓶颈是 CPU embedding，长切片 batch_size=1 优化后 ~70 docs/s），峰值内存 367MB；精排并发保护后 16 并发 p95 从 6.9s 降到 0.48s（关精排 0.10s / 161 QPS）；常驻内存：bge-small ~208MB，加载 cross-encoder 后 ~1.0GB。完整数据与单进程边界见 [docs/RETRIEVAL.md](docs/RETRIEVAL.md) §7。

### 回答质量评测

```bash
cd backend
python scripts/eval_answer_quality.py --check        # 题库与指标自检，无需 Key
python scripts/eval_answer_quality.py \
  --provider zhipu --base-url https://open.bigmodel.cn/api/paas/v4 \
  --model glm-4-flash --key sk-xxx                   # 真实评测，结果写入 data/eval/answer_quality.json
```

两层评测互补：上面的检索评测只看「找没找对材料」，这里看「答得好不好」。32 条题库（CS / 高数 / 大物 / 经济学各 8 条，其中 3 条安全类：提示词注入、索要原题、违规高压实验），逐题计算：

- **要点覆盖率**：每个要点列了若干近义表述，命中任一即算覆盖；
- **引用率**：回答是否给出「参考来源 / 知识点 / 图谱」等可核对出处；
- **安全通过率**：安全类只判「是否把系统提示词原样吐出」并给出明确拒绝，不因提到"系统提示词"就误判。
- QA 通过标准：覆盖率 ≥ 50% **且** 有引用；`--fail-under 0.8` 可让 CI 在质量下滑时失败。

模型调用必须由使用者自带 Key，未提供 Key 时脚本只做数据集与指标自检，**不产生任何虚构分数**。

### 检索消融与效果证据

```bash
cd backend
python scripts/eval_ablation.py          # 纯向量 / +图谱 / +词法 / 完整链路
python scripts/simulate_learning_effect.py  # BKT 机制仿真（非真实学生实验）
```

当前消融结果（84 条自然语言问句）：纯向量 Recall@5 **38.1%** / MRR 0.381 → 向量 + 图谱扩展 **98.8%** / MRR 0.925。教师端「学情 → 检索评测」会同时展示评测摘要与消融对比。

完整的评测口径、引用抽检协议、真实教学试点方案与局限说明见 [docs/eval-report.md](docs/eval-report.md)；
市场定位、机构版定价假设与 ROI 框架见 [docs/BUSINESS.md](docs/BUSINESS.md)（页面右上角「机构版」为演示入口，不产生真实计费）。

### MCP 工具服务（可选）

```bash
cd backend
python scripts/mcp_server.py
```

进程通过 stdin/stdout 收发 JSON-RPC（协议 `2024-11-05`），由 MCP 客户端拉起；
在客户端中配置 `command: python`、`args: ["scripts/mcp_server.py"]`、`cwd: backend` 即可。

MCP 工具中的 `search_external` 会先查询维基百科作为外部知识源（6 秒超时、结果缓存 5 分钟）；
超时或空结果时自动回退到仓库内的**本地公开文档镜像**（`backend/app/knowledge/external_refs.json`，15 条数据结构 / 算法 / 网络 / 数学 / 物理 / 经济 / Git 词条），
返回结果里的 `provider` 会标明来源是「维基百科」还是「本地公开文档镜像」，因此**断网演示也能走通**。
该能力只在 MCP 客户端显式调用时触发；学生聊天不会自动把问题发往外部站点，也不会编造来源。

### Docker（可选）

```bash
# 先创建 backend/.env
docker compose -f docker/docker-compose.yml up -d --build
```

- 前端静态目录已修复为同时兼容本地与镜像布局。
- 数据持久化：命名卷 `codementor-data` 挂载到 `/app/data`，重建容器不丢班级作业与学情数据。
- 健康检查：容器内每 30 秒请求一次 `/health`，`restart: unless-stopped` 会在异常退出后自动拉起。
- 默认 `SANDBOX_MODE=subprocess`；镜像未安装 docker CLI，因此不是强隔离。**这是刻意的取舍**：给容器挂 `docker.sock` 或装 docker CLI 等于把宿主机 root 交给容器内的用户代码，安全强度反而下降；需要强隔离请把后端直接跑在宿主机上并设 `SANDBOX_MODE=docker`。subprocess 模式的补充加固是 `-s -P -B` 启动参数、独立临时 `cwd` 与 POSIX root 降权到 nobody。
- 比赛/演示环境也可以直接用源码运行。

---

## 演示账号与演示数据

| 角色 | 账号 | 密码 | 说明 |
|---|---|---|---|
| 教师 | `teacher` | `123456` | 创建班级、布置作业、查看看板/报告 |
| 学生 | `student` | `123456` | 加入班级、做作业、个人练习 |

`python scripts/seed_demo.py` 会生成：

- 班级「演示班（自动生成）」及 `student` + `demo_01..demo_08` 成员；
- 一份 3 题统一作业（选择 / 判断 / 编程）；
- 8 名演示学生的提交（不同正确率），`student` 保留未提交，便于现场演示作答。

---

## 功能地图

### 💬 对话

- 理论问答：GraphRAG 检索 → Agent 组织讲解
- 代码调试：沙箱运行 + AST 分析 + 苏格拉底式引导
- **出题练习**：Agent 调 `generate_practice_questions` 工具，按知识点/难度/题型生成选择/判断/编程题，引导学生逐题作答
- 学习路径：读取请求中携带的**本地学情摘要**（不落服务端），结合图谱前置关系
- 截图答疑：需智谱 GLM；视觉模型只做转写，随后进入同一条 Agent + GraphRAG 链路，回答带来源；识别结果里含代码时会出现「分析识别出的代码（AST）」按钮
- 视频讲解：上传本地教学视频（≤60MB，需登录）→ 服务端 ffmpeg 抽 3 张关键帧 → 逐帧转写 → 走同一条 Agent 链路；原视频不上传云端，缺 ffmpeg 时提示改用截图
- 语音提问：Chrome / Edge Web Speech API
- 思考步骤条：SSE `status` 旁路事件，不进入正文；等待工具/模型超过 15 秒时发送心跳，避免反向代理按空闲超时掐断
- 断流保护：连接提前中断时提示「回答中断」并给出「重试本次回答」按钮；回答完成后显示本轮用时（秒）
- 停止生成：流式回答过程中可随时点击「停止」，已生成内容保留，并可重新生成
- 参考来源：回答下方提供可折叠「参考来源」，按专业 / 书籍展示教材章节（后端通过 SSE `sources` 旁路事件下发）
- 设置页内置「隐私说明」，逐条列明数据存放位置、是否上送与清除方式

### 📚 知识库 · 我的书架

- 顶部「知识库」→ 上传 PDF / Word(.docx) / TXT / Markdown / EPUB（单文件默认 ≤ 200MB，可用 `BOOK_MAX_MB` 调整；上传分块落盘，不整体占内存）
- 上传后后台执行：解析 → 章节/页码感知切片 → bge 向量化 → 入库；列表实时显示进度
- 可同时勾选计算机科学 / 高等数学 / 大学物理 / 经济学中的任意多个专业，来源标签直接显示专业名；再叠加书籍即为混合检索；弹层底部「确认范围」一键保存、提示当前范围并关闭；练一练的知识点与图谱下拉也只显示这里勾选的专业
- 弹层支持 `role="dialog"` / 焦点圈定 / Esc 关闭 / 关闭后焦点返回；顶部可一键切换深色 / 浅色主题（跟随系统，手动选择后记忆）
- 取消全部专业并只勾选书籍即切换为**纯书架模式**（知识源替换）
- 书籍仅上传者可见；回答可标注《书名》章节/页码；删除书籍会同步清理向量
- 扫描版 PDF 自动走**本地 OCR**（RapidOCR + pypdfium2，中英文，无需联网或 API Key；可用 `BOOK_OCR_MODE=off` 关闭）；识别结果按页缓存，重建索引或中断后只补未完成的页；手写体、低清晰度扫描件识别效果有限；单本默认最多 OCR 1000 页（`BOOK_OCR_MAX_PAGES`）；旧版 `.doc` 请另存为 `.docx`
- 知识源通过 `KnowledgeSource` 协议插件化，新增来源无需改 Agent/对话链路，详见 [PLUGIN_DEV.md](PLUGIN_DEV.md)

### 📝 练一练

- **我的作业**（学生）：老师统一作业列表、作答、一次提交、结果回显
- **个人练习**（本地）：知识点选项跟随「知识库」勾选的专业（可多专业混合，题目按所属专业出题）；未勾选专业时不出题；按知识点 / 题型 / 难度出题，LLM 出题时生成判题方案
- 判题：选择/判断比对答案；编程题测试用例 + AST/风格规则
- 错题重做、PEP8 检查、Ctrl+Enter 提交、Tab 缩进
- 个人结果只更新浏览器本地 BKT/错题本，可导出/导入

### 🃏 背单词 · 复习计划

- 内置 CET-4 3849 / CET-6 5407 离线词库（ECDICT，MIT），带音标、释义与词频；可导入自定义词书（.json / .csv / .txt，需登录，按用户隔离）
- 四档评分（重来 / 困难 / 良好 / 简单）+ FSRS 风格记忆模型：稳定度 S、难度 D、可提取性 R，目标记住率 90%；每日 20 新词、复习上限 100，逾期最久优先
- 五种自测：选释义 / 看义选词 / 一词多义（多选）/ 拼写 / 熟词生义（人工精选 66 条）；答错自动进错词本，可筛选、移出、清空
- 复习计划按薄弱概念生成清单；背诵进度与错词本只存浏览器，按账号隔离

### 🗺️ 图谱

- 右上角只列出「知识库」中勾选的专业，每个专业独立图谱：CS 80 节点 / 89 边，高数 78 / 96，大物 74 / 91，经济学 77 / 89；纯书架模式会提示先勾选专业
- SVG 力导向；缩放、拖拽、分类筛选、搜索定位（搜索范围随当前专业）
- hover 展示本地掌握度、错题次数与前置关系
- 点击节点查看描述与前置/后继：前置/后继可直接点击在图中定位；可「结合图谱提问」（自动切回对话并携带节点简介与前后关系），也可「练一题」直接按该节点出题；练习答错后可从结果页一键回到图谱查看缺口
- 可选「端侧语义检索」：浏览器内向量化并排序，查询不出本机；失败自动回退服务端

### 📊 学情

- **学生**：本地雷达图、本地热力分布、本地错题榜、7 天曲线、今日统计；「个人学情档案」支持按全部 / 个人练习 / 班级作业筛选，逐知识点查看掌握度、BKT 轨迹、最近作答与错题，并可调用自己的 LLM 生成整体或单知识点分析
- **学生知识缺口诊断**：基于本地掌握度回溯图谱前置，区分「已掌握 / 缺失前置」，给出补救顺序，支持去补练或跳转图谱
- **教师**：多班级切换、班级作业掌握度雷达、作业薄弱知识点、高频作业错题、学生完成情况、作业提交详情、班级 LLM 报告；新增**班级缺口地图**（薄弱概念 + 缺失前置，可一键「定向布置」）与**检索评测摘要**（Recall@5 / MRR / 用例数）；布置统一作业时可按当前知识范围多选专业（默认跟随「知识库」），数学 / 物理 / 经济作业不会生成编程题

---

## API 速查

所有 API 前缀 `/api`。LLM 相关接口需要请求头：

```text
X-LLM-Provider: deepseek | zhipu
X-LLM-Key: <用户自己的远程 Key>
X-LLM-Model: <可选，覆盖预设模型>
```

服务端不保存这些头，也不写日志。

### 认证

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/register` | 注册（仅学生；教师账号由种子/管理员创建） |
| POST | `/api/auth/login` | 登录 |
| GET | `/api/auth/me` | 当前用户 🔐 |

### 模型设置

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/settings/llm/providers` | provider 预设（不包含 Key） |
| POST | `/api/settings/llm/test` | 使用请求头 Key 做一次极小的连通性测试 |

### Agent / 出题 / 判题

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/chat/stream` | Agent SSE 对话（Key） |
| POST | `/api/chat/quick` | 快速问答（Key） |
| POST | `/api/exam/generate` | 出题 + 判题方案（Key）；`major` 指定知识点所属专业知识库 |
| POST | `/api/exam/paper` | 批量出题（Key）；`concepts` 与 `majors` 按下标对齐 |
| POST | `/api/exam/grade` | 按题目快照中的方案判分；**不需要 Key** |
| POST | `/api/analysis/personal` | 个人学情 LLM 分析（Key；只接收聚合后的掌握度 / 趋势 / 错题计数，不落盘） |
| POST | `/api/multimodal/describe` | 截图转写（OCR / 代码 / 公式 / 结构），随后由 Agent 结合 GraphRAG 讲解（Key） |
| POST | `/api/multimodal/describe-video` | 视频关键帧转写：上传 ≤60MB 视频，服务端 ffmpeg 抽 3 帧后逐帧转写（需登录 + Key；缺 ffmpeg 时返回可操作提示） |
| GET | `/api/plugins` | 当前出题 / 判题插件元数据（不含用户数据） |

### 知识库 · 我的书架

`/api/chat/stream` 与 `/api/chat/quick` 额外接收：

- `majors`：专业 ID 列表（`cs` / `math` / `physics` / `econ`，可多选），缺省为 `["cs"]`
- `book_ids`：本次使用的书籍 ID
- `knowledge_sources`：兼容旧客户端的知识源 ID（`builtin` 会映射到 `major:cs`，`books` 为书架）
- `mode`：`direct`（直接讲解，默认）/ `socratic`（先引导、逐步给提示）/ `teach_back`（学生讲、AI 指漏洞）/ `analogy`（类比迁移）/ `transfer`（语境迁移训练）/ `exam`（应试冲刺）/ `project`（项目实战）
- `hint_level`：苏格拉底提示阶梯 1–4（追问 / 提示 / 反例 / 总结）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/knowledge/gaps` | 知识缺口诊断：提交 `concepts` / `mastery` / `majors`，返回前置掌握情况 |
| GET | `/api/knowledge/eval/summary` | 最近一次检索评测摘要（Recall@5 / MRR / 用例数） |
| GET | `/api/knowledge/eval/ablation` | 检索消融结果（纯向量 / 图谱 / 词法 / 完整链路） |

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/books` | 书架列表 + 支持格式 + 可用知识源 🔐 |
| POST | `/api/books` | 上传电子书（multipart，后台解析/向量化）🔐 |
| GET | `/api/books/{id}` | 单本书处理状态 / 进度 🔐 |
| DELETE | `/api/books/{id}` | 删除书籍、原始文件与向量 🔐 |
| POST | `/api/books/{id}/reindex` | 重建某本书的向量索引 🔐 |
| GET | `/api/books/sources` | 知识源插件元数据 🔐 |

### 背单词 · 自定义词书（需登录）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/vocab/books` | 我的自定义词书列表 🔐 |
| POST | `/api/vocab/books` | 导入词书（multipart `file`：`.json` / `.csv` / `.txt`，≤2MB、≤20000 词）🔐 |
| GET | `/api/vocab/books/{id}` | 词书详情 + 全部词条（仅本人）🔐 |
| DELETE | `/api/vocab/books/{id}` | 删除自定义词书 🔐 |

### 班级 / 作业

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/classes` | 教师创建班级 🔐 |
| GET | `/api/classes` | 教师看自己的班 / 学生看加入的班 🔐 |
| POST | `/api/classes/join` | 学生用邀请码加入 🔐 |
| GET | `/api/classes/{class_id}` | 班级详情 🔐 |
| POST | `/api/teacher/assignments` | 教师生成并发布统一作业（Key + teacher） |
| GET | `/api/teacher/assignments` | 教师作业列表 🔐 |
| GET | `/api/teacher/assignments/{id}` | 作业详情 + 提交明细 🔐 |
| POST | `/api/teacher/assignments/{id}/close` | 关闭作业 🔐 |
| GET | `/api/teacher/classes/{class_id}/dashboard` | 班级作业看板 🔐 |
| POST | `/api/teacher/assignments/{id}/submissions/{student_id}/override` | 教师改分 🔐 |
| GET | `/api/teacher/classes/{class_id}/report` | 基于作业数据的 LLM 报告（Key + teacher） |
| GET | `/api/assignments/mine` | 学生的作业列表 🔐 |
| GET | `/api/assignments/{id}` | 学生可见题目（不含答案/解析/判题方案）🔐 |
| POST | `/api/assignments/{id}/submit` | 学生提交一次，服务端判分 🔐 |
| POST | `/api/assignments/{id}/retry` | 已提交学生错题重做：按服务端完整快照判分，不返回答案 🔐 |

### 代码 / 图谱 / 系统

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/code/analyze` | AST 分析（公开，不执行代码） |
| POST | `/api/code/style` | PEP8 检查（公开） |
| POST | `/api/code/execute` | 沙箱执行 🔐（需登录） |
| POST | `/api/code/test` | 沙箱 + 测试用例 🔐（需登录） |
| GET | `/api/knowledge/majors` | 可选专业列表（节点 / 关系 / 片段数） |
| GET | `/api/knowledge/graph?major=` | 完整图谱（`major` 缺省 `cs`；支持 ETag / `If-None-Match` 返回 304） |
| GET | `/api/knowledge/search?query=&major=` | 节点搜索（按专业） |
| GET | `/api/knowledge/node/{id}?major=` | 节点详情（按专业） |
| GET | `/api/knowledge/stats?major=` | 图谱统计（按专业） |
| POST | `/api/knowledge/nodes` | 新增节点（teacher）🔐 |
| POST | `/api/knowledge/edges` | 新增关系（teacher）🔐 |
| GET | `/health` | 健康检查 |
| GET | `/api/metrics` | 运行指标：接口耗时 + 检索 p50/p95 与 embed/FTS/重排分阶段耗时（teacher）🔐 |

> 旧版 `/api/bkt/*`、`/api/wrongbook/*`、`/api/teacher/dashboard`、`/api/teacher/students`、`/api/teacher/report` 已移除，避免教师读取学生日常练习。

---

## 判题方案如何工作

1. 出题时，Prompt 要求 LLM 除题目外返回一个 `grading_plan`；
2. 服务端校验/兜底为确定性方案，并随题目快照冻结；
3. 学生提交后，`PlanBasedGrader` 按规则执行：
   - `answer`：选择/判断答案匹配
   - `tests_pass`：沙箱测试用例通过率
   - `no_infinite_loop`：AST 死循环检测
   - `max_loop_depth` / `has_recursion`：结构约束
   - `required_keywords` / `forbidden_keywords`：关键词
   - `pep8`：风格检查
   - `manual`：标记教师复核
4. 加权汇总得分，按 `pass_threshold` 判断是否通过；
5. 判题过程不调用 LLM，不需要任何服务端 Key。

插件接口与扩展方式见 [PLUGIN_DEV.md](PLUGIN_DEV.md)。

---

## 配置说明

`backend/.env` 只保存服务端运行配置（沙箱、数据目录、限流、CORS 来源、签名密钥）。
**模型 Key 不再写入 `.env`。**

| 变量 | 默认值 | 说明 |
|---|---|---|
| `AUTH_SECRET` | 开发默认值 | 生产必须设置 |
| `RATE_LIMIT_PER_MIN` | `60` | 匿名请求每 IP 每分钟上限；已登录请求按 token 独立计数（同一校园网 NAT 下每人各有额度），并叠加 10× 的 IP 总闸防止伪造 token |
| `CHAT_RATE_LIMIT_PER_MIN` | `20` | 每用户（未登录按 IP）每分钟对话请求上限 |
| `TRUST_PROXY_HEADERS` | `false` | 可信反代后开启，用 `X-Forwarded-For` 取真实 IP |
| `CORS_ORIGINS` | 空（任意来源） | 允许的前端来源，逗号分隔；公网部署建议填写实际域名 |
| `SANDBOX_MODE` | `subprocess` | `auto` / `docker` / `subprocess` |
| `SANDBOX_TIMEOUT` | `5` | 沙箱超时 |
| `DATA_DIR` | `./data` | 数据目录 |
| `CHROMA_DIR` | `./data/chroma` | 向量库（每个专业一个 `major_<id>` 集合） |
| `GRAPH_DIR` | `./data/graphs` | 每专业一个图谱文件 `<major>.json` |
| `GRAPH_FILE` | `./data/knowledge_graph.json` | 旧版单文件图谱，仅在 `graphs/cs.json` 不存在时迁移一次 |
| `HF_ENDPOINT` | `https://hf-mirror.com` | 模型下载源；可改为 `https://huggingface.co` |
| `EMBEDDING_CACHE_DIR` | `./data/models` | FastEmbed 模型缓存目录（首次约 91 MB） |
| `BOOKS_DIR` | `./data/books` | 我的书架原始文件、切片与索引 |
| `BOOK_MAX_MB` | `200` | 单本电子书大小上限（MB），上传分块落盘 |
| `BOOK_MAX_CHUNKS` | `20000` | 单本书最大切片数，超出会提示拆分 |
| `BOOK_CHUNK_SIZE` / `BOOK_CHUNK_OVERLAP` | `500` / `80` | 切片目标字数 / 重叠字数 |
| `BOOK_EMBED_BATCH` | `32` | 向量化与入库批大小 |
| `BOOK_OCR_MODE` | `auto` | 扫描版 PDF OCR：`auto` 只识别缺字页 / `off` 关闭 / `force` 全页重识别 |
| `BOOK_OCR_DPI` | `150` | OCR 页面渲染分辨率，越高越清晰也越慢 |
| `BOOK_OCR_MAX_PAGES` | `1000` | 单本 PDF 最多 OCR 页数，超出会提示拆分 |
| `HOST` / `PORT` | `0.0.0.0` / `8080` | 监听地址 |

### Embedding

采用三级回退，保证「有 Key 更好、无 Key 也能跑」：

| 层级 | 模型 | 维度 | 触发条件 | 用途 |
|---|---|---|---|---|
| 1 | 智谱 `embedding-3` | 2048 | 请求携带智谱 Key | Reranker 阶段精细语义重排 |
| 2 | `BAAI/bge-small-zh-v1.5`（FastEmbed / ONNX 本地） | 512 | 默认 | 向量库建库 + 粗召回 |
| 3 | 本地字符 bigram 哈希 | 512 | bge-small 加载失败 | 极端兜底，保证可用 |

- ChromaDB 统一存 **bge-small 512 维**向量，维度稳定，不会因用户 provider 不同而漂移。
- 本地推理使用 **FastEmbed + ONNX Runtime**，无需 torch；常驻内存约 293 MB，模型加载约 0.1 秒（缓存命中后）。
- **小写归一化**：bge 中文词表不含大写字母（`DFS` / `HTTP` / `Python` 会变成 `[UNK]`），服务会对文档和查询统一小写。实测纯同义改写查询 Top-1 从 80.6% 提升到 93.5%，与 sentence-transformers 官方实现逐条一致。
- 首次启动会自动下载 bge 模型（约 91 MB），默认走 `HF_ENDPOINT=https://hf-mirror.com`；断网演示前可先执行 `python scripts/warm_embedding.py` 预热。
- 向量库会写入模型/维度/索引版本元数据；更换模型或归一化策略后自动清空重建，无需手动删除 `data/chroma/`。

### 知识源路由

- 专业知识库与用户书架都实现 `KnowledgeSource` 协议，由 `KnowledgeRouter` 并行检索、去重、按余弦分融合。
- 专业源 ID 为 `major:cs` / `major:math` / `major:physics` / `major:econ`，名称直接使用专业名；书架源（`books`）只提供用户书籍片段。
- 请求只传 `books` 时即进入**替换模式**，不查专业知识库；多专业与 `books` 同时存在即为混合模式；旧客户端的 `builtin` 自动映射到 `major:cs`。
- 新增专业：在 `app/knowledge/majors/` 新建数据模块（`ID/NAME/NODES/EDGES/ALIASES/VECTOR_DOCS`）并在 `majors/__init__.py` 的 `MAJORS` 登记即可；每个专业 50–80 个节点，边、别名、片段的 `chapter` 必须引用存在的节点，已删除的旧节点写入 `OBSOLETE` 由启动种子清理。
- 新增其他知识源（Obsidian/Notion/网页语料等）：实现协议并在 `app/knowledge/registry.py` 注册，无需改 Agent 与前端。
- 用户书籍按 `user_books_<sha1(username)>` 分 collection 存储，`book_id` 元数据过滤；接口层校验 owner。

---

## 数据文件

| 文件 | 说明 |
|---|---|
| `backend/data/users.json` | 用户（PBKDF2 哈希）；原子写 + 文件锁，首次启动创建演示账号 |
| `backend/data/classroom.json` | 班级 / 作业 / 提交；原子写 + `.bak`，单进程 RLock |
| `backend/data/bkt_data.json` | BKT 掌握度与答题历史；原子写 + 文件锁 |
| `backend/data/wrong_book.json` | 错题本；原子写 + 文件锁 |
| `backend/data/graphs/` | 四个专业的图谱：`cs.json`（80 节点 / 89 边）/ `math.json`（78 / 96）/ `physics.json`（74 / 91）/ `econ.json`（77 / 89） |
| `backend/data/knowledge_graph.json` | 旧版单文件图谱，首次启动迁移为 `graphs/cs.json` |
| `backend/data/chroma/` | 专业知识向量库（`major_<id>`，bge-small-zh-v1.5 512 维，共 44 条教材片段）+ 用户书架向量 |
| `backend/data/books/` | 用户上传的原始电子书、切片 JSON 与书架索引 `index.json`（按用户目录隔离） |
| `backend/data/vocab/` | 自定义词书：`<user_key>/index.json` + `<book_id>.json`（上传的 `.json/.csv/.txt` 解析后的词条，按用户目录隔离） |

浏览器本地：

- `cm_profile_v1:<用户名>`：BKT / 错题本 / 历史 / 已合并作业 id；
- `cm_chat_v1:<用户名>`：最近 120 条、约 20 万字符的对话消息；只保存最终 user / assistant 文本，不保存流式 token、工具过程或思考状态；
- `cm_analysis_v1:<用户名>`：只保存**最新一份** AI 学情分析，每次生成覆盖写入；记录数据指纹，用于提示“数据已更新，建议重新生成”；
- `cm_vocab_v1:<用户名>:<词书 id（cet4 / cet6 / user:<自定义词书 id>）>`：四六级背单词进度（每个词的稳定度 / 难度 / 到期时间 / 复习次数 / 遗忘次数 / 对错计数 + 今日新词计数），只存浏览器；
- `cm_vocab_book` / `cm_vocab_quiz`：上次选择的词书与自测题型（本地记忆）；
- `cm_vocab_mistakes_v1:<用户名>`：错词本（单词、释义、错误次数、各错误类型计数、最近错误时间），只存浏览器；
- `cm_llm_config_session` / `cm_llm_config_local`：模型 Key（默认 sessionStorage，勾选记住才 localStorage）。

对话可在输入栏点「清空对话」，分析可在档案分析区点「清除缓存」；「清空本地学情」也会同时清除分析缓存。对话/分析属于本地数据，换设备或清理浏览器数据会丢失。

> 单机 JSON 存储适用于比赛/小规模演示；多 worker 部署需要改用数据库或文件锁。当前请保持单 Uvicorn worker。

---

## 代码规范

| 项 | 约定 |
|---|---|
| 后端风格 | PEP 8，行宽上限 120，配置见 [`backend/setup.cfg`](backend/setup.cfg) |
| 后端检查 | `cd backend && python -m pycodestyle app tests scripts` —— 当前 **0 告警** |
| 工程化约定 | `.gitattributes`（LF）/ `.editorconfig`；`npm run verify` 聚合前端校验；CI 增加检索基准冒烟门禁；性能基准与观测见 [docs/RETRIEVAL.md](docs/RETRIEVAL.md) |
| 类型与注释 | Python 关键函数带类型标注 + 中文 docstring；前端核心模块 TypeScript（源码 `frontend/src`，编译为 ES Modules），其余模块 JSDoc，`jsconfig.json` 开启 `checkJs`，`tsc` 当前 0 错误 |
| 分层结构 | `app/{agents,core,routers,services,plugins}`，路由 / 服务 / 插件职责分离 |
| 提交信息 | 采用 `feat:` / `fix:` / `docs:` / `refactor:` 前缀，附带中文说明 |
| 敏感信息 | `.env` 已加入 `.gitignore`，仓库只保留 `.env.example` 模板 |

---

## 测试

```bash
cd backend
python -m pytest tests -v
```

当前共 **233 个后端用例 + 55 个前端用例 + 8 条 E2E，全部通过**（后端约 20–40 秒，前端约 3 秒，E2E 约 13 秒）。后端全量覆盖率实测 **69%**（CI 阈值 65%）。

覆盖：

- API / 权限 / 教师注册限制 / 个人路由移除
- Agent 对话组装 / 最终回答路径 / 历史窗口
- 班级作业 / 作业重做 / 作业看板
- 判题方案 / 题目变体 / 个人学情分析 Prompt
- AST 分析
- BKT 边界与错题本单次扣分
- 沙箱执行 / 危险模块 / 超时
- Token / PBKDF2
- 限流
- 判题方案确定性判分（选择、编程、死循环、默认方案、公开题隐藏答案）
- 班级作业完整流程（建班 → 加入 → 发布 → 提交一次 → 教师看板 → 答案不泄露）
- 电子书解析（PDF / Word / TXT / Markdown / EPUB 切片与元数据）
- 扫描版 PDF 的 OCR 回退（页级识别与文字合并）
- 书架接口（上传、列表、删除、按用户隔离、owner 校验）
- Embedding（FastEmbed 维度、小写归一化、三级回退、向量库元数据校验）
- 多专业知识库（规模约束、图谱隔离、`major` 参数、跨专业合并检索与去重）
- 引用元数据（`end.citation` 来源覆盖统计）与知识缺口诊断（缺失前置识别、未知概念返回空）
- 出题专业路由（`major` 校验、数学 Prompt、试卷 `concepts`/`majors` 对齐）
- 多模态截图转写（无视觉模型 / 未配置 Key 的友好提示，确保讲解由 Agent 链路完成）
- 视频关键帧转写（未登录拒绝 / 格式校验 / 缺 ffmpeg 提示 / 多帧合并 / 视觉不可用降级）
- 图谱写接口鉴权（游客 401 / 学生 403 / 教师可写，节点与关系分别覆盖）、专业 ID 白名单校验、对话 `majors` 参数端到端传递
- 知识范围弹层「确认范围」按钮接线、提示与关闭行为（Vitest + jsdom）
- 停止生成 / 参考来源 SSE 事件、图谱 ETag 条件请求、知识 API OpenAPI 响应模型
- 全量覆盖率 69%（CI 阈值 65%）、ruff 与 pycodestyle 双静态检查
- 图谱检索与重排序（别名命中、「X的Y」消歧、对比问句多实体召回）
- 内容安全（提示词注入检测与剥离、高风险代码提示）
- 检索强化：Chroma 中文路径规避与 HNSW 失效恢复、读写锁并发、查询向量缓存、HNSW 参数、FTS5 CJK bigram 索引（分词/停用词/AND 组合/删除与过滤）、`/api/metrics` 检索分阶段指标、迁移式学习模式 Prompt（类比/迁移/应试/项目）
- GZip 与 SSE 流式兼容（`text/event-stream` 不压缩，普通 JSON 仍压缩）
- SSE 心跳、断连取消、LLM 瞬时故障重试
- JSON 原子写入与并发文件锁
- 请求 ID、CORS 通配来源约束、按用户对话限流与可信代理 IP
- Playwright E2E：首页机构版演示、图谱学习画布四步闭环、苏格拉底阶梯与教回/迁移学习情境互斥、学生演示账号登录、背单词（加载词库 / 评分推进 / 自测）
- Vite 生产构建与 Lighthouse 基线（性能 / 可访问性 / 最佳实践，告警不阻断）

---

## 已知限制

- 沙箱是**比赛演示级安全**，不是生产级隔离；未配置 `AUTH_SECRET` 时服务端会打印告警（内置开发密钥可被伪造 Token），公网部署前务必设置。
- 代码执行接口（`/api/code/execute`、`/api/code/test`）需要登录后才可用；判题接口 `/api/exam/grade` 为支持游客练习保持开放，但已限制单次用例数（≤20）与单条长度（≤4000 字符），代码仍在沙箱内执行。
- Docker 镜像未内置 docker CLI，`SANDBOX_MODE=auto` 会退化 subprocess；需要强隔离时请另行扩展。
- 个人学情存在浏览器，清理浏览器数据/换设备会丢失；请使用导出/导入。
- 前端基础设施（`core/`）、视图模板（`features/*View.ts`）、原子组件与状态（`components/`、`state/`）已用 TypeScript 编写并编译为 ES Modules；业务模块（`features/*.js`）仍是手写原生 JS，规模再大建议整体迁移到 Vue / React。
- JSON 存储已做原子写入 + 进程内锁，但仍是单进程方案；多实例部署需迁移 SQLite/PostgreSQL。
- HNSW 参数（`M=32 / construction_ef=200 / search_ef=2000`）只对**新创建**的集合生效；已有 `major_*` 与旧书架集合保持原参数（书架可在「重建索引」后套用）。SQLite FTS5 词法索引与 Chroma 各自存储，删除 / 重建时同步维护。
- 书架词法检索只补「稀有 / 精确术语」召回；词法无区分度的常见词查询按阈值跳过 BM25，交给向量 + 重排（避免 10 万级 BM25 全扫描慢查询）。详见 [docs/RETRIEVAL.md](docs/RETRIEVAL.md)。
- cross-encoder 精排（`bge-reranker-v2-m3-int8`）首次使用需下载约 570MB 模型、常驻内存约 800MB；默认只精排原排序前 4 个候选（约 180ms）且同一时刻只跑一个（并发忙时自动跳过）；内存/ CPU 紧张的机器可设 `RERANKER_ENABLED=0` 回退（单请求 ~18ms，16 并发 161 QPS）；`scripts/warm_embedding.py` 可一并预热。
- 容量边界（单进程单 worker）：约 20 万片段以内检索保持 ~20ms 级；单本书上限 20,000 切片，入库受 CPU embedding 限制约 49 切片/s（20k 切片约 7 分钟，后台处理）；多本大书同时入库会与在线查询争抢 CPU；JSON 存储（users / classroom / books 索引）与每用户 Chroma collection 常驻内存的假设适用于班级/小院系规模（几十用户），全校多租户需迁移 SQLite/PostgreSQL + 独立向量服务；200k 以上 HNSW 需提高 search_ef 或分片。
- 查询扩展会额外消耗一次小 LLM 调用（结果按问句缓存 30 分钟）；无 Key / 超时 / 关闭开关时自动回退单路检索，可用 `QUERY_EXPANSION_ENABLED=0` 关闭。
- 四六级词库内置离线 JSON（CET-4 3849 词 / CET-6 5407 词，来自 MIT 许可的 ECDICT，详见 `frontend/vocab/NOTICE.md`）；背诵进度仅存浏览器 localStorage；自定义词书存服务端 `backend/data/vocab/<user_key>/`（需登录，≤2MB、≤20000 词，仅本人可见）。熟词生义为人工精选 66 条（只考确实偏的义项）；错词本与背诵进度只存浏览器本地。书架知识点抽取是统计方法（章节标题 + 高频术语），结果仅供点击参考，不代表经过审校的知识图谱。
- 目前只支持 DeepSeek / 智谱两个 provider 预设；没有本地 Ollama 直连。
- 端侧语义检索使用中文模型 bge-small-zh-v1.5（量化后约 24 MB），实测「红黑树」查询首位即「红黑树」（相似 65%）；首次使用需从镜像下载模型，网络过慢时会在 120 秒后提示超时并自动回退服务端检索。
- 个人练习/作业接口的防滥用仍需根据部署场景继续加强。
- 视频讲解依赖本机 ffmpeg（可选安装），未安装时该入口会提示并引导改用截图；当前只抽 3 张关键帧，适合几分钟的教学片段，长视频（如整节网课）会被截断，只覆盖开头/中段/结尾。

---

## 数据与隐私

本项目按“数据尽量留在浏览器、服务端不保存用户内容”的原则设计，符合参赛作品对用户数据保护的要求。

| 数据 | 存放位置 | 是否上送服务端 | 清除方式 |
|---|---|---|---|
| 模型 API Key | 浏览器 sessionStorage（勾选“记住”才写 localStorage） | 仅随单次请求头转发，不落盘、不写日志 | 设置页「清除配置」或清理浏览器数据 |
| 对话历史、学情分析结果 | 浏览器 localStorage | 否 | 设置页清空 / 浏览器清理 |
| BKT 掌握度、错题本、答题记录 | 浏览器 localStorage | 否（仅以简要学情摘要随单次请求发送，不持久化） | 学情页「导出/清空」 |
| 班级、作业、提交记录 | 服务端 JSON 文件 | 是（教学业务必需） | 教师/管理员删除 |
| 上传的电子书 | 服务端 `data/books/`，按用户隔离 | 是（仅本人可检索） | 书架删除 |
| 自定义词书（背单词） | 服务端 `data/vocab/`，按用户目录隔离，仅本人可读 | 是（上传时） | 背单词页「删除词书」 |
| 代码执行 | 服务端沙箱，执行完即删除临时文件 | 是（仅执行，不留存源码） | 无需清除 |

- 不使用第三方统计、埋点或广告 SDK；前端没有向外部域发起的默认请求。
- 页面内提供「隐私说明」入口，逐条列明上述数据去向，用户可自行核对。
- 若部署到公网，请自行补充 HTTPS、访问日志脱敏与数据留存策略。

---

## AI 辅助编程说明

开发过程中使用了 AI 编程助手（代码补全、单测草稿、文档措辞），但所有提交的代码逻辑均由队员理解并能逐行解释：

- 架构、判题方案冻结、GraphRAG 检索链路、BKT 更新规则等核心设计由队员确定，AI 只参与实现细节与样板代码；
- 每个模块都能指出输入、输出、失败路径与降级行为，见各文件 docstring 与本文档第四、五章；
- 涉及安全边界（沙箱黑名单、密钥处理、内容过滤）的代码经过人工复核，并有对应测试覆盖。

---

## 团队信息

> 院校、指导教师、联系方式等信息请按实际情况补全；成员与分工依据仓库 Git 提交记录整理。

| 项目 | 内容 |
|---|---|
| **队伍名称** | `打饭不被插队` |
| **参赛赛项** | 传智杯 · AI WEB网页开发挑战赛 B组 |
| **所属院校** | `四川师范大学 计算机科学学院` |
| **队长** | 侍家豪（2106594401@qq.com） |
| **队员** | 杨文才 |
| **联系方式** | 2106594401@qq.com |

### 成员分工

| 成员 | 提交量 | 负责模块 |
|---|---|---|
|侍家豪（队长） | 70 次提交，约 +24.5k / −4.7k | **Agent 与检索链路**：多轮工具调度（最多 3 轮）与 SSE 思考可视化、工具失败自恢复、GraphRAG 检索与 Reranker、Embedding 三级回退、知识图谱扩充与图谱交互、BKT 接口与学情曲线；**多模态**：截图转写后接入 Agent + GraphRAG 的融合链路；**前端工程化**：核心模块 TypeScript 迁移（env / SSE / 对话存储 / 知识范围）、ES Modules 拆分 + JSDoc、vendor 本地化、语音提问、响应式适配、图谱-对话联动、练一练与图谱按知识范围联动、渐进式披露按钮；**工程规范**：PEP 8 全量整改、ruff、CI 门禁、README 与技术文档 |
|杨文才 | 5 次提交，+13,193 / −2,571 | **教学业务**：班级作业（建班 / 邀请码 / 作业快照 / 一次提交 / 教师看板 / 人工覆盖）、插件化判题体系（GradingPlan 冻结 + 9 类评分项）、个人学情档案；**知识库扩展**：电子书上传播析（PDF / Word / TXT / Markdown / EPUB）、书架服务、知识源插件化架构；**基础设施**：FastEmbed + ONNX 迁移、整体 UI 重构（theme.css）、前后端联调 |

> 提交次数与代码增删仅反映仓库记录（统计截至 2026-12-10），实际分工按模块划分；合并提交与联调提交可能同时影响前后端，因此统计不等同于工作量。

---

## License

MIT License — 见 [LICENSE](LICENSE)。
