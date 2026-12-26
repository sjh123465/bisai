/**
 * @file 间隔复习计划（BKT 掌握度 + 遗忘间隔）
 * @module core/reviewPlan
 *
 * 纯函数：输入本地学情档案（localStore 的 loadProfile 结构）与当前时间，输出「今日到期」与「后续安排」。
 *
 * 排程规则（简化 SM-2 / Leitner）：
 * - 每个知识点以最近一次答题时间作为「上次复习」；
 * - 间隔天数由 BKT 掌握度决定：<0.4 → 12 小时；0.4–0.6 → 1 天；0.6–0.75 → 3 天；
 *   0.75–0.85 → 7 天；≥0.85 → 14 天；
 * - 最近连续答对 ≥3 次至少按 7 天排，≥5 次至少按 14 天排（封顶 30 天）；
 * - 到期时间 = 上次复习 + 间隔；逾期越久、掌握度越低，优先级越高；
 * - 只有答过题的概念才进入复习清单（没练过的交给「薄弱知识点」入口）。
 */

export interface ReviewHistoryItem {
  concept_id?: string;
  concept?: string;
  correct?: boolean;
  time?: string;
  source?: string;
}

export interface ProfileLike {
  mastery?: Record<string, number>;
  names?: Record<string, string>;
  history?: ReviewHistoryItem[];
}

export interface ReviewItem {
  concept_id: string;
  name: string;
  mastery: number;
  attempts: number;
  last_time: string;
  interval_days: number;
  due_time: string;
  /** 距到期天数：负数=已逾期；≤0.25 视为今天到期 */
  due_in_days: number;
  overdue: boolean;
  /** 到期项的紧急度：逾期天数 + (1 - 掌握度)；非到期为 0 */
  priority: number;
  /** 最近连续答对次数 */
  streak: number;
}

export interface ReviewPlan {
  due: ReviewItem[];
  upcoming: ReviewItem[];
  tracked: number;
}

export const DAY_MS = 86400000;

/** 掌握度 + 连续答对次数 → 建议的复习间隔（天）；支持 0.5 天粒度。 */
export function intervalDaysFor(mastery: number, streak = 0): number {
  const m = Number.isFinite(mastery) ? mastery : 0.3;
  let days: number;
  if (m < 0.4) days = 0.5;
  else if (m < 0.6) days = 1;
  else if (m < 0.75) days = 3;
  else if (m < 0.85) days = 7;
  else days = 14;
  if (streak >= 3) days = Math.max(days, 7);
  if (streak >= 5) days = Math.max(days, 14);
  return Math.min(30, days);
}

function toMs(value?: string): number {
  const t = Date.parse(String(value || ''));
  return Number.isFinite(t) ? t : 0;
}

/** 根据本地学情生成复习计划（纯函数，便于单测）。 */
export function buildReviewPlan(profile: ProfileLike | null | undefined, nowMs: number, limit = 8): ReviewPlan {
  const p = profile || {};
  const mastery = p.mastery || {};
  const names = p.names || {};
  const history = Array.isArray(p.history) ? p.history : [];
  const byConcept: Record<string, ReviewHistoryItem[]> = {};
  for (const rec of history) {
    const cid = rec && rec.concept_id;
    if (!cid) continue;
    if (!byConcept[cid]) byConcept[cid] = [];
    byConcept[cid].push(rec);
  }

  const due: ReviewItem[] = [];
  const upcoming: ReviewItem[] = [];
  let tracked = 0;
  for (const cid of Object.keys(byConcept)) {
    const recs = byConcept[cid].slice().sort((a, b) => toMs(a.time) - toMs(b.time));
    const last = recs[recs.length - 1];
    const lastMs = toMs(last.time);
    if (!lastMs) continue;
    tracked += 1;
    let streak = 0;
    for (let i = recs.length - 1; i >= 0; i -= 1) {
      if (recs[i].correct) streak += 1;
      else break;
    }
    const rawMastery = mastery[cid];
    const m = typeof rawMastery === 'number' && Number.isFinite(rawMastery) ? rawMastery : 0.3;
    const interval = intervalDaysFor(m, streak);
    const dueMs = lastMs + interval * DAY_MS;
    const dueInDays = (dueMs - nowMs) / DAY_MS;
    const overdue = dueInDays <= 0.25;
    const item: ReviewItem = {
      concept_id: cid,
      name: names[cid] || last.concept || cid,
      mastery: Math.round(m * 1000) / 1000,
      attempts: recs.length,
      last_time: String(last.time || ''),
      interval_days: interval,
      due_time: new Date(dueMs).toISOString(),
      due_in_days: Math.round(dueInDays * 100) / 100,
      overdue,
      priority: overdue ? Math.max(0, -dueInDays) + (1 - m) : 0,
      streak,
    };
    if (overdue) due.push(item);
    else upcoming.push(item);
  }

  due.sort((a, b) => b.priority - a.priority || a.due_in_days - b.due_in_days || a.mastery - b.mastery);
  upcoming.sort((a, b) => a.due_in_days - b.due_in_days);
  return {
    due: due.slice(0, limit),
    upcoming: upcoming.slice(0, Math.min(limit, 3)),
    tracked,
  };
}

/** 到期提示文案（用于复习列表）。 */
export function dueLabel(item: ReviewItem): string {
  if (item.due_in_days < -1) return `已逾期 ${Math.max(1, Math.round(-item.due_in_days))} 天`;
  if (item.due_in_days <= 0.25) return '今天到期';
  if (item.due_in_days < 1.5) return '明天复习';
  return `${Math.round(item.due_in_days)} 天后`;
}
