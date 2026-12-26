/**
 * @file 间隔复习：读取本地 BKT 学情 → reviewPlan 纯函数计算 → 渲染「今日复习」列表
 * @module features/review
 *
 * 数据全部来自浏览器 localStorage（localStore），不新增服务端接口：
 * 每次答题后 localStore 会广播 cm-profile-updated，本模块自动重算到期清单。
 */
import { buildReviewPlan, dueLabel } from '../core/reviewPlan.js';
import { loadProfile } from '../core/localStore.js';
import { escapeHtml, jsStr } from '../core/render.js';
import { quickExam } from './exam.js';

function _reviewItemHtml(item, due) {
  const mastery = Math.round(item.mastery * 100);
  const meta = due
    ? `掌握度 ${mastery}% · ${dueLabel(item)} · 间隔 ${item.interval_days} 天`
    : `掌握度 ${mastery}% · ${dueLabel(item)}`;
  return `<div class="review-item">
    <div class="review-item-main">
      <span class="review-item-name">${escapeHtml(item.name || item.concept_id)}</span>
      <span class="review-item-meta${due ? ' review-overdue' : ''}">${escapeHtml(meta)}</span>
    </div>
    <button type="button" class="btn btn-ghost btn-xs" onclick="reviewConceptFromPlan(${jsStr(item.name || item.concept_id)})">${due ? '复习' : '提前练'}</button>
  </div>`;
}

function refreshReviewPlan() {
  const box = document.getElementById('review-plan-list');
  if (!box) return;
  let plan;
  try {
    plan = buildReviewPlan(loadProfile(), Date.now(), 6);
  } catch (e) {
    box.innerHTML = '<p class="text-xs text-slate-500">复习计划生成失败</p>';
    return;
  }
  const due = plan.due || [];
  const upcoming = plan.upcoming || [];
  if (!due.length && !upcoming.length) {
    box.innerHTML = '<p class="text-xs text-slate-500">还没有练习记录 · 先去练一练，答题后会自动生成间隔复习计划。</p>';
    return;
  }
  const parts = [];
  if (due.length) {
    parts.push(due.map(it => _reviewItemHtml(it, true)).join(''));
  } else {
    parts.push('<p class="text-xs text-slate-500 mb-2">今日复习已完成 ✓</p>');
    if (upcoming.length) parts.push(upcoming.map(it => _reviewItemHtml(it, false)).join(''));
  }
  let note = '';
  if (due.length) {
    note = `今日到期 ${due.length} 个 · 已跟踪 ${plan.tracked} 个知识点`;
  } else if (upcoming.length) {
    note = `接下来：${upcoming.slice(0, 2).map(it => `${it.name}（${dueLabel(it)}）`).join('、')}`;
  }
  box.innerHTML = parts.join('') + (note ? `<p class="review-plan-note">${escapeHtml(note)}</p>` : '');
}

/** 从复习清单点击「复习」：切到练一练并按该知识点直接出题 */
function reviewConceptFromPlan(conceptName) {
  window.switchTab?.('practice');
  quickExam(conceptName, '任意题型');
}

Object.assign(window, { refreshReviewPlan, reviewConceptFromPlan });
window.addEventListener('cm-profile-updated', () => refreshReviewPlan());
window.addEventListener('cm:scope-changed', () => refreshReviewPlan());
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => refreshReviewPlan());
} else {
  refreshReviewPlan();
}

export { refreshReviewPlan, reviewConceptFromPlan };
