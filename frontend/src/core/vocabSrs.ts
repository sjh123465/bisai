/**
 * @file 四六级背单词 — 「学习-复习-测评」三位一体排程（四档评分 + FSRS 风格记忆模型）
 * @module core/vocabSrs
 *
 * ## 记忆模型（简化 FSRS）
 * - 每个词记录 **稳定度 S**（天）与 **难度 D**（1–10）；
 * - 可提取性 `R(t) = 1 / (1 + t / (9S))`：距上次复习 t 天时还能想起该词的概率（t = S 时 R = 0.90）；
 * - 下次间隔：`I = 9S × (1/目标保留率 − 1)`，目标保留率默认 90%，即 `I ≈ S`；
 * - 四档评分：`again 重来` / `hard 困难` / `good 良好` / `easy 简单`：
 *     - again：稳定度按当前 R 衰减（遗忘后重学），难度上升，10 分钟后重来；
 *     - hard：稳定度小幅增长（受难度压制），间隔 ×0.75，难度略升；
 *     - good：稳定度按 `1.55 + 0.9×(1−R)` 增长（该复习时忘得越多、增长越多）；
 *     - easy：增长更快（`2.1 + 1.4×(1−R)`），间隔 ×1.35，难度下降；
 *   - 难度越高，稳定度增长越慢；稳定度封顶 3650 天。
 *
 * ## 任务流
 * - 到期复习按「逾期最久优先」排序，每日复习上限 `DAILY_REVIEW_LIMIT`；
 * - 新词每日上限 `DAILY_NEW_LIMIT`，按词表顺序（词频从高到低）；
 * - 队列 **复习 / 新词交替** 出现（1 条复习 1 条新词），一方耗尽后接另一方；
 * - 已掌握（S ≥ 21 天）的词自然拉长间隔，出现频率降低。
 *
 * ## 测评联动
 * - 拼写 / 一词多义 / 看义选词 / 熟词生义 / 选释义 的答题结果：
 *     - 答错 → 按 `again` 计入复习（该词 10 分钟后进入复习队列）；
 *     - 答对 → 只强化：已学词稳定度 ×1.05、到期时间顺延 5%，未学词不凭空建进度。
 *
 * 进度保存：localStorage `cm_vocab_v1:<user>:<bookId>`，按账号隔离，不上传服务端。
 */

export type VocabGrade = 'again' | 'hard' | 'good' | 'easy';

export const GRADE_VALUES: Record<VocabGrade, number> = {
  again: 1,
  hard: 2,
  good: 3,
  easy: 4,
};

export interface VocabWord {
  w: string;
  p?: string;
  t?: string;
  f?: number;
}

export interface WordProgress {
  /** 记忆稳定度（天） */
  stability: number;
  /** 难度 1–10 */
  difficulty: number;
  /** 下次到期时间戳（ms） */
  due: number;
  seen: number;
  correct: number;
  wrong: number;
  last: number;
  reps: number;
  lapses: number;
  lastGrade: number;
}

export interface VocabDaily {
  date: string;
  newCount: number;
}

export interface VocabState {
  version: number;
  book: string;
  progress: Record<string, WordProgress>;
  daily: VocabDaily;
}

export interface StudyItem {
  word: VocabWord;
  mode: 'review' | 'new';
}

export interface StudyQueue {
  reviews: VocabWord[];
  newWords: VocabWord[];
  /** 交错后的学习队列：复习（逾期最久优先）与新词交替 */
  queue: StudyItem[];
  dueCount: number;
  learnedCount: number;
  remainingNew: number;
  reviewLimit: number;
}

export interface VocabStats {
  total: number;
  learned: number;
  due: number;
  mastered: number;
  notStarted: number;
}

export interface QuizOption {
  key: string;
  text: string;
  correct: boolean;
}

export const DAY_MS = 86400000;
export const RELEARN_DELAY_MS = 10 * 60 * 1000;
export const DAILY_NEW_LIMIT = 20;
export const DAILY_REVIEW_LIMIT = 100;
export const RETENTION_TARGET = 0.9;
export const MIN_STABILITY = 0.2;
export const MAX_STABILITY = 3650;
/** 稳定度达到 21 天视为「已掌握」 */
export const MASTERED_STABILITY = 21;
export const VOCAB_STORAGE_PREFIX = 'cm_vocab_v1';

/** 旧版（三档 stage）进度迁移到稳定度时的初始映射 */
const LEGACY_STAGE_STABILITY = [0.25, 1, 2, 4, 7, 15, 30, 60, 120];

function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

/** 本地日期键（YYYY-MM-DD，用于每日新词额度）。 */
export function todayKey(nowMs: number): string {
  const d = new Date(nowMs);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

/** 记忆可提取性：距上次复习 elapsedDays 天后仍能想起的概率。t = S 时恰为 0.9。 */
export function retrievability(elapsedDays: number, stability: number): number {
  const s = Math.max(MIN_STABILITY, Number(stability) || MIN_STABILITY);
  return 1 / (1 + Math.max(0, elapsedDays) / (9 * s));
}

/** 稳定度 → 下次复习间隔（天）：按目标保留率反解遗忘曲线。 */
export function nextIntervalDays(stability: number, retention = RETENTION_TARGET): number {
  const r = Math.min(0.98, Math.max(0.6, retention));
  const s = Math.max(MIN_STABILITY, Number(stability) || MIN_STABILITY);
  const days = 9 * s * (1 / r - 1);
  return Math.max(0.5, Math.min(365, round2(days)));
}

function clampDifficulty(value: number): number {
  return Math.max(1, Math.min(10, value));
}

export function createVocabState(book: string): VocabState {
  return { version: 1, book, progress: {}, daily: { date: '', newCount: 0 } };
}

export function normalizeVocabState(raw: unknown, book: string): VocabState {
  const base = createVocabState(book);
  if (!raw || typeof raw !== 'object') return base;
  const obj = raw as Record<string, unknown>;
  const progress: Record<string, WordProgress> = {};
  const rawProgress = obj.progress;
  if (rawProgress && typeof rawProgress === 'object') {
    for (const [key, value] of Object.entries(rawProgress as Record<string, unknown>)) {
      if (!value || typeof value !== 'object') continue;
      const p = value as Record<string, unknown>;
      const legacyStage = Math.max(0, Math.min(8, Math.floor(Number(p.stage) || 0)));
      const rawStability = Number(p.stability);
      const stability =
        Number.isFinite(rawStability) && rawStability > 0 ? rawStability : LEGACY_STAGE_STABILITY[legacyStage];
      const rawDifficulty = Number(p.difficulty);
      const difficulty = Number.isFinite(rawDifficulty) && rawDifficulty > 0 ? rawDifficulty : 5;
      progress[key] = {
        stability: round2(Math.min(MAX_STABILITY, Math.max(MIN_STABILITY, stability))),
        difficulty: round2(clampDifficulty(difficulty)),
        due: Number(p.due) || 0,
        seen: Math.max(0, Math.floor(Number(p.seen) || 0)),
        correct: Math.max(0, Math.floor(Number(p.correct) || 0)),
        wrong: Math.max(0, Math.floor(Number(p.wrong) || 0)),
        last: Number(p.last) || 0,
        reps: Math.max(0, Math.floor(Number(p.reps) || Number(p.seen) || 0)),
        lapses: Math.max(0, Math.floor(Number(p.lapses) || Number(p.wrong) || 0)),
        lastGrade: Math.max(0, Math.min(4, Math.floor(Number(p.lastGrade) || 0))),
      };
    }
  }
  const rawDaily = (obj.daily && typeof obj.daily === 'object' ? obj.daily : {}) as Record<string, unknown>;
  return {
    version: 1,
    book,
    progress,
    daily: {
      date: String(rawDaily.date || ''),
      newCount: Math.max(0, Math.floor(Number(rawDaily.newCount) || 0)),
    },
  };
}

export function storageKeyForVocab(user: string, book: string): string {
  return `${VOCAB_STORAGE_PREFIX}:${encodeURIComponent(user || 'guest')}:${encodeURIComponent(book)}`;
}

export function loadVocabState(user: string, book: string): VocabState {
  try {
    const raw = localStorage.getItem(storageKeyForVocab(user, book));
    return normalizeVocabState(raw ? JSON.parse(raw) : null, book);
  } catch {
    return createVocabState(book);
  }
}

export function saveVocabState(state: VocabState, user: string): void {
  try {
    localStorage.setItem(storageKeyForVocab(user, state.book), JSON.stringify(state));
  } catch {
    /* 存储配额不足时静默失败，不影响本次学习 */
  }
}

export interface GradeOptions {
  /** 新词是否计入「今日新词额度」（测验错题计入默认不占额度） */
  countDaily?: boolean;
}

/** 对一张卡评分（again / hard / good / easy），返回新状态（不修改入参）。 */
export function applyGrade(
  state: VocabState,
  wordId: string,
  grade: VocabGrade,
  nowMs: number,
  opts: GradeOptions = {},
): VocabState {
  const g = GRADE_VALUES[grade] || 3;
  const prev = state.progress[wordId];
  const isNew = !prev;
  let stability: number;
  let difficulty: number;
  let reps: number;
  let lapses: number;

  if (!prev) {
    stability = [0.2, 0.6, 1.2, 3.0][g - 1];
    difficulty = [6.5, 5.5, 5.0, 4.0][g - 1];
    reps = 1;
    lapses = g === 1 ? 1 : 0;
  } else {
    const elapsedDays = Math.max(0, (nowMs - (prev.last || nowMs)) / DAY_MS);
    const rNow = retrievability(elapsedDays, prev.stability);
    lapses = prev.lapses || 0;
    if (g === 1) {
      stability = Math.max(MIN_STABILITY, prev.stability * (0.3 + 0.25 * rNow));
      difficulty = clampDifficulty(prev.difficulty + 1.2 + 0.2 * Math.max(0, 1 - rNow));
      lapses += 1;
    } else {
      const gap = Math.max(0, 1 - rNow);
      let growth: number;
      if (g === 2) growth = 1.15 + 0.25 * gap;
      else if (g === 3) growth = 1.55 + 0.9 * gap;
      else growth = 2.1 + 1.4 * gap;
      growth *= 1 + (g - 3) * 0.12; // hard 0.88× / easy 1.12×
      growth *= Math.max(0.6, 1.35 - 0.07 * prev.difficulty); // 越难增长越慢
      stability = Math.min(MAX_STABILITY, prev.stability * growth);
      const delta = g === 2 ? 0.35 : g === 4 ? -0.55 : 0;
      difficulty = clampDifficulty(prev.difficulty + delta + (5 - prev.difficulty) * 0.04);
    }
    reps = (prev.reps || 0) + 1;
  }
  stability = round2(Math.min(MAX_STABILITY, Math.max(MIN_STABILITY, stability)));
  difficulty = round2(clampDifficulty(difficulty));

  let due: number;
  if (g === 1) {
    due = nowMs + RELEARN_DELAY_MS;
  } else {
    let interval = nextIntervalDays(stability);
    if (g === 2) interval *= 0.75;
    if (g === 4) interval *= 1.35;
    if (isNew) interval = Math.max(interval, g === 2 ? 0.5 : 1);
    interval = Math.max(0.5, Math.min(365, interval));
    due = nowMs + Math.round(interval * DAY_MS);
  }

  const cur: WordProgress = {
    stability,
    difficulty,
    due: Math.round(due),
    seen: (prev?.seen || 0) + 1,
    correct: (prev?.correct || 0) + (g >= 3 ? 1 : 0),
    wrong: (prev?.wrong || 0) + (g === 1 ? 1 : 0),
    last: nowMs,
    reps,
    lapses,
    lastGrade: g,
  };

  let daily = state.daily;
  if (isNew && opts.countDaily !== false) {
    const today = todayKey(nowMs);
    const used = daily.date === today ? daily.newCount : 0;
    daily = { date: today, newCount: used + 1 };
  }
  return { ...state, progress: { ...state.progress, [wordId]: cur }, daily };
}

/**
 * 测验成绩计入排程：答错 → 按 again 降级进入复习（不占今日新词额度）；
 * 答对 → 只强化（已学词稳定度 ×1.05、到期顺延 5%；未学词不建立进度）。
 */
export function applyQuizResult(state: VocabState, wordId: string, correct: boolean, nowMs: number): VocabState {
  if (!state || !wordId) return state;
  if (!correct) {
    return applyGrade(state, wordId, 'again', nowMs, { countDaily: false });
  }
  const prev = state.progress[wordId];
  if (!prev) return state;
  const stability = round2(Math.min(MAX_STABILITY, prev.stability * 1.05));
  let due = prev.due;
  if (prev.due > nowMs) due = Math.round(nowMs + (prev.due - nowMs) * 1.05);
  return {
    ...state,
    progress: {
      ...state.progress,
      [wordId]: { ...prev, stability, due, correct: prev.correct + 1 },
    },
  };
}

export interface StudyQueueOptions {
  newLimit?: number;
  reviewLimit?: number;
}

/** 生成当前学习队列：到期复习（逾期最久优先，受每日上限约束）+ 余量内新词，复习/新词交替排列。 */
export function buildStudyQueue(
  words: VocabWord[],
  state: VocabState,
  nowMs: number,
  opts: StudyQueueOptions = {},
): StudyQueue {
  const newLimit = Math.max(0, opts.newLimit ?? DAILY_NEW_LIMIT);
  const reviewLimit = Math.max(0, opts.reviewLimit ?? DAILY_REVIEW_LIMIT);
  const list = Array.isArray(words) ? words : [];
  const dueRows: Array<{ word: VocabWord; due: number }> = [];
  let learnedCount = 0;
  for (const word of list) {
    const p = state.progress[word.w];
    if (!p) continue;
    learnedCount += 1;
    if (p.due <= nowMs) dueRows.push({ word, due: p.due });
  }
  dueRows.sort((a, b) => a.due - b.due || a.word.w.localeCompare(b.word.w));
  const dueCount = dueRows.length;
  const reviews = dueRows.slice(0, reviewLimit).map((row) => row.word);

  const today = todayKey(nowMs);
  const usedToday = state.daily.date === today ? state.daily.newCount : 0;
  const remainingNew = Math.max(0, newLimit - usedToday);
  const newWords: VocabWord[] = [];
  if (remainingNew > 0) {
    for (const word of list) {
      if (state.progress[word.w]) continue;
      newWords.push(word);
      if (newWords.length >= remainingNew) break;
    }
  }

  const queue: StudyItem[] = [];
  let ri = 0;
  let ni = 0;
  while (ri < reviews.length || ni < newWords.length) {
    if (ri < reviews.length) {
      queue.push({ word: reviews[ri], mode: 'review' });
      ri += 1;
    }
    if (ni < newWords.length) {
      queue.push({ word: newWords[ni], mode: 'new' });
      ni += 1;
    }
  }
  return { reviews, newWords, queue, dueCount, learnedCount, remainingNew, reviewLimit };
}

/** 词书进度统计：已掌握 = 稳定度 ≥ 21 天。 */
export function vocabStats(state: VocabState, words: VocabWord[], nowMs: number): VocabStats {
  const list = Array.isArray(words) ? words : [];
  let learned = 0;
  let due = 0;
  let mastered = 0;
  for (const word of list) {
    const p = state.progress[word.w];
    if (!p) continue;
    learned += 1;
    if (p.due <= nowMs) due += 1;
    if (p.stability >= MASTERED_STABILITY) mastered += 1;
  }
  return { total: list.length, learned, due, mastered, notStarted: Math.max(0, list.length - learned) };
}

// ---------------------------------------------------------------------------
// 测验题生成
// ---------------------------------------------------------------------------

function sampleUnique<T>(pool: T[], n: number, rand: () => number): T[] {
  const picked: T[] = [];
  const used = new Set<number>();
  const need = Math.max(0, Math.min(n, pool.length));
  let guard = 0;
  while (picked.length < need && guard < pool.length * 5 && pool.length > 0) {
    guard += 1;
    const idx = Math.abs(Math.floor(rand() * pool.length)) % pool.length;
    if (used.has(idx)) continue;
    used.add(idx);
    picked.push(pool[idx]);
  }
  return picked;
}

function shuffleInPlace<T>(items: T[], rand: () => number): T[] {
  for (let i = items.length - 1; i > 0; i -= 1) {
    const j = Math.abs(Math.floor(rand() * (i + 1))) % (i + 1);
    [items[i], items[j]] = [items[j], items[i]];
  }
  return items;
}

/** 把 ECDICT 的释义文本拆成义项列表（去词性前缀、按逗号/分号拆、去重）。 */
export function splitSenses(translation: string): string[] {
  const lines = String(translation || '')
    .split(/\n+/)
    .map((x) => x.trim())
    .filter(Boolean);
  const out: string[] = [];
  const seen = new Set<string>();
  for (const line of lines) {
    const body = line
      .replace(/^\[[^\]]+\]\s*/, '')
      .replace(/^[a-zA-Z.&/ ]+/, '')
      .trim();
    for (const rawPart of body.split(/[,，;；]/)) {
      const text = rawPart.replace(/^\[[^\]]+\]\s*/, '').trim();
      if (text.length < 1 || text.length > 30) continue;
      const key = text.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(text);
    }
  }
  return out;
}

/** 选释义：给出单词，4 个中文释义选 1（已有题型）。 */
export function buildQuizOptions(
  words: VocabWord[],
  answer: VocabWord,
  count = 4,
  rand: () => number = Math.random,
): QuizOption[] {
  const pool = (Array.isArray(words) ? words : []).filter((w) => w.w !== answer.w && w.t && w.t !== answer.t);
  const picked = sampleUnique(pool, Math.max(0, Math.min(count - 1, pool.length)), rand);
  const options: QuizOption[] = [
    { key: answer.w, text: answer.t || '', correct: true },
    ...picked.map((w) => ({ key: w.w, text: w.t || '', correct: false })),
  ];
  return shuffleInPlace(options, rand);
}

/** 看义选词：给出中文释义，4 个英文单词选 1。 */
export function buildMeaningToWordOptions(
  words: VocabWord[],
  answer: VocabWord,
  count = 4,
  rand: () => number = Math.random,
): QuizOption[] {
  const pool = (Array.isArray(words) ? words : []).filter((w) => w.w !== answer.w && w.t && w.t !== answer.t);
  const picked = sampleUnique(pool, Math.max(0, Math.min(count - 1, pool.length)), rand);
  const options: QuizOption[] = [
    { key: answer.w, text: answer.w, correct: true },
    ...picked.map((w) => ({ key: w.w, text: w.w, correct: false })),
  ];
  return shuffleInPlace(options, rand);
}

/** 一词多义（多选）：给出单词与 5 个释义，选出所有属于该词的义项（1–2 个正确 + 干扰项）。 */
export function buildMultiMeaningOptions(
  words: VocabWord[],
  answer: VocabWord,
  count = 5,
  rand: () => number = Math.random,
): QuizOption[] {
  const senses = splitSenses(answer.t || '');
  const correctPool = senses.length ? senses : [String(answer.t || '').split('\n')[0]].filter(Boolean);
  const correctCount = Math.max(1, Math.min(correctPool.length, 2, Math.max(1, count - 2)));
  const correct = sampleUnique(correctPool, correctCount, rand);
  const correctKeys = new Set(correct.map((s) => s.toLowerCase()));

  const distractorPool: string[] = [];
  const seen = new Set<string>();
  for (const w of Array.isArray(words) ? words : []) {
    if (w.w === answer.w || !w.t) continue;
    for (const s of splitSenses(w.t)) {
      const key = s.toLowerCase();
      if (correctKeys.has(key) || seen.has(key)) continue;
      seen.add(key);
      distractorPool.push(s);
      if (distractorPool.length >= 600) break;
    }
    if (distractorPool.length >= 600) break;
  }
  const need = Math.max(1, count - correct.length);
  const distractors = sampleUnique(distractorPool, Math.min(need, distractorPool.length), rand);
  const options: QuizOption[] = [
    ...correct.map((s) => ({ key: s, text: s, correct: true })),
    ...distractors.map((s) => ({ key: s, text: s, correct: false })),
  ];
  return shuffleInPlace(options, rand);
}

// ---------------------------------------------------------------------------
// 错词本（错题 / 记不住 / 各类自测错误记录，本地按账号存储）
// ---------------------------------------------------------------------------

export type VocabErrorType = 'again' | 'hard' | 'spelling' | 'choice' | 'meaning' | 'multi' | 'polysemy' | 'quiz';

export interface MistakeRecord {
  w: string;
  meaning: string;
  book: string;
  count: number;
  byType: Record<string, number>;
  lastType: string;
  lastTime: number;
  detail?: string;
}

export interface MistakeBook {
  version: number;
  items: Record<string, MistakeRecord>;
}

export interface MistakeBookStats {
  total: number;
  totalErrors: number;
  byType: Record<string, number>;
}

export const MISTAKE_STORAGE_PREFIX = 'cm_vocab_mistakes_v1';

export function createMistakeBook(): MistakeBook {
  return { version: 1, items: {} };
}

export function mistakeStorageKey(user: string): string {
  return `${MISTAKE_STORAGE_PREFIX}:${encodeURIComponent(user || 'guest')}`;
}

export function normalizeMistakeBook(raw: unknown): MistakeBook {
  const base = createMistakeBook();
  if (!raw || typeof raw !== 'object') return base;
  const obj = raw as Record<string, unknown>;
  const rawItems = obj.items;
  const items: Record<string, MistakeRecord> = {};
  if (rawItems && typeof rawItems === 'object') {
    for (const [key, value] of Object.entries(rawItems as Record<string, unknown>)) {
      if (!value || typeof value !== 'object') continue;
      const p = value as Record<string, unknown>;
      const w = String(p.w || key || '').trim();
      if (!w) continue;
      const byType: Record<string, number> = {};
      if (p.byType && typeof p.byType === 'object') {
        for (const [type, count] of Object.entries(p.byType as Record<string, unknown>)) {
          const n = Math.floor(Number(count) || 0);
          if (n > 0) byType[type] = n;
        }
      }
      const record: MistakeRecord = {
        w,
        meaning: String(p.meaning || ''),
        book: String(p.book || ''),
        count: Math.max(1, Math.floor(Number(p.count) || 0)),
        byType,
        lastType: String(p.lastType || ''),
        lastTime: Number(p.lastTime) || 0,
      };
      if (p.detail) record.detail = String(p.detail);
      items[key] = record;
    }
  }
  return { version: 1, items };
}

export function loadMistakeBook(user: string): MistakeBook {
  try {
    const raw = localStorage.getItem(mistakeStorageKey(user));
    return normalizeMistakeBook(raw ? JSON.parse(raw) : null);
  } catch {
    return createMistakeBook();
  }
}

export function saveMistakeBook(book: MistakeBook, user: string): void {
  try {
    localStorage.setItem(mistakeStorageKey(user), JSON.stringify(book));
  } catch {
    /* 配额不足时忽略 */
  }
}

export function recordMistake(
  book: MistakeBook,
  word: string,
  meaning: string,
  type: VocabErrorType | string,
  nowMs: number,
  opts: { book?: string; detail?: string } = {},
): MistakeBook {
  const w = String(word || '').trim();
  if (!w) return book;
  const key = w.toLowerCase();
  const prev = book.items[key];
  const next: MistakeRecord = prev
    ? { ...prev, byType: { ...(prev.byType || {}) } }
    : { w, meaning: '', book: '', count: 0, byType: {}, lastType: '', lastTime: 0 };
  next.w = w;
  if (meaning) next.meaning = String(meaning);
  if (opts.book) next.book = String(opts.book);
  if (opts.detail) next.detail = String(opts.detail);
  next.count = (next.count || 0) + 1;
  const typeKey = String(type || 'quiz');
  next.byType[typeKey] = (Number(next.byType[typeKey]) || 0) + 1;
  next.lastType = typeKey;
  next.lastTime = nowMs;
  return { ...book, items: { ...book.items, [key]: next } };
}

export function removeMistake(book: MistakeBook, word: string): MistakeBook {
  const key = String(word || '')
    .trim()
    .toLowerCase();
  if (!key || !book.items[key]) return book;
  const items = { ...book.items };
  delete items[key];
  return { ...book, items };
}

export function listMistakes(book: MistakeBook, type = 'all'): MistakeRecord[] {
  const items = Object.values(book.items || {}).filter(
    (it) => type === 'all' || (it.byType && (Number(it.byType[type]) || 0) > 0),
  );
  return items.sort(
    (a, b) => (b.count || 0) - (a.count || 0) || (b.lastTime || 0) - (a.lastTime || 0) || a.w.localeCompare(b.w),
  );
}

export function mistakeBookStats(book: MistakeBook): MistakeBookStats {
  let total = 0;
  let totalErrors = 0;
  const byType: Record<string, number> = {};
  for (const it of Object.values(book.items || {})) {
    total += 1;
    totalErrors += Number(it.count) || 0;
    for (const [type, count] of Object.entries(it.byType || {})) {
      byType[type] = (byType[type] || 0) + (Number(count) || 0);
    }
  }
  return { total, totalErrors, byType };
}
