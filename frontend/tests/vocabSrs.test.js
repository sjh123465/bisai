import { describe, expect, it } from 'vitest';

import {
  applyGrade,
  applyQuizResult,
  buildMeaningToWordOptions,
  buildMultiMeaningOptions,
  buildQuizOptions,
  buildStudyQueue,
  createMistakeBook,
  createVocabState,
  DAY_MS,
  listMistakes,
  loadMistakeBook,
  loadVocabState,
  mistakeBookStats,
  normalizeMistakeBook,
  normalizeVocabState,
  nextIntervalDays,
  recordMistake,
  removeMistake,
  retrievability,
  saveMistakeBook,
  saveVocabState,
  splitSenses,
  todayKey,
  vocabStats,
} from '../js/core/vocabSrs.js';

const NOW = Date.parse('2026-12-26T10:00:00');
const WORDS = [
  { w: 'state', t: 'n. 州, 状态\nvt. 说明，陈述' },
  { w: 'system', t: 'n. 系统' },
  { w: 'program', t: 'n. 节目\nv. 规划' },
  { w: 'abandon', t: 'vt. 放弃，抛弃' },
  { w: 'ability', t: 'n. 能力' },
];

function _randFactory(seed = 7) {
  let s = seed;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

describe('背单词 SRS（四档 + FSRS 风格）', () => {
  it('新词四档初始稳定度与到期时间', () => {
    let st = createVocabState('cet4');
    const again = applyGrade(st, 'state', 'again', NOW);
    expect(again.progress.state.stability).toBe(0.2);
    expect(again.progress.state.due).toBe(NOW + 10 * 60000);
    expect(again.progress.state.lapses).toBe(1);
    expect(again.daily.newCount).toBe(1);

    const good = applyGrade(st, 'system', 'good', NOW);
    expect(good.progress.system.stability).toBe(1.2);
    expect(good.progress.system.due).toBe(NOW + 1.2 * DAY_MS);

    const easy = applyGrade(st, 'program', 'easy', NOW);
    expect(easy.progress.program.stability).toBe(3);
    expect(easy.progress.program.due).toBe(NOW + 4.05 * DAY_MS); // 3 × 1.35

    const hard = applyGrade(st, 'abandon', 'hard', NOW);
    expect(hard.progress.abandon.stability).toBe(0.6);
    expect(hard.progress.abandon.due).toBe(NOW + 0.5 * DAY_MS); // max(0.5, 0.6×0.75)
  });

  it('到期复习：good 增长稳定度；again 遗忘后降级、难度上升', () => {
    let st = createVocabState('cet4');
    st = applyGrade(st, 'state', 'good', NOW);
    const first = st.progress.state;
    const atDue = first.due;
    const st2 = applyGrade(st, 'state', 'good', atDue);
    const second = st2.progress.state;
    expect(second.reps).toBe(2);
    expect(second.stability).toBeGreaterThan(first.stability);
    expect(second.due).toBeGreaterThan(atDue + DAY_MS);
    // 到期时 R≈0.9；复习时如果答错（again）→ 稳定度下降、难度提高、10 分钟后再来
    const st3 = applyGrade(st2, 'state', 'again', atDue);
    const lapse = st3.progress.state;
    expect(lapse.stability).toBeLessThan(second.stability);
    expect(lapse.difficulty).toBeGreaterThan(second.difficulty);
    expect(lapse.lapses).toBe(1);
    expect(lapse.due).toBe(atDue + 10 * 60000);
  });

  it('可提取性与间隔计算', () => {
    expect(retrievability(0, 10)).toBe(1);
    expect(retrievability(10, 10)).toBeCloseTo(0.9, 2);
    expect(retrievability(30, 10)).toBeLessThan(0.9);
    expect(nextIntervalDays(10)).toBe(10); // 目标保留率 90% 时 I ≈ S
    expect(nextIntervalDays(10, 0.8)).toBe(22.5);
    expect(nextIntervalDays(0.01)).toBe(0.5); // 下限
    expect(nextIntervalDays(99999)).toBe(365); // 上限
  });

  it('队列：逾期最久优先、每日上限、新词/复习交替', () => {
    const state = createVocabState('cet4');
    state.progress = {
      state: { stability: 1, difficulty: 5, due: NOW - 2 * DAY_MS, seen: 1, correct: 1, wrong: 0, last: NOW - 3 * DAY_MS, reps: 1, lapses: 0, lastGrade: 3 },
      system: { stability: 1, difficulty: 5, due: NOW - 1 * DAY_MS, seen: 1, correct: 1, wrong: 0, last: NOW - 2 * DAY_MS, reps: 1, lapses: 0, lastGrade: 3 },
    };
    const q = buildStudyQueue(WORDS, state, NOW, { newLimit: 2, reviewLimit: 1 });
    expect(q.dueCount).toBe(2); // 总到期 2 个
    expect(q.reviews.map(w => w.w)).toEqual(['state']); // 受 reviewLimit=1 限制且逾期最久优先
    expect(q.newWords.map(w => w.w)).toEqual(['program', 'abandon']);
    expect(q.queue.map(it => `${it.mode}:${it.word.w}`)).toEqual([
      'review:state', 'new:program', 'new:abandon', // 1 复习 + 1 新词交替，复习用完后接剩余新词
    ]);
    // 两个复习 + 两个新词 → 严格交替
    state.progress.system.due = NOW - 0.5 * DAY_MS;
    const q2 = buildStudyQueue([WORDS[0], WORDS[1], WORDS[2], WORDS[3]], state, NOW, { newLimit: 2, reviewLimit: 3 });
    expect(q2.queue.map(it => it.mode).slice(0, 4)).toEqual(['review', 'new', 'review', 'new']);
  });

  it('每日新词额度按本地日期重置', () => {
    let state = createVocabState('cet4');
    state = applyGrade(state, 'state', 'good', NOW);
    expect(state.daily.date).toBe(todayKey(NOW));
    expect(state.daily.newCount).toBe(1);
    const q1 = buildStudyQueue(WORDS, state, NOW, { newLimit: 2 });
    expect(q1.remainingNew).toBe(1);
    expect(q1.newWords.map(w => w.w)).toEqual(['system']); // state 已学，跳过
    const q2 = buildStudyQueue(WORDS, state, NOW + DAY_MS, { newLimit: 2 });
    expect(q2.remainingNew).toBe(2);
    expect(q2.newWords.map(w => w.w)).toEqual(['system', 'program']);
  });

  it('测验结果：答错计入复习（不占新词额度），答对只强化', () => {
    let state = createVocabState('cet4');
    state = applyGrade(state, 'state', 'good', NOW);
    const before = state.progress.state;

    // 答对：稳定度 ×1.05、到期顺延 5%，daily 不变
    const right = applyQuizResult(state, 'state', true, NOW + 1000);
    expect(right.progress.state.stability).toBeCloseTo(before.stability * 1.05, 1);
    expect(right.progress.state.due).toBeGreaterThan(before.due);
    expect(right.daily.newCount).toBe(state.daily.newCount);

    // 答错：按 again 计入（10 分钟后到期），但不占今日新词额度；未学词也会建立这条复习进度
    const wrong = applyQuizResult(state, 'system', false, NOW);
    expect(wrong.progress.system.due).toBe(NOW + 10 * 60000);
    expect(wrong.progress.system.stability).toBe(0.2);
    expect(wrong.daily.newCount).toBe(state.daily.newCount);

    // 未学词答对：不改变状态
    const untouched = applyQuizResult(state, 'ability', true, NOW);
    expect(untouched.progress.ability).toBeUndefined();
  });

  it('统计：已学 / 到期 / 已掌握（稳定度 ≥ 21 天）', () => {
    const state = createVocabState('cet4');
    state.progress = {
      state: { stability: 25, difficulty: 4, due: NOW + 1000, seen: 3, correct: 3, wrong: 0, last: NOW, reps: 3, lapses: 0, lastGrade: 3 },
      system: { stability: 2, difficulty: 5, due: NOW - 1, seen: 1, correct: 1, wrong: 0, last: NOW - 2 * DAY_MS, reps: 1, lapses: 0, lastGrade: 3 },
    };
    const stats = vocabStats(state, WORDS, NOW);
    expect(stats.learned).toBe(2);
    expect(stats.due).toBe(1);
    expect(stats.mastered).toBe(1);
    expect(stats.notStarted).toBe(3);
  });

  it('旧版三档进度可迁移到稳定度/难度', () => {
    const norm = normalizeVocabState({
      progress: { ok: { stage: 3, due: '5', seen: 9 }, bad: 'x' },
      daily: { date: '2026-12-26', newCount: 4 },
    }, 'cet4');
    expect(norm.progress.ok.stability).toBe(4); // stage 3 → 4 天
    expect(norm.progress.ok.difficulty).toBe(5);
    expect(norm.progress.ok.due).toBe(5);
    expect(norm.progress.ok.reps).toBe(9);
    expect(norm.progress.bad).toBeUndefined();
    expect(norm.daily.newCount).toBe(4);
  });

  it('splitSenses 拆分义项并去重', () => {
    expect(splitSenses('n. 州, 状态, 情形\nvt. 说明, 陈述\n[计] 状态')).toEqual(['州', '状态', '情形', '说明', '陈述']);
    expect(splitSenses('')).toEqual([]);
  });

  it('看义选词 / 一词多义 / 选释义 生成题目', () => {
    const rand = _randFactory();
    const m2w = buildMeaningToWordOptions(WORDS, WORDS[0], 4, rand);
    expect(m2w).toHaveLength(4);
    expect(m2w.filter(o => o.correct)).toHaveLength(1);
    expect(m2w.find(o => o.correct).text).toBe('state');
    expect(new Set(m2w.map(o => o.text)).size).toBe(4);

    const multi = buildMultiMeaningOptions(WORDS, WORDS[0], 5, rand);
    expect(multi).toHaveLength(5);
    const senses = splitSenses(WORDS[0].t);
    const correctOpts = multi.filter(o => o.correct);
    expect(correctOpts).toHaveLength(2);
    expect(correctOpts.every(o => senses.includes(o.text))).toBe(true);
    const wrongOpts = multi.filter(o => !o.correct);
    expect(wrongOpts).toHaveLength(3);
    expect(wrongOpts.every(o => !senses.includes(o.text))).toBe(true);

    const choice = buildQuizOptions(WORDS, WORDS[1], 4, rand);
    expect(choice).toHaveLength(4);
    expect(choice.find(o => o.correct).text).toBe(WORDS[1].t);
  });

  it('本地读写', () => {
    localStorage.clear();
    let state = createVocabState('cet4');
    state = applyGrade(state, 'state', 'easy', NOW);
    saveVocabState(state, 'alice');
    const loaded = loadVocabState('alice', 'cet4');
    expect(loaded.progress.state.stability).toBe(3);
    expect(loaded.daily.newCount).toBe(1);
    expect(loadVocabState('bob', 'cet4').progress).toEqual({});
  });

  it('错词本：累计错误类型、筛选、移出、清空与本地持久化', () => {
    let book = createMistakeBook();
    book = recordMistake(book, 'state', 'n. 州；状态', 'again', NOW, { book: 'cet4' });
    book = recordMistake(book, 'state', 'n. 州；状态', 'spelling', NOW + 1000, { book: 'cet4' });
    book = recordMistake(book, 'abandon', 'vt. 放弃', 'polysemy', NOW + 2000, { detail: '熟义：放弃；生义：放纵' });
    expect(book.items.state.count).toBe(2);
    expect(book.items.state.byType).toEqual({ again: 1, spelling: 1 });
    expect(book.items.state.lastType).toBe('spelling');
    expect(book.items.abandon.meaning).toBe('vt. 放弃');
    const stats = mistakeBookStats(book);
    expect(stats).toEqual({ total: 2, totalErrors: 3, byType: { again: 1, spelling: 1, polysemy: 1 } });
    expect(listMistakes(book).map(x => x.w)).toEqual(['state', 'abandon']);
    expect(listMistakes(book, 'spelling').map(x => x.w)).toEqual(['state']);
    expect(listMistakes(book, 'polysemy').map(x => x.w)).toEqual(['abandon']);

    const removed = removeMistake(book, 'STATE');
    expect(Object.keys(removed.items)).toEqual(['abandon']);

    localStorage.clear();
    saveMistakeBook(book, 'alice');
    const loaded = loadMistakeBook('alice');
    expect(loaded.items.state.count).toBe(2);
    expect(loadMistakeBook('bob').items).toEqual({});
    const norm = normalizeMistakeBook({ items: { bad: 'x', ok: { w: 'ok', count: 3, byType: { again: 2 } } } });
    expect(norm.items.ok.count).toBe(3);
    expect(norm.items.bad).toBeUndefined();
  });
});
