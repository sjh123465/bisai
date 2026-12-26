/**
 * @file 四六级背单词 — 词书加载（内置 / 自定义）、四档 FSRS 风格卡片学习、五种自测与本地进度
 * @module features/vocab
 *
 * 纯逻辑在 core/vocabSrs.ts（编译产物 js/core/vocabSrs.js）：
 * - 四档评分（重来/困难/良好/简单）驱动稳定度/难度与到期时间；
 * - 学习队列：到期复习（逾期最久优先）+ 新词交替，每日新词 20 / 复习上限 100；
 * - 自测：选释义 / 看义选词 / 一词多义（多选）/ 拼写 / 熟词生义；错题计入复习，答对只强化；
 * - 自定义词书：登录后从服务端 /api/vocab/books 导入（.json / .csv / .txt），按用户隔离。
 * 进度保存在浏览器 localStorage，按账号隔离，不上传服务端。
 */
import { escapeHtml, jsStr } from '../core/render.js';
import { currentUser } from '../core/localStore.js';
import {
  DAILY_NEW_LIMIT,
  DAILY_REVIEW_LIMIT,
  applyGrade,
  applyQuizResult,
  buildMeaningToWordOptions,
  buildMultiMeaningOptions,
  buildQuizOptions,
  buildStudyQueue,
  createMistakeBook,
  listMistakes,
  loadMistakeBook,
  loadVocabState,
  mistakeBookStats,
  recordMistake,
  removeMistake,
  saveMistakeBook,
  saveVocabState,
  splitSenses,
  todayKey,
  vocabStats,
} from '../core/vocabSrs.js';

const BOOK_META = {
  cet4: { label: 'CET-4 四级' },
  cet6: { label: 'CET-6 六级' },
};
const QUIZ_LABELS = {
  choice: '选释义',
  meaning: '看义选词',
  multi: '一词多义（多选）',
  spelling: '拼写',
  polysemy: '熟词生义',
};
const QUIZ_TYPES = Object.keys(QUIZ_LABELS);
const BOOK_KEY = 'cm_vocab_book';
const QUIZ_KEY = 'cm_vocab_quiz';
const CUSTOM_PREFIX = 'user:';
const ERROR_LABELS = {
  again: '重来',
  hard: '模糊',
  spelling: '拼写',
  choice: '选释义',
  meaning: '看义选词',
  multi: '一词多义',
  polysemy: '熟词生义',
  quiz: '其它测验',
};

let _book = 'cet4';
let _words = [];
let _wordsBook = '';
let _polysemy = null;
let _customBooks = [];
let _state = null;
let _session = null;
let _current = null;
let _quizType = 'choice';
let _quiz = null;
let _loading = null;
let _mistakes = null;
let _mistakeFilter = 'all';
let _view = 'study';  // 背单词页分区：study / quiz / mistakes

function _setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = String(value);
}

function _msg(text) {
  const box = document.getElementById('vocab-msg');
  if (box) box.textContent = String(text || '');
}

function _savedBook() {
  try {
    const saved = localStorage.getItem(BOOK_KEY);
    if (BOOK_META[saved] || (saved && saved.startsWith(CUSTOM_PREFIX))) return saved;
  } catch (_) { /* 隐私模式忽略 */ }
  return 'cet4';
}

function _savedQuizType() {
  try {
    const saved = localStorage.getItem(QUIZ_KEY);
    return QUIZ_TYPES.includes(saved) ? saved : 'choice';
  } catch (_) { return 'choice'; }
}

function _bookLabel(book) {
  if (BOOK_META[book]) return BOOK_META[book].label;
  if (book && book.startsWith(CUSTOM_PREFIX)) {
    const meta = _customBooks.find((b) => `${CUSTOM_PREFIX}${b.id}` === book);
    return meta ? `我的词书 · ${meta.name}` : '我的词书';
  }
  return book || '';
}

function _hasToken() {
  try { return !!localStorage.getItem('cm_token'); } catch (_) { return false; }
}

// ---------------- 词库加载 ----------------
async function _loadCustomBooks() {
  if (!_hasToken()) {
    _customBooks = [];
    return _customBooks;
  }
  try {
    const resp = await fetch('/api/vocab/books');
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    const data = await resp.json();
    _customBooks = Array.isArray(data.books) ? data.books : [];
  } catch (_) {
    _customBooks = [];
  }
  return _customBooks;
}

async function _loadWords(book) {
  if (_wordsBook === book && _words.length) return _words;
  if (_loading && _loading.book === book) return _loading.promise;
  let promise;
  if (book.startsWith(CUSTOM_PREFIX)) {
    const id = book.slice(CUSTOM_PREFIX.length);
    promise = fetch(`/api/vocab/books/${encodeURIComponent(id)}`)
      .then(async (resp) => {
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
        return Array.isArray(data.words) ? data.words : [];
      });
  } else {
    const url = new URL(`vocab/${book}.json`, document.baseURI).href;
    promise = fetch(url).then(async (resp) => {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      const data = await resp.json();
      return Array.isArray(data.words) ? data.words : [];
    });
  }
  promise = promise.then((words) => {
    _words = words;
    _wordsBook = book;
    return words;
  }).finally(() => { _loading = null; });
  _loading = { book, promise };
  return promise;
}

async function _loadPolysemy() {
  if (_polysemy) return _polysemy;
  try {
    const url = new URL('vocab/polysemy.json', document.baseURI).href;
    const resp = await fetch(url);
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    const data = await resp.json();
    _polysemy = { curated: Array.isArray(data.curated) ? data.curated : [] };
  } catch (_) {
    _polysemy = { curated: [] };
  }
  return _polysemy;
}

// ---------------- 词书下拉 / 控件 ----------------
function _renderBookSelect() {
  const sel = document.getElementById('vocab-book');
  if (!sel) return;
  const options = [
    `<option value="cet4">CET-4 四级（3849 词）</option>`,
    `<option value="cet6">CET-6 六级（5407 词）</option>`,
    ..._customBooks.map((b) =>
      `<option value="${escapeHtml(CUSTOM_PREFIX + b.id)}">我的词书 · ${escapeHtml(b.name)}（${Number(b.count) || 0} 词）</option>`),
  ];
  sel.innerHTML = options.join('');
  sel.value = _book;
  const delBtn = document.getElementById('vocab-delete-btn');
  if (delBtn) delBtn.classList.toggle('hidden', !_book.startsWith(CUSTOM_PREFIX));
}

function _renderStats(now) {
  if (!_state) return;
  const stats = vocabStats(_state, _words, now);
  const usedToday = _state.daily.date === todayKey(now) ? _state.daily.newCount : 0;
  const remainingNew = Math.max(0, DAILY_NEW_LIMIT - usedToday);
  _setText('vocab-stat-due', stats.due);
  _setText('vocab-stat-new', remainingNew);
  _setText('vocab-stat-learned', stats.learned);
  _setText('vocab-stat-mastered', stats.mastered);
  _setText('side-vocab-due', stats.due);
  _setText('side-vocab-learned', stats.learned);
  const note = document.getElementById('side-vocab-note');
  if (note) {
    note.textContent = `${_bookLabel(_book)} · 今日新词剩余 ${remainingNew} 个 · 共 ${stats.total} 词`;
  }
}

// ---------------- 学习卡片 ----------------
function _renderCard(item) {
  const card = document.getElementById('vocab-card');
  if (!card) return;
  const w = item.word;
  const trans = String(w.t || '').replace(/\n+/g, '  ·  ');
  const label = item.mode === 'new' ? '新词' : '复习';
  const p = _state && _state.progress[w.w];
  const remain = _session ? _session.queue : [];
  const rCount = remain.filter((it) => it.mode === 'review').length;
  const nCount = remain.filter((it) => it.mode === 'new').length;
  const meta = p ? `稳定度 ${p.stability} 天 · 难度 ${p.difficulty}` : '';
  card.innerHTML = `
    <div class="vocab-card-head">
      <span class="tag ${item.mode === 'new' ? 'tag-accent' : ''}">${label}</span>
      <span class="footnote">剩余复习 ${rCount} · 剩余新词 ${nCount}${meta ? ' · ' + escapeHtml(meta) : ''}</span>
    </div>
    <div class="vocab-word">${escapeHtml(w.w)}</div>
    ${w.p ? `<div class="vocab-phonetic">/${escapeHtml(w.p)}/</div>` : ''}
    <div class="vocab-trans">${escapeHtml(trans)}</div>
    <div class="vocab-actions">
      <button type="button" class="btn btn-ghost btn-sm vocab-grade-again" onclick="vocabGrade('again')">重来</button>
      <button type="button" class="btn btn-ghost btn-sm vocab-grade-hard" onclick="vocabGrade('hard')">困难</button>
      <button type="button" class="btn btn-primary btn-sm vocab-grade-good" onclick="vocabGrade('good')">良好</button>
      <button type="button" class="btn btn-ghost btn-sm vocab-grade-easy" onclick="vocabGrade('easy')">简单</button>
    </div>
    <p class="footnote mt-2">重来 → 10 分钟后再练；困难 / 良好 / 简单 → 按记忆稳定度计算间隔（目标记住率 90%）</p>`;
}

function _renderDone() {
  const card = document.getElementById('vocab-card');
  if (!card || !_state) return;
  const now = Date.now();
  const stats = vocabStats(_state, _words, now);
  const usedToday = _state.daily.date === todayKey(now) ? _state.daily.newCount : 0;
  const remainingNew = Math.max(0, DAILY_NEW_LIMIT - usedToday);
  const hint = remainingNew > 0
    ? '当前没有到期复习，新词额度也已完成；可以再来一组新词或做自测。'
    : '今日新词额度（20 个）已用完，到期的复习会按稳定度自动出现，明天再来即可。';
  card.innerHTML = `<div class="vocab-done">
    <div class="vocab-done-title">今日任务完成 🎉</div>
    <p class="text-sm text-slate-500">${escapeHtml(_bookLabel(_book))} 已学 ${stats.learned} / ${stats.total} 词，已掌握 ${stats.mastered} 个，待复习 ${stats.due} 个。</p>
    <p class="footnote mt-1">${escapeHtml(hint)}</p>
    <div class="mt-3 flex flex-wrap justify-center gap-2">
      <button type="button" class="btn btn-ghost btn-sm" onclick="vocabSetView('quiz')">来一组自测</button>
      <button type="button" class="btn btn-quiet btn-sm" onclick="vocabExtraNew()">再学一组新词</button>
    </div>
  </div>`;
}

function _startSession() {
  _state = loadVocabState(currentUser(), _book);
  _session = buildStudyQueue(_words, _state, Date.now(), {
    newLimit: DAILY_NEW_LIMIT,
    reviewLimit: DAILY_REVIEW_LIMIT,
  });
  _quiz = null;
  _nextFromSession();
}

function _nextFromSession() {
  const now = Date.now();
  _state = loadVocabState(currentUser(), _book);
  _renderStats(now);
  if (_session && _session.queue.length) {
    _current = _session.queue.shift();
    _renderCard(_current);
    return;
  }
  // 队列耗尽：重建一次（可能还有剩余新词额度，或到期复习未完成）
  const rebuilt = buildStudyQueue(_words, _state, now, {
    newLimit: DAILY_NEW_LIMIT,
    reviewLimit: DAILY_REVIEW_LIMIT,
  });
  _session = rebuilt;
  if (rebuilt.queue.length) {
    _current = rebuilt.queue.shift();
    _renderCard(_current);
    return;
  }
  _current = null;
  _renderDone();
}

export function vocabGrade(grade) {
  if (!_current || !_state) return;
  if (!['again', 'hard', 'good', 'easy'].includes(grade)) return;
  const word = _current.word;
  _state = applyGrade(_state, word.w, grade, Date.now());
  saveVocabState(_state, currentUser());
  if (grade === 'again' || grade === 'hard') _recordMistake(word.w, grade);
  _nextFromSession();
}

// ---------------- 自测（五种题型） ----------------
function _shuffle(items) {
  for (let i = items.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [items[i], items[j]] = [items[j], items[i]];
  }
  return items;
}

function _quizPool() {
  const withT = _words.filter((w) => w.w && w.t);
  const learned = withT.filter((w) => _state && _state.progress[w.w]);
  return learned.length >= 4 ? learned : withT;
}

function _pickQuizWord(pool) {
  const list = Array.isArray(pool) && pool.length ? pool : _quizPool();
  if (!list.length) return null;
  return list[Math.floor(Math.random() * list.length)];
}

function _buildPolysemyQuiz() {
  // 只用人工精选的熟词生义条目（确实「熟词偏义」的词才考，不按每个单词硬造）
  const curated = Array.isArray(_polysemy && _polysemy.curated) ? _polysemy.curated : [];
  if (!curated.length) return null;
  const entry = curated[Math.floor(Math.random() * curated.length)];
  if (!entry || !entry.w || !entry.rare || !entry.common) return null;
  const options = [
    { key: entry.w, text: entry.rare, correct: true },
    { key: entry.w, text: entry.common, correct: false },
  ];
  const seen = new Set([entry.rare, entry.common]);
  let guard = 0;
  while (options.length < 4 && guard < 80) {
    guard += 1;
    const other = curated[Math.floor(Math.random() * curated.length)];
    if (!other || other.w === entry.w) continue;
    const candidate = Math.random() < 0.75 ? other.rare : other.common;
    if (!candidate || seen.has(candidate)) continue;
    seen.add(candidate);
    options.push({ key: other.w, text: candidate, correct: false });
  }
  _shuffle(options);
  return {
    type: 'polysemy',
    word: entry.w,
    common: entry.common,
    rare: entry.rare,
    example: entry.example || '',
    options,
    picked: null,
  };
}

function _newQuiz() {
  _quiz = null;
  if (_quizType === 'polysemy') {
    _quiz = _buildPolysemyQuiz();
    if (_quiz) return;
  }
  let type = _quizType;
  if (type === 'polysemy') type = 'choice';
  if (type === 'spelling') {
    const word = _pickQuizWord();
    if (!word) return;
    _quiz = { type: 'spelling', word, answered: false, correct: false };
    return;
  }
  if (type === 'meaning') {
    const word = _pickQuizWord();
    if (!word) return;
    _quiz = { type: 'meaning', word, options: buildMeaningToWordOptions(_words, word, 4), picked: null, answered: false, correct: false };
    return;
  }
  if (type === 'multi') {
    let pool = _quizPool().filter((w) => splitSenses(w.t || '').length >= 2);
    if (!pool.length) pool = _quizPool();
    const word = _pickQuizWord(pool);
    if (!word) return;
    _quiz = {
      type: 'multi', word,
      options: buildMultiMeaningOptions(_words, word, 5),
      selected: [], answered: false, correct: false,
    };
    return;
  }
  const word = _pickQuizWord();
  if (!word) return;
  _quiz = { type: 'choice', word, options: buildQuizOptions(_words, word, 4), picked: null, answered: false, correct: false };
}

function _quizHead(extra) {
  return `<div class="vocab-card-head">
    <span class="tag tag-accent">自测 · ${escapeHtml(extra || QUIZ_LABELS[_quiz.type] || '')}</span>
    <span class="footnote">${escapeHtml(_bookLabel(_book))}</span>
  </div>`;
}

function _quizFoot() {
  return `<div class="mt-4 flex flex-wrap justify-center gap-2">
    <button type="button" class="btn btn-primary btn-sm" onclick="vocabQuizNext()">下一题</button>
    <button type="button" class="btn btn-quiet btn-sm" onclick="vocabSetView(&#39;study&#39;)">返回学习</button>
  </div>`;
}

function _singleOptionsHtml(options, picked) {
  const answered = picked !== null && picked !== undefined;
  return (options || []).map((o, i) => {
    let cls = 'vocab-option';
    if (answered && o.correct) cls += ' vocab-option-correct';
    if (answered && picked === i && !o.correct) cls += ' vocab-option-wrong';
    const text = String(o.text || '').split('\n')[0];
    return `<button type="button" class="${cls}" ${answered ? 'disabled' : ''} onclick="vocabQuizAnswer(${i})">${escapeHtml(text)}</button>`;
  }).join('');
}

function _resultHtml(correct, answerText) {
  if (correct) return '<p class="vocab-quiz-result">✓ 答对了</p>';
  return `<p class="vocab-quiz-result">✗ 正确答案：${escapeHtml(answerText)}（已计入复习）</p>`;
}

function _renderChoiceQuiz(card) {
  const q = _quiz;
  const answered = q.picked !== null;
  card.innerHTML = `
    ${_quizHead()}
    <div class="vocab-word">${escapeHtml(q.word.w)}</div>
    ${q.word.p ? `<div class="vocab-phonetic">/${escapeHtml(q.word.p)}/</div>` : ''}
    <div class="vocab-quiz-options">${_singleOptionsHtml(q.options, q.picked)}</div>
    ${answered ? _resultHtml(q.correct, String(q.word.t || '').split('\n')[0]) : ''}
    ${_quizFoot()}`;
}

function _renderMeaningQuiz(card) {
  const q = _quiz;
  const answered = q.picked !== null;
  const meaning = String(q.word.t || '').replace(/\n+/g, '  ·  ');
  card.innerHTML = `
    ${_quizHead()}
    <div class="vocab-quiz-prompt">${escapeHtml(meaning)}</div>
    <p class="footnote mt-2">下面哪个单词有这个意思？</p>
    <div class="vocab-quiz-options">${_singleOptionsHtml(q.options, q.picked)}</div>
    ${answered ? _resultHtml(q.correct, q.word.w) : ''}
    ${_quizFoot()}`;
}

function _renderPolysemyQuiz(card) {
  const q = _quiz;
  const answered = q.picked !== null;
  // 只展示英文例句（不展示中文翻译，避免直接泄露生义）
  const example = q.example
    ? `<div class="vocab-example">${_highlightWord(q.example, q.word)}</div>`
    : '';
  card.innerHTML = `
    ${_quizHead('熟词生义')}
    <div class="vocab-word">${escapeHtml(q.word)}</div>
    ${example}
    <p class="vocab-poly-common">熟义：${escapeHtml(q.common)}　·　它在下面哪个选项中是「生义」？</p>
    <div class="vocab-quiz-options">${_singleOptionsHtml(q.options, q.picked)}</div>
    ${answered ? _resultHtml(q.correct, q.rare) : ''}
    ${_quizFoot()}`;
}

function _highlightWord(sentence, word) {
  const safe = escapeHtml(sentence);
  const w = String(word || '').trim();
  if (!w) return safe;
  const escaped = w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  try {
    return safe.replace(new RegExp(`\\b(${escaped})\\b`, 'ig'), '<strong>$1</strong>');
  } catch (_) {
    return safe;
  }
}

function _spellingHint(word) {
  const w = String(word || '');
  if (!w) return '';
  const letters = w.replace(/\s/g, '').length;
  return `提示：${w[0] || ''}${' _'.repeat(Math.max(0, letters - 1))}（${letters} 个字母）`;
}

function _renderSpellingQuiz(card) {
  const q = _quiz;
  const answered = q.answered;
  const meaning = String(q.word.t || '').replace(/\n+/g, '  ·  ');
  card.innerHTML = `
    ${_quizHead('拼写')}
    <div class="vocab-trans">${escapeHtml(meaning)}</div>
    ${q.word.p ? `<div class="vocab-phonetic">/${escapeHtml(q.word.p)}/</div>` : ''}
    <div class="vocab-spell-hint">${escapeHtml(_spellingHint(q.word.w))}</div>
    <div class="vocab-spell-row">
      <input id="vocab-spell-input" class="vocab-spell-input" autocomplete="off" autocapitalize="off" spellcheck="false"
        placeholder="输入英文单词" value="${answered ? escapeHtml(q.word.w) : ''}" ${answered ? 'disabled' : ''}
        onkeydown="if(event.key==='Enter'){event.preventDefault();vocabSpellSubmit();}">
      ${answered ? '' : '<button type="button" class="btn btn-primary btn-sm" onclick="vocabSpellSubmit()">提交</button>'}
    </div>
    ${answered ? _resultHtml(q.correct, q.word.w) : ''}
    ${answered ? _quizFoot() : '<div class="mt-4 flex justify-center"><button type="button" class="btn btn-quiet btn-sm" onclick="vocabSetView(&#39;study&#39;)">返回学习</button></div>'}`;
  if (!answered) document.getElementById('vocab-spell-input')?.focus();
}

function _renderMultiQuiz(card) {
  const q = _quiz;
  const answered = q.answered;
  const selected = new Set(q.selected || []);
  const options = q.options.map((o, i) => {
    let cls = 'vocab-option';
    if (answered) {
      if (o.correct) cls += ' vocab-option-correct';
      else if (selected.has(i)) cls += ' vocab-option-wrong';
    } else if (selected.has(i)) {
      cls += ' vocab-option-selected';
    }
    return `<button type="button" class="${cls}" ${answered ? 'disabled' : ''} onclick="vocabMultiToggle(${i})">${escapeHtml(o.text)}</button>`;
  }).join('');
  const answerText = q.options.filter((o) => o.correct).map((o) => o.text).join('、');
  card.innerHTML = `
    ${_quizHead('一词多义（多选）')}
    <div class="vocab-word">${escapeHtml(q.word.w)}</div>
    ${q.word.p ? `<div class="vocab-phonetic">/${escapeHtml(q.word.p)}/</div>` : ''}
    <p class="footnote">选出所有属于这个词的释义（可多选）</p>
    <div class="vocab-quiz-options">${options}</div>
    ${answered ? _resultHtml(q.correct, answerText) : '<div class="mt-3 flex justify-center"><button type="button" class="btn btn-primary btn-sm" onclick="vocabMultiSubmit()">提交答案</button></div>'}
    ${answered ? _quizFoot() : '<div class="mt-3 flex justify-center"><button type="button" class="btn btn-quiet btn-sm" onclick="vocabSetView(&#39;study&#39;)">返回学习</button></div>'}`;
}

function _renderQuiz() {
  const card = document.getElementById('vocab-card');
  if (!card) return;
  if (!_quiz) {
    card.innerHTML = `<p class="text-sm text-slate-500">暂无可用的测验题目（请先加载词库）。</p>${_quizFoot()}`;
    return;
  }
  if (_quiz.type === 'spelling') return _renderSpellingQuiz(card);
  if (_quiz.type === 'multi') return _renderMultiQuiz(card);
  if (_quiz.type === 'polysemy') return _renderPolysemyQuiz(card);
  if (_quiz.type === 'meaning') return _renderMeaningQuiz(card);
  return _renderChoiceQuiz(card);
}

function _recordQuizResult(wordW, correct, type, detail) {
  if (!_state) _state = loadVocabState(currentUser(), _book);
  _state = applyQuizResult(_state, wordW, !!correct, Date.now());
  saveVocabState(_state, currentUser());
  if (!correct) _recordMistake(wordW, type || 'quiz', detail || '');
  _renderStats(Date.now());
}

export function vocabQuizAnswer(index) {
  if (!_quiz || _quiz.answered) return;
  if (_quiz.type === 'multi' || _quiz.type === 'spelling') return;
  if (_quiz.picked !== null) return;
  const options = _quiz.options || [];
  if (!options[index]) return;
  _quiz.picked = index;
  _quiz.answered = true;
  _quiz.correct = !!options[index].correct;
  const wordKey = _quiz.word.w || _quiz.word;
  const detail = _quiz.type === 'polysemy' ? `熟义：${_quiz.common}；生义：${_quiz.rare}` : '';
  _recordQuizResult(wordKey, _quiz.correct, _quiz.type, detail);
  _renderQuiz();
}

export function vocabMultiToggle(index) {
  if (!_quiz || _quiz.type !== 'multi' || _quiz.answered) return;
  if (!_quiz.options[index]) return;
  const list = Array.isArray(_quiz.selected) ? _quiz.selected : [];
  const pos = list.indexOf(index);
  if (pos >= 0) list.splice(pos, 1);
  else list.push(index);
  _quiz.selected = list;
  _renderMultiQuiz(document.getElementById('vocab-card'));
}

export function vocabMultiSubmit() {
  if (!_quiz || _quiz.type !== 'multi' || _quiz.answered) return;
  const selected = new Set(_quiz.selected || []);
  const correctIdx = new Set();
  _quiz.options.forEach((o, i) => { if (o.correct) correctIdx.add(i); });
  const ok = selected.size === correctIdx.size && [...selected].every((i) => correctIdx.has(i));
  _quiz.correct = ok;
  _quiz.answered = true;
  _recordQuizResult(_quiz.word.w, ok, 'multi');
  _renderQuiz();
}

export function vocabSpellSubmit() {
  if (!_quiz || _quiz.type !== 'spelling' || _quiz.answered) return;
  const input = document.getElementById('vocab-spell-input');
  const value = String(input?.value || '').trim().toLowerCase();
  if (!value) return;
  const norm = (s) => String(s || '').trim().toLowerCase().replace(/[’']/g, "'").replace(/\s+/g, ' ');
  const answer = String(_quiz.word.w || '');
  _quiz.correct = norm(value) === norm(answer);
  _quiz.answered = true;
  _recordQuizResult(_quiz.word.w, _quiz.correct, 'spelling');
  _renderQuiz();
}

// ---------------- 三分区视图（学习 / 自测 / 错词本） ----------------
function _applyView() {
  const card = document.getElementById('vocab-card');
  const studySlot = document.getElementById('vocab-study-slot');
  const quizSlot = document.getElementById('vocab-quiz-slot');
  if (card && studySlot && quizSlot) {
    const target = _view === 'quiz' ? quizSlot : studySlot;
    if (card.parentElement !== target) target.appendChild(card);
  }
  document.querySelectorAll('.vocab-view').forEach((el) => {
    el.classList.toggle('hidden', el.id !== `vocab-view-${_view}`);
  });
  document.querySelectorAll('.vocab-subtab').forEach((el) => {
    const active = el.dataset.vocabView === _view;
    el.classList.toggle('active', active);
    el.setAttribute('aria-selected', active ? 'true' : 'false');
  });
  document.querySelectorAll('.vocab-quiz-type').forEach((el) => {
    el.classList.toggle('active', el.dataset.type === _quizType);
  });
}

export function vocabSetView(view) {
  if (!['study', 'quiz', 'mistakes'].includes(view)) return;
  if (view === _view) {
    _applyView();
    return;
  }
  const prev = _view;
  if (view === 'quiz') {
    if (!_state) _state = loadVocabState(currentUser(), _book);
    // 进入自测前把当前卡片放回队首，返回学习时可继续
    if (_current && _session) _session.queue.unshift(_current);
    _current = null;
    _newQuiz();
  } else if (prev === 'quiz') {
    _quiz = null;
  }
  _view = view;
  _applyView();
  if (view === 'study') {
    if (_current) _renderCard(_current);
    else _nextFromSession();
  } else if (view === 'quiz') {
    _renderQuiz();
  } else if (view === 'mistakes') {
    _mistakes = loadMistakeBook(currentUser());
    _renderMistakes();
  }
}

export function vocabSetQuizType(value) {
  if (!QUIZ_TYPES.includes(value)) return;
  _quizType = value;
  try { localStorage.setItem(QUIZ_KEY, value); } catch (_) { /* 忽略 */ }
  // 选中的题型即当前自测题型：在自测页内直接切到新题型并出新题
  if (_view !== 'quiz') {
    vocabSetView('quiz');
    return;
  }
  _newQuiz();
  _renderQuiz();
  _applyView();
}

export function vocabQuizNext() {
  _newQuiz();
  _renderQuiz();
}

/** 兼容旧入口：在「学习 ⇄ 自测」之间切换（新界面用 vocabSetView） */
export function vocabToggleQuiz() {
  vocabSetView(_view === 'quiz' ? 'study' : 'quiz');
}

// ---------------- 错词本 ----------------
function _wordMeaning(word) {
  const key = String(word || '').trim().toLowerCase();
  if (!key) return '';
  const hit = (_words || []).find((x) => x && x.w && x.w.toLowerCase() === key);
  return hit ? String(hit.t || '') : '';
}

function _recordMistake(word, type, detail) {
  const w = String(word || '').trim();
  if (!w) return;
  if (!_mistakes) _mistakes = loadMistakeBook(currentUser());
  const meaning = detail || _wordMeaning(w);
  _mistakes = recordMistake(_mistakes, w, meaning, type, Date.now(), { book: _book });
  saveMistakeBook(_mistakes, currentUser());
  _renderMistakes();
}

function _fmtMistakeTime(ts) {
  if (!ts) return '';
  const d = new Date(ts);
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function _renderMistakes() {
  const box = document.getElementById('vocab-mistakes-list');
  if (!box) return;
  if (!_mistakes) _mistakes = loadMistakeBook(currentUser());
  const all = listMistakes(_mistakes, 'all');
  const stats = mistakeBookStats(_mistakes);
  _setText('vocab-mistakes-count', `${all.length} 个词 · ${stats.totalErrors} 次错误`);
  const badge = document.getElementById('vocab-mistakes-badge');
  if (badge) {
    badge.textContent = String(all.length);
    badge.classList.toggle('hidden', all.length === 0);
  }
  const rows = listMistakes(_mistakes, _mistakeFilter);
  if (!rows.length) {
    box.innerHTML = `<p class="text-xs text-slate-500">${all.length
      ? '当前筛选下没有错词。'
      : '还没有错词；卡片选「重来 / 模糊」或自测答错时，会自动记录在这里。'}</p>`;
    return;
  }
  box.innerHTML = rows.slice(0, 200).map((it) => {
    const types = Object.entries(it.byType || {})
      .map(([t, n]) => `${ERROR_LABELS[t] || t}×${n}`).join(' · ');
    const meaning = String(it.meaning || '').replace(/\s+/g, ' ').slice(0, 80);
    return `<div class="vocab-mistake-item">
      <div class="vocab-mistake-main">
        <span class="vocab-mistake-word">${escapeHtml(it.w)}${meaning ? ` <span class="vocab-mistake-meaning">${escapeHtml(meaning)}</span>` : ''}</span>
        <span class="vocab-mistake-meta">${escapeHtml(types)}${it.lastTime ? ' · ' + escapeHtml(_fmtMistakeTime(it.lastTime)) : ''}</span>
      </div>
      <button type="button" class="btn btn-quiet btn-xs" onclick="vocabRemoveMistake(${jsStr(it.w)})">移出</button>
    </div>`;
  }).join('');
}

export function vocabSetMistakeFilter(value) {
  _mistakeFilter = (value === 'all' || ERROR_LABELS[value]) ? value : 'all';
  _renderMistakes();
}

export function vocabRemoveMistake(word) {
  if (!_mistakes) _mistakes = loadMistakeBook(currentUser());
  _mistakes = removeMistake(_mistakes, word);
  saveMistakeBook(_mistakes, currentUser());
  _renderMistakes();
}

export function vocabClearMistakes() {
  if (!confirm('确定清空当前账号的错词本吗？')) return;
  _mistakes = createMistakeBook();
  saveMistakeBook(_mistakes, currentUser());
  _renderMistakes();
}

// ---------------- 词书管理（内置 + 自定义导入） ----------------
export function vocabSwitchBook(book) {
  if (!BOOK_META[book] && !(book && book.startsWith(CUSTOM_PREFIX))) return;
  _book = book;
  try { localStorage.setItem(BOOK_KEY, book); } catch (_) { /* 忽略 */ }
  _state = null;
  refreshVocabPanel();
}

export function vocabExtraNew() {
  _state = loadVocabState(currentUser(), _book);
  _state = { ..._state, daily: { date: '', newCount: 0 } };
  saveVocabState(_state, currentUser());
  _quiz = null;
  _session = buildStudyQueue(_words, _state, Date.now(), {
    newLimit: DAILY_NEW_LIMIT,
    reviewLimit: DAILY_REVIEW_LIMIT,
  });
  _renderStats(Date.now());
  if (_session.queue.length) {
    _current = _session.queue.shift();
    _renderCard(_current);
  } else {
    _renderDone();
  }
}

export async function vocabImportFile(event) {
  const input = event && event.target;
  const file = input && input.files && input.files[0];
  if (!file) return;
  try {
    if (!_hasToken()) {
      _msg('请先登录后导入自定义词书');
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      _msg('词书文件过大（上限 2MB）');
      return;
    }
    const form = new FormData();
    form.append('file', file);
    _msg('正在导入词书…');
    const resp = await fetch('/api/vocab/books', { method: 'POST', body: form });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
    const meta = data.book || {};
    _words = [];
    _wordsBook = '';
    _polysemy = null;
    await _loadCustomBooks();
    _book = `${CUSTOM_PREFIX}${meta.id}`;
    try { localStorage.setItem(BOOK_KEY, _book); } catch (_) { /* 忽略 */ }
    _msg(`已导入《${meta.name}》（${meta.count} 词），已切换到该词书`);
    await refreshVocabPanel();
  } catch (e) {
    _msg('导入失败：' + (e.message || String(e)));
  } finally {
    if (input) input.value = '';
  }
}

export async function vocabDeleteBook() {
  if (!_book.startsWith(CUSTOM_PREFIX)) return;
  const id = _book.slice(CUSTOM_PREFIX.length);
  const meta = _customBooks.find((b) => b.id === id);
  if (!confirm(`确定删除自定义词书《${meta ? meta.name : id}》吗？`)) return;
  try {
    const resp = await fetch(`/api/vocab/books/${encodeURIComponent(id)}`, { method: 'DELETE' });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
    _words = [];
    _wordsBook = '';
    _book = 'cet4';
    try { localStorage.setItem(BOOK_KEY, _book); } catch (_) { /* 忽略 */ }
    _msg('词书已删除');
    _customBooks = await _loadCustomBooks();
    await refreshVocabPanel();
  } catch (e) {
    _msg('删除失败：' + (e.message || String(e)));
  }
}

export function vocabReload() {
  _words = [];
  _wordsBook = '';
  _polysemy = null;
  _state = null;
  refreshVocabPanel();
}

export async function refreshVocabPanel() {
  const card = document.getElementById('vocab-card');
  if (!card) return;
  _book = _savedBook();
  _quizType = _savedQuizType();
  _view = 'study';
  _quiz = null;
  _applyView();
  await _loadCustomBooks();
  if (_book.startsWith(CUSTOM_PREFIX)) {
    const exists = _customBooks.some((b) => `${CUSTOM_PREFIX}${b.id}` === _book);
    if (!exists) {
      _book = 'cet4';
      try { localStorage.setItem(BOOK_KEY, _book); } catch (_) { /* 忽略 */ }
    }
  }
  _renderBookSelect();
  _state = loadVocabState(currentUser(), _book);
  if (!(_wordsBook === _book && _words.length)) {
    card.innerHTML = '<p class="text-sm text-slate-500">正在加载词库…</p>';
  }
  try {
    await Promise.all([_loadWords(_book), _loadPolysemy()]);
  } catch (e) {
    card.innerHTML = `<p class="text-sm text-rose-400">词库加载失败：${escapeHtml(e.message || String(e))}</p>`;
    return;
  }
  if (_wordsBook !== _book) return; // 加载期间切换了词书
  _mistakes = loadMistakeBook(currentUser());
  _renderMistakes();
  _view = 'study';
  _applyView();
  _startSession();
}

Object.assign(window, {
  refreshVocabPanel,
  vocabGrade,
  vocabSwitchBook,
  vocabReload,
  vocabExtraNew,
  vocabSetView,
  vocabToggleQuiz,
  vocabQuizAnswer,
  vocabQuizNext,
  vocabSetQuizType,
  vocabMultiToggle,
  vocabMultiSubmit,
  vocabSpellSubmit,
  vocabImportFile,
  vocabDeleteBook,
  vocabSetMistakeFilter,
  vocabRemoveMistake,
  vocabClearMistakes,
});

(function initVocabControls() {
  _book = _savedBook();
  _quizType = _savedQuizType();
  const sel = document.getElementById('vocab-book');
  if (sel) sel.value = _book;
  _applyView();
})();
