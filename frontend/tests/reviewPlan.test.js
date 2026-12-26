import { describe, expect, it } from 'vitest';

import { buildReviewPlan, dueLabel, intervalDaysFor } from '../js/core/reviewPlan.js';

const NOW = Date.parse('2026-12-26T12:00:00Z');
const DAY = 86400000;

describe('间隔复习计划', () => {
  it('间隔随掌握度与连续答对提升', () => {
    expect(intervalDaysFor(0.2)).toBe(0.5);
    expect(intervalDaysFor(0.5)).toBe(1);
    expect(intervalDaysFor(0.65)).toBe(3);
    expect(intervalDaysFor(0.8)).toBe(7);
    expect(intervalDaysFor(0.9)).toBe(14);
    expect(intervalDaysFor(0.65, 3)).toBe(7);
    expect(intervalDaysFor(0.8, 5)).toBe(14);
    expect(intervalDaysFor(0.3, 4)).toBe(7);
  });

  it('到期项按逾期+掌握度排序，未到期进入 upcoming', () => {
    const profile = {
      mastery: { a: 0.3, b: 0.55, c: 0.9 },
      names: { a: 'A', b: 'B', c: 'C' },
      history: [
        { concept_id: 'a', concept: 'A', correct: false, time: new Date(NOW - 3 * DAY).toISOString() },
        { concept_id: 'b', concept: 'B', correct: true, time: new Date(NOW - 2 * DAY).toISOString() },
        { concept_id: 'c', concept: 'C', correct: true, time: new Date(NOW - 2 * DAY).toISOString() },
      ],
    };
    const plan = buildReviewPlan(profile, NOW);
    // a：掌握度 0.3 → 间隔 0.5 天，2.5 天前到期（逾期）
    // b：掌握度 0.55 → 间隔 1 天，1 天前到期（今天到期）
    // c：掌握度 0.9 → 间隔 14 天 → 未到期
    expect(plan.due.map(i => i.concept_id)).toEqual(['a', 'b']);
    expect(plan.due[0].priority).toBeGreaterThan(plan.due[1].priority);
    expect(plan.upcoming.map(i => i.concept_id)).toEqual(['c']);
    expect(plan.tracked).toBe(3);
    expect(dueLabel(plan.due[0])).toContain('已逾期');
    expect(dueLabel(plan.due[1])).toBe('今天到期');
    expect(dueLabel(plan.upcoming[0])).toContain('天后');
  });

  it('连续答对 streak 会拉长间隔', () => {
    const history = [0, 1, 2].map(i => ({
      concept_id: 'x', correct: true, time: new Date(NOW - (10 - i) * DAY).toISOString(),
    }));
    const profile = { mastery: { x: 0.82 }, names: { x: 'X' }, history };
    // 最后一道在 8 天前；掌握度 0.82 / streak 3 → 间隔 7 天 → 逾期 1 天
    expect(buildReviewPlan(profile, NOW).due.map(i => i.concept_id)).toEqual(['x']);
  });

  it('空档案 / 无时间记录返回空计划', () => {
    expect(buildReviewPlan(null, NOW)).toEqual({ due: [], upcoming: [], tracked: 0 });
    expect(buildReviewPlan({ history: [{ concept_id: 'z' }] }, NOW).tracked).toBe(0);
  });
});
