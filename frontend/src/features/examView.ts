/**
 * @file 练一练视图模板（纯函数：数据进、HTML 出，不碰 DOM）
 * @module features/examView
 *
 * 抽出来的目的：
 * - 模板不再散落在 800 行的 exam.js 里，可单独做单测（转义、空数据、边界）；
 * - 所有插值统一走 escapeHtml / jsStr，避免新增字段时漏转义。
 */
import { escapeHtml, jsStr } from '../components/html.js';

export interface BeginnerCard {
  /** 卡片标题（同时也作为出题入参，除非另外给了 start） */
  key: string;
  sub: string;
  difficulty: string;
  /** 出题入参：动态知识点用节点 id，精选路径用知识点名称 */
  start?: string;
}

export interface PopularChip {
  key: string;
  type: string;
  tag: string;
  /** 出题入参：动态知识点用节点 id，精选路径用知识点名称 */
  start?: string;
}

export interface TestCaseView {
  input?: unknown;
  expected?: unknown;
}

export interface RetryItemView {
  concept_id?: string;
  wrong_time?: string;
  question?: { question?: string } | null;
}

export interface ObjectiveResultView {
  isCorrect: boolean;
  conceptId?: string;
  /** 已经过 mdSafe 消毒的解析 HTML */
  explanationHtml: string;
}

export interface GradeReviewView {
  correctness?: string;
  correctness_score?: number;
  style_score?: number | string | null;
  complexity_analysis?: string;
  bugs?: unknown[];
  suggestions?: unknown[];
  encouragement?: string;
}

export interface SandboxTrackView {
  total?: number;
  passed?: number;
  runtime_ms?: number | string;
}

export interface GradeResultView {
  review: GradeReviewView;
  sandbox: SandboxTrackView;
  /** 已经过 mdSafe 消毒的 AST 说明 HTML，空串表示不展示 */
  astHtml: string;
  conceptId?: string;
}

/** 入门路径卡片 */
export function beginnerGridHtml(cards: BeginnerCard[]): string {
  return cards
    .map(
      (c, i) => `
      <button onclick="startBeginner(${jsStr(c.start ?? c.key)},${jsStr(c.difficulty)})" class="beginner-item">
        <div class="bi-title">0${i + 1} · ${escapeHtml(c.key)}</div>
        <div class="bi-sub">${escapeHtml(c.sub)}</div>
      </button>`,
    )
    .join('');
}

/** 热门知识点快捷按钮 */
export function popularChipsHtml(chips: PopularChip[]): string {
  return chips
    .map(
      (c) =>
        `<button onclick="quickExam(${jsStr(c.start ?? c.key)},${jsStr(c.type)})" class="btn btn-ghost btn-xs">` +
        `${escapeHtml(c.key)} · ${escapeHtml(c.tag)}</button>`,
    )
    .join('');
}

/** 编程题测试用例预览（最多 3 条） */
export function testCasesHtml(cases: TestCaseView[]): string {
  const rows = cases
    .slice(0, 3)
    .map(
      (c) =>
        `输入 \`${escapeHtml(String(c.input ?? '').replace(/\n/g, ' '))}\` → 期望 \`${escapeHtml(String(c.expected ?? ''))}\``,
    )
    .join('<br>');
  return `测试用例（${cases.length} 组）<br>${rows}`;
}

/** 错题重练列表 */
export function retryListHtml(items: RetryItemView[]): string {
  const rows = items
    .map(
      (item, i) => `
          <div class="row-item cursor-pointer" style="align-items:flex-start;flex-direction:column;gap:4px" onclick='pickRetry(${i})'>
            <div class="flex justify-between items-center w-full">
              <span class="text-sm font-medium text-slate-200">${escapeHtml(item.concept_id || '')}</span>
              <span class="text-[10px] text-slate-500">${escapeHtml((item.wrong_time || '').slice(0, 16))}</span>
            </div>
            <div class="text-xs text-slate-400 line-clamp-2">${escapeHtml((item.question && item.question.question) || '（无题干）')}</div>
          </div>
        `,
    )
    .join('');
  return `<div class="text-xs text-slate-400 mb-2">共 ${items.length} 道错题（按知识点去重），点击重做：</div>${rows}`;
}

/** 客观题（选择 / 判断）判分结果卡片 */
export function objectiveResultHtml(view: ObjectiveResultView): string {
  const tone = view.isCorrect ? 'is-correct' : 'is-wrong';
  const gapButton =
    !view.isCorrect && view.conceptId
      ? `<button onclick="focusGraphNode(${jsStr(view.conceptId)})" class="btn btn-ghost btn-sm">查看知识缺口</button>`
      : '';
  return `
      <div class="result-card ${tone}">
        <div class="result-head">
          <span class="result-verdict ${tone}">${view.isCorrect ? '回答正确' : '回答错误'}</span>
          <span class="tag ${view.isCorrect ? 'tag-success' : 'tag-danger'}">${view.isCorrect ? '通过' : '不通过'}</span>
        </div>
        <div class="result-body prose-cm-result">${view.explanationHtml}</div>
        <div class="result-actions">
          <button onclick="generateQuestion()" class="btn btn-primary btn-sm">再来一道</button>
          <button onclick="askAiDetailed()" class="btn btn-ghost btn-sm">问 AI 详解</button>
          ${gapButton}
        </div>
      </div>`;
}

/** 编程题判分结果卡片（沙箱轨 + AST 轨 + 规则问题） */
export function gradeResultHtml(view: GradeResultView): string {
  const review = view.review || {};
  const sandbox = view.sandbox || {};
  const score = Number(review.correctness_score) || 0;
  const isPass = score >= 60;
  const tone = isPass ? 'is-correct' : 'is-wrong';
  const bugs = Array.isArray(review.bugs) ? review.bugs : [];
  const suggestions = Array.isArray(review.suggestions) ? review.suggestions : [];
  const sandboxLine = sandbox.total
    ? `<div class="result-body">沙箱 · 通过 <b class="text-emerald-300">${Number(sandbox.passed) || 0}</b> / ` +
      `${Number(sandbox.total) || 0} <span class="text-slate-500">· 用时 ` +
      `${escapeHtml(String(sandbox.runtime_ms ?? '-'))}ms</span></div>`
    : '';
  const astLine = view.astHtml ? `<div class="result-body border-l-2 border-slate-600 pl-2">${view.astHtml}</div>` : '';
  const complexityLine = review.complexity_analysis
    ? `<div class="result-body"><span class="eyebrow">复杂度</span><div class="mt-1">${escapeHtml(review.complexity_analysis)}</div></div>`
    : '';
  const bugList = bugs.length
    ? `<div class="result-body"><span class="eyebrow">问题</span><ul class="list-disc ml-5 mt-1 space-y-1">` +
      `${bugs.map((b) => `<li>${escapeHtml(String(b))}</li>`).join('')}</ul></div>`
    : '';
  const suggestionList = suggestions.length
    ? `<div class="result-body"><span class="eyebrow">建议</span><ul class="list-disc ml-5 mt-1 space-y-1">` +
      `${suggestions.map((s) => `<li>${escapeHtml(String(s))}</li>`).join('')}</ul></div>`
    : '';
  const encouragement = review.encouragement
    ? `<div class="result-body italic border-t border-slate-700/30 pt-2 text-amber-300">${escapeHtml(review.encouragement)}</div>`
    : '';
  const gapButton =
    !isPass && view.conceptId
      ? `<button onclick="focusGraphNode(${jsStr(view.conceptId)})" class="btn btn-ghost btn-sm">查看知识缺口</button>`
      : '';
  return `
      <div class="result-card ${tone} space-y-3">
        <div class="result-head flex-wrap">
          <span class="result-verdict ${tone}">${escapeHtml(review.correctness || '判定中')}</span>
          <span class="tag tag-accent">正确性 ${score}/100</span>
          <span class="tag">规范 ${escapeHtml(String(review.style_score ?? '-'))}/100</span>
        </div>
        ${sandboxLine}
        ${astLine}
        ${complexityLine}
        ${bugList}
        ${suggestionList}
        ${encouragement}
        <div class="result-actions">
          <button onclick="generateQuestion()" class="btn btn-primary btn-sm">再来一道</button>
          <button onclick="askAiDetailed()" class="btn btn-ghost btn-sm">问 AI 改进</button>
          ${gapButton}
        </div>
      </div>`;
}
