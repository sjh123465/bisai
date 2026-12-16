/**
 * @file 可复用 UI 原子组件（纯函数，返回 HTML 字符串）
 * @module components/cards
 *
 * 只放跨模块复用的最小单元；带业务语义的模板放在 features/*-view.ts。
 */
import { escapeHtml } from './html.js';

export type TagTone = 'accent' | 'warning' | 'danger' | 'success';

/** 标签 chip */
export function tagChip(label: unknown, tone?: TagTone): string {
  const cls = tone ? `tag tag-${tone}` : 'tag';
  return `<span class="${cls}">${escapeHtml(label)}</span>`;
}

/** 空状态卡片（标题 + 说明） */
export function emptyStateCard(title: unknown, sub: unknown): string {
  return (
    `<div class="empty-state"><p class="empty-title">${escapeHtml(title)}</p>` +
    `<p class="empty-sub">${escapeHtml(sub)}</p></div>`
  );
}

/** 提示条 */
export function hintBox(text: unknown): string {
  return `<div class="hint-box">${escapeHtml(text)}</div>`;
}

/** 分数条：percent 自动裁剪到 0–100 */
export function scoreBar(percent: number, tone: '' | 'is-low' | 'is-mid' | 'is-high' = ''): string {
  const pct = Math.max(0, Math.min(100, Math.round(Number(percent) || 0)));
  return `<div class="score-track"><span class="${tone}" style="width:${pct}%"></span></div>`;
}

/** 加载中占位（居中 spinner + 说明） */
export function loadingBlock(text: unknown): string {
  return (
    `<div class="text-center py-8 text-slate-400"><div class="graph-spinner mx-auto"></div>` +
    `<p class="mt-3 text-xs">${escapeHtml(text)}</p></div>`
  );
}

/** 错误块：`前缀：明细`，明细已转义 */
export function errorBlock(prefix: unknown, detail?: unknown): string {
  return `<div class="msg-err">${escapeHtml(prefix)}${detail === undefined || detail === '' ? '' : `：${escapeHtml(detail)}`}</div>`;
}

/** 弱化的一段说明文字 */
export function mutedLine(text: unknown, cls = 'text-xs text-slate-500'): string {
  return `<p class="${cls}">${escapeHtml(text)}</p>`;
}
