# 竞赛要求对照与自查

> 适用赛项：传智杯 · AI WEB 网页开发挑战赛 B 组
> 依据：赛题《评分维度》《AI 技术深度 / 创新性 / 前端工程质量 / 实用性 / 用户体验 / 社会价值与商业潜力 评分标准》《技术栈要求》《特别说明》（团队截图留档，2026-12）。
> 性质：**团队自查，不是官方评分**。状态口径：✅ 已实现且有可核对证据 · 🟡 部分符合 · ⚪ 未采用（说明原因）。
> 自查日期：2026-12-26。复跑命令与评测口径见 [README](../README.md) 与 [docs/eval-report.md](eval-report.md)。

## 0. 结论速览

- 六个评分维度都已经有实际落点，其中权重最高的 **AI 技术深度（35%）** 与 **创新性（25%）** 是项目重心，证据最完整。
- 与赛题推荐项的差距主要集中在**前端技术栈形态**：前端是「原生 ES Modules + 可选 Vite 构建」而不是 React / Next.js / Vue 等推荐框架；未采用 Vercel AI SDK、LangChain.js、Zustand、Storybook 等推荐库/工具。赛题原文写明「**技术选型不做强制限定**」，这些属于鼓励项而非硬性要求。
- 「特别说明」中的端侧 AI（Transformers.js + ONNX Runtime Web）、BYO Key 控费、AI 辅助编程声明、隐私合规均已落实；WebGPU 未启用（以 WASM 兼容为先）。
- 建议答辩时按权重讲：先讲 AI 深度与创新性（合计 60%），再讲实用性/商业（合计 20%），前端工程用「性能 97–98 + TS 核心层 + 测试」补齐，并主动说明零构建取舍。

| 评分维度 | 权重 | 自查 | 一句话依据 |
| --- | --- | --- | --- |
| AI 技术深度 | 35% | ✅ 高度符合 | LLM 双 provider + 5 工具 Agent + GraphRAG（Recall@5 98.8%）+ 多模态 + 安全 + MCP，六项考察点全覆盖 |
| 创新性 | 25% | ✅ 高度符合 | 判题方案冻结（判分不调模型）、BKT + 图谱缺口诊断、苏格拉底/教回模式、图谱学习画布 |
| 前端工程质量 | 10% | 🟡 基本符合 | 核心/组件/视图/状态层 TS、ESLint/Prettier、55 单测 + 8 E2E、Lighthouse 97–98；但未用推荐前端框架，业务模块仍为手写 JS |
| 实用性 | 10% | ✅ 高度符合 | 真实课堂闭环（教师统一作业 + 学生本地练习），有演示数据与可复现评测 |
| 用户体验 | 10% | ✅ 高度符合 | 深浅主题、响应式、流式输出、思考步骤条、断流重试、停止生成 |
| 社会价值与商业潜力 | 10% | ✅ 高度符合 | MIT 开源、本地优先隐私、教师减负；`docs/BUSINESS.md` 有完整假设与验证清单 |

## 1. 「特别说明」逐条对照

| 赛题要求 | 现状 | 状态 |
| --- | --- | --- |
| 以前端 Web 应用为主要呈现形态，后端只作 AI 能力接入层，不作为重点考察对象 | 产品入口是单页前端 `frontend/index.html`（对话 / 练一练 / 背单词 / 图谱 / 学情五个工作区 + 弹层），PWA 可离线加载；所有用户可见功能都在前端呈现，后端只通过 `/api/*` 提供能力 | 🟡 基本符合：所有交互在前端，但后端除 LLM 网关外还承担 GraphRAG、判分、沙箱，答辩时按「AI 能力接入层」口径讲清 |
| 鼓励利用现代前端框架全栈能力（Next.js API Routes、Nuxt Server Routes）简化后端逻辑 | 未采用 Next/Nuxt 一体化；采用「静态前端 + FastAPI」，零构建、免 Node 运行，`npm run build:prod` 为可选生产构建 | ⚪ 未采用（有取舍理由：断网单机演示、Python 侧的 GraphRAG / 沙箱 / 向量推理） |
| 允许 AI 辅助编程，但选手须能清晰解释所有代码逻辑 | README 有「AI 辅助编程说明」：核心设计由队员确定，安全边界人工复核并有测试覆盖；各模块带 docstring 与失败路径说明 | ✅ |
| 商用 AI API 自费、合理规划用量、鼓励免费额度 | BYO Key：Key 只存浏览器，随请求头转发，服务端不落盘、不写日志；预设 DeepSeek `deepseek-chat` 与智谱 `glm-4-flash`（轻量档，可用平台免费额度），视觉 `glm-4v-flash`；不配 Key 也能用检索、判题、本地练习 | ✅ |
| 鼓励浏览器端 AI 推理（Transformers.js、WebGPU） | 图谱页「端侧语义检索」：Transformers.js + ONNX Runtime Web(WASM) + bge-small-zh-v1.5（约 24 MB，节点向量缓存 IndexedDB），首次下载后离线可用；失败/120 秒超时自动回退服务端检索 | ✅（Transformers.js / ONNX Runtime Web）· 🟡（WebGPU 未启用） |
| 涉及用户数据须合规与隐私保护 | README「数据与隐私」表；Key 不落盘、对话/练习在浏览器 localStorage、无第三方埋点；页面内置隐私说明；教师只能读班级作业数据 | ✅ |

## 2. 评分维度逐项对照

### 2.1 AI 技术深度（35%）

| 考察点 | 权重 | 自查 | 现状与证据 | 仍可加强 |
| --- | --- | --- | --- | --- |
| 大模型集成质量 | 8% | ✅ | `app/core/llm_config.py` 两家预设（DeepSeek `deepseek-chat`；智谱 `glm-4-flash`，视觉 `glm-4v-flash`），请求级 Key 不落盘；`services/llm_service.py` 对 429/5xx 指数退避重试；`agents/agent_service.py` 系统提示词 + 直接讲解 / 苏格拉底（1–4 级提示阶梯）/ 教回三种教学 Prompt；出题生成 `grading_plan` 契约并校验兜底，输出稳定可控；SSE 流式 + 思考阶段旁路事件；`scripts/eval_answer_quality.py` 32 题回答质量评测（含 3 条安全题） | 可补 OpenAI / Gemini 等其他 provider 预设 |
| Agent/工作流设计 | 8% | ✅ | 自研工具循环 `agents/agent_service.py`（`MAX_TOOL_ROUNDS = 3`）：`search_knowledge` / `analyze_code_ast` / `execute_code` / `get_learning_path` / `generate_practice_questions`；规划 → 调工具 → 再决策；工具失败重试 1 次仍失败则降级为 LLM 直接回答并明确提示；SSE 实时展示思考阶段 | 未做显式 DAG 编排，Agent 以 Function Calling 循环实现（可解释、可测） |
| RAG 技术应用 | 6% | ✅ | `services/graphrag_service.py`：图谱节点/邻居扩展 + Chroma 向量（bge-small-zh-v1.5，512 维）+ 词法/图谱加权重排 + 本地 **cross-encoder 精排**（bge-reranker-v2-m3-int8，可关闭）；带用户 Key 时 **查询扩展**（小 LLM 改写 2–3 条检索式，RRF 融合）与 embedding-3 重排；书架 **SQLite FTS5 词法召回**；四专业知识库 + 用户书架（PDF/Word/TXT/MD/EPUB，扫描版 OCR）；84 题人工标注评测 Recall@5 **98.8%** / MRR **0.925**，消融：纯向量 **38.1%** → 图谱扩展 **98.8%**；10 万片段基准 p50 15.8ms / ANN Recall@10 0.945 | 评测集 84 条 Top-5 已接近饱和；有 Key 的 embedding-3 / 查询扩展未纳入本地评测（`docs/eval-report.md` 已如实说明） |
| 多模态能力 | 5% | ✅ | 文本：对话 / 公式渲染；图像：截图经智谱 `glm-4v-flash` 转写（OCR / 代码 / 公式）后进入同一条 Agent + GraphRAG 链路；视频：≤60 MB 上传，服务端 ffmpeg 抽 3 张关键帧逐帧转写（原视频不出本机）；语音：Web Speech API 语音提问 + `speechSynthesis` 朗读回答（浏览器原生，不上传文本） | 无图像生成；视频仅 3 帧（适合短片）；无 MediaPipe 实时视觉 |
| AI 安全与可控性 | 4% | ✅ | `app/core/safety.py`：输入侧 5 类提示词注入检测与剥离，输出侧 8 类高风险代码提示；`services/sandbox_service.py` subprocess 沙箱（危险模块黑名单、超时、长度/输出截断、POSIX rlimit、`-s -P -B`、独立临时 cwd、root 降权）；Embedding 三级回退、工具失败降级、无 Key 友好提示；引用越界/编造契约测试；判题方案冻结保证可复现；接口限流 | 规则级检测（非模型审核）；安全测试可继续扩充 |
| MCP/工具集成 | 4% | ✅ | Function Calling（5 工具）之外，另有 stdio MCP Server（`app/mcp/server.py`，协议 `2024-11-05`，`initialize` / `tools/list` / `tools/call`），暴露 `search_knowledge` / `search_external` / `analyze_code_ast` / `execute_code` / `get_learning_path`；`search_external` 查维基百科，超时/断网回退本地公开文档镜像（15 条，随仓库分发） | MCP 未暴露全部 Agent 工具（缺出题工具）；未做远程传输 |

### 2.2 创新性（25%）

| 考察点 | 权重 | 自查 | 现状与证据 | 仍可加强 |
| --- | --- | --- | --- | --- |
| 选题创新 | 10% | ✅ | 定位「图谱驱动的可解释自适应学习」：**判分可复现**（LLM 出题时冻结 `grading_plan`，之后判分不调模型）、**结论可回溯**（BKT + 图谱前置缺口诊断）、**出处可核对**（GraphRAG 引用覆盖）；区别于通用聊天助手与题库 | 需要真实教学试点数据补强「有效性」叙事 |
| 技术方案创新 | 8% | ✅ | 判题方案冻结的确定性判分（`plugins/graders/plan_based.py`，9 类评分项）；BKT 四参数模型 + 图谱缺口诊断；GraphRAG 消融 38.1% → 98.8%；端侧语义检索 + 自动回退；多知识源 `KnowledgeSource` 协议；BKT 机制仿真 | 评测规模仍小；可增加多跳/长问句评测 |
| 交互模式创新 | 7% | ✅ | 苏格拉底引导 + 1–4 级提示阶梯 + 教回模式（学生讲、AI 指漏洞，互斥切换）；图谱学习画布四步闭环（微讲解 → 练一题 → 缺口与补练）；图谱↔对话联动；思考步骤条、停止生成、断流重试；截图/视频/语音入口 | — |

### 2.3 前端工程质量（10%）

| 考察点 | 权重 | 自查 | 现状与证据 | 仍可加强 |
| --- | --- | --- | --- | --- |
| 前端代码质量 | 4% | 🟡 | `frontend/src/` 下 12 个 TS 文件（核心 env / SSE / 对话存储 / 知识范围 / 间隔复习 / 背单词 SRS、组件、三个视图模板、状态 store）严格模式编译；其余手写 JS 模块带 JSDoc，`jsconfig.json` 开 `checkJs`，`tsc` 0 错误；ESLint 0 error + Prettier；55 个 Vitest 单测 + 8 条 Playwright E2E + 233 个后端 pytest；统一转义实现 `src/components/html.ts` | 业务模块（`features/*.js`：exam / graph / classroom / profile / books 等）仍是手写 JS，未全量 TS 化 |
| 组件化与架构设计 | 3% | 🟡 | `src/components/`（`html.ts` 转义 + `cards.ts` 原子组件）、`src/features/*View.ts` 纯函数模板（数据进、HTML 出）、`src/state/store.ts` 类型化 store、`core/` 基础设施（sse / chatStore / localStore / idb / knowledgeScope）、`components/ui.js`（toast / 模态 / 骨架屏）；状态：localStorage + IndexedDB + SSE | 未用框架组件模型；未用 Zustand / TanStack Query；无 Storybook |
| 前端性能优化 | 3% | ✅ | Tailwind 预编译为 12 KB 静态 CSS（替代 398 KB 运行时）；KaTeX / highlight.js / ECharts 按需加载；Vite 生产构建压缩 + 分包（local-ai）；vendor 本地化；Service Worker（vendor cache-first，HTML/JS network-first）；ETag / no-cache；`<link rel="preload">`；README 记录 Lighthouse 性能 97（源码直出）/ 98（生产构建），可访问性 95、最佳实践 96–100、SEO 90 | Lighthouse CI 阈值偏低且仅告警（`lighthouserc.cjs`） |

### 2.4 实用性（10%）

| 考察点 | 权重 | 自查 | 现状与证据 | 仍可加强 |
| --- | --- | --- | --- | --- |
| 场景真实性 | 5% | ✅ | 面向高校/职业院校编程与数学基础课：教师建班 → 邀请码 → 统一作业 → 看板 → 缺口定向布置；学生本地练习 / BKT / 错题本 / 个人学情档案；`scripts/seed_demo.py` 演示数据、演示账号、`docs/DEMO.md` 5 分钟演示脚本 | 需真实试点校数据 |
| 解决方案有效性 | 5% | ✅ | 判题不调 Key 也能批改；检索评测 + 消融、回答质量评测、引用抽检脚本、BKT 机制仿真；`docs/eval-report.md` 如实列出局限与真实教学试点方案 | 仿真不能替代真实前后测（报告已声明） |

### 2.5 用户体验（10%）

| 考察点 | 权重 | 自查 | 现状与证据 | 仍可加强 |
| --- | --- | --- | --- | --- |
| UI 设计与视觉表现 | 4% | ✅ | `frontend/css/theme.css` 设计系统（「纸上书房」主题）；深色/浅色主题记忆 + 跟随系统；响应式（`docs/screenshots/` 含手机/平板/桌面截图）；弹层 `role="dialog"`、焦点圈定与 Esc 关闭；SVG 图标符号复用 | — |
| 前端交互体验 | 3% | ✅ | Tab 即时切换 + 懒加载；CSS 入场/过渡动画（`msgIn` / `panelIn` / `modalIn` / `skeleton-shimmer`）；toast 操作反馈；骨架屏与加载态；空状态 / 错误块组件 | Tab 切换未同步 URL hash，刷新/分享不能定位到具体工作区 |
| AI 交互体验 | 3% | ✅ | SSE 流式增量渲染；思考步骤条（`core/status.js`）；15 秒心跳防断流；断流「重试本次回答」；停止生成并保留已生成内容；耗时展示；参考来源折叠与「引用 N 处 / 未标注来源」提示；`errorBlock` 错误边界；缺口诊断一键补练 | — |

### 2.6 社会价值与商业潜力（10%）

| 考察点 | 权重 | 自查 | 现状与证据 | 仍可加强 |
| --- | --- | --- | --- | --- |
| 社会价值 | 5% | ✅ | MIT 开源 + 单机/断网可用；BYO Key 降低学校 AI 预算门槛；本地优先隐私（数据留在浏览器）；教师减负而非替代；可解释可审计。见 [docs/BUSINESS.md](BUSINESS.md) §6 | 需试点校验证实际节省工时 |
| 商业潜力 | 5% | ✅ | 双轨（社区版 / 机构版）、定价假设、成本结构（BYO Key + 本地推理 + 浏览器存储）、单位经济敏感性、ROI 框架、落地路径、竞品矩阵、风险与验证清单（全部标注为假设）。见 [docs/BUSINESS.md](BUSINESS.md) | 定价与转化仍是待验证假设（文档已声明） |

## 3. 推荐技术栈对照

### 3.1 前端框架（核心技术栈）

| 推荐项 | 本项目 | 状态 |
| --- | --- | --- |
| React + Next.js 14+（推荐首选） | 未采用 | ⚪ |
| Vue 3 + Nuxt 3 | 未采用 | ⚪ |
| Svelte 5 + SvelteKit | 未采用 | ⚪ |
| React + Vite | 未采用（Vite 仅用于可选生产构建） | ⚪ |
| Astro | 未采用 | ⚪ |
| **实际选型** | 原生 ES Modules（零构建，浏览器直接加载）+ 核心层 TypeScript + 可选 Vite 生产构建 | 说明：断网单机可运行、免 Node 运行时；代价是不在推荐框架列表中 |

### 3.2 UI 与样式方案

| 推荐项 | 本项目 | 状态 |
| --- | --- | --- |
| Tailwind CSS（强烈推荐） | `tailwind.config.cjs` 预编译为 `css/tailwind.build.css` | ✅ |
| shadcn/ui | 未采用；自研 `theme.css` 设计系统 + 原子组件 | ⚪ |
| Ant Design / Element Plus | 未采用 | ⚪ |
| Framer Motion / GSAP | 未采用；原生 CSS 动画 | ⚪ |
| Three.js / React Three Fiber | 未采用；图谱用自研 SVG 力导向 + ECharts 按需加载 | ⚪ |

### 3.3 前端 AI 交互集成

| 推荐项 | 本项目 | 状态 |
| --- | --- | --- |
| Vercel AI SDK（推荐首选） | 未采用；自研 SSE 解析 `core/sse.js` 对接 FastAPI SSE（流式正文 / 思考阶段 / 来源 / 心跳） | ⚪ |
| LangChain.js | 未采用；Agent 循环在服务端 Python 实现 | ⚪ |
| Transformers.js | 端侧语义检索（`core/localAi.js`） | ✅ |
| WebGPU / ONNX Runtime Web | ONNX Runtime Web（WASM SIMD） | 🟡 WebGPU 未启用 |
| Web Speech API | 语音提问 + 朗读回答 | ✅ |
| MediaPipe | 未采用 | ⚪ |

### 3.4 AI 模型接入

| 类型 | 推荐选项 | 本项目 |
| --- | --- | --- |
| 大语言模型 | OpenAI / Anthropic Claude / Google Gemini / 智谱 AI / DeepSeek | ✅ DeepSeek API（`deepseek-chat`）、智谱 AI API（`glm-4-flash`） |
| 多模态模型 | GPT-4o / Gemini Pro Vision / 通义千问 VL | ✅ 智谱 `glm-4v-flash`（截图与视频关键帧转写） |
| 图像生成 | DALL-E 3 / Stability AI API | ⚪ 未涉及该场景 |
| 语音模型 | Whisper API / TTS API | ⚪ 使用浏览器原生 Web Speech API（离线、免费），未接云端语音模型 |

### 3.5 状态管理与数据层

| 推荐项 | 本项目 | 状态 |
| --- | --- | --- |
| Zustand / Jotai / Pinia | 自研类型化 store（`src/state/store.ts`）+ 模块级状态 | ⚪ |
| TanStack Query | 未采用；自研 fetch 封装与本地缓存 | ⚪ |
| IndexedDB / LocalStorage | 两者都用（学情/对话/设置 + 端侧向量缓存） | ✅ |
| WebSocket / SSE | SSE（流式对话、思考阶段、心跳） | ✅ |

### 3.6 开发工具推荐

| 工具类型 | 推荐 | 本项目 |
| --- | --- | --- |
| AI 辅助编程 | Cursor / Copilot / Windsurf | ✅ 使用过；README 有「AI 辅助编程说明」 |
| UI 原型设计 | Figma / v0.dev | ⚪ 未记录 |
| 组件开发 | Storybook | ⚪ 未采用 |
| 版本控制 | Git + GitHub / Gitee | ✅ Git + GitHub + GitHub Actions CI |
| 包管理器 | pnpm（推荐）/ npm / yarn | ✅ npm（`package-lock.json`） |
| 代码规范 | ESLint + Prettier + TypeScript | ✅ ESLint / Prettier / TypeScript（核心层全量 + 其余 checkJs） |

## 4. 差距与补强优先级

| 优先级 | 差距 | 影响维度 | 建议动作 | 成本 |
| --- | --- | --- | --- | --- |
| P0 | 前端未采用推荐框架（原生 ES Modules） | 前端工程 10% · 整体观感 | 答辩先讲取舍（零构建离线演示、Lighthouse 97–98、TS 核心层），再视时间决定是否迁移壳层 | 说明：低；迁移：高 |
| P0 | 未采用 Vercel AI SDK / LangChain.js | AI 深度（推荐项）· 前端工程 | 说明自研 SSE 已实现流式、思考阶段、来源与心跳；如需可加一层 AI SDK 适配 | 低 / 高 |
| P1 | Tab 切换未同步 URL；刷新/分享不可定位 | 用户体验（路由切换） | `switchTab` 同步 `location.hash` + 监听 `hashchange` | 低 |
| P1 | 业务模块仍是手写 JS（`features/*.js`） | 前端代码质量 | 逐步迁移到 `frontend/src/` 的 TS | 中 |
| P1 | WebGPU 未启用 | AI 深度（端侧） | 检测 `navigator.gpu` 后尝试 WebGPU，失败回退 WASM（需补 vendor 运行时） | 中 |
| P1 | 无 Storybook / 组件目录文档 | 前端工程质量（工具推荐） | 至少维护组件清单，或引入最小 Storybook | 低 / 中 |
| P2 | 无图像生成、无云端语音模型、无 MediaPipe | 多模态（可选扩展） | 按演示需要增加，非当前短板 | 中 |
| P2 | 检索评测 84 条且 Top-5 饱和 | AI 深度（RAG 证据） | 增补多跳/长问句评测集 | 中 |

## 5. 复跑与验证

```bash
# 后端
cd backend
python -m ruff check app tests scripts
python -m pycodestyle app tests
python -m pytest tests -q                 # 202 passed
python scripts/eval_retrieval.py          # Recall@5 / MRR
python scripts/eval_ablation.py           # 消融：纯向量 → 图谱扩展

# 前端（仅开发时需要 Node.js）
npm run lint && npm run typecheck && npm run format:check
npm run test:unit                         # 55 个 Vitest
npm run build:prod                        # Vite 生产构建（可选）
npm run test:e2e                          # 8 条 Playwright
npm run test:lighthouse                   # Lighthouse 基线（告警）
```

> 本文件只做要求对照，不预测官方分数；对效果数据的引用均以 `docs/eval-report.md` 的标注与限制为准。
