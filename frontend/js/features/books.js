/**
 * @file 我的书架 — 上传电子书、查看处理进度、选择知识范围
 * @module features/books
 *
 * 书籍只对上传者可见；解析/向量化在服务端后台进行。
 * 本模块只操作 UI 与 localStorage，检索逻辑由后端 KnowledgeRouter 完成。
 */
import { escapeHtml, jsStr } from '../core/render.js';
import { showSkeleton, showToast, openModal, closeModal } from '../components/ui.js';
import {
  getKnowledgeScope,
  saveKnowledgeScope,
  pruneKnowledgeScope,
  removeBookFromScope,
} from '../core/knowledgeScope.js';

let _books = [];
let _majors = [];
const _conceptsByBook = {};  // book_id -> 知识点候选（/api/books/{id}/concepts，懒加载缓存）
const _expandedConcepts = new Set();  // 已展开全部知识点的 book_id
let _pollTimer = null;
let _maxMb = 200;
let _ocrMode = 'auto';
let _formats = ['PDF', 'Word', 'TXT', 'Markdown', 'EPUB'];
let _modalOpen = false;

// 专业列表接口不可用时的兜底展示，保证选择器始终可操作
const FALLBACK_MAJORS = [
  { id: 'cs', name: '计算机科学' },
  { id: 'math', name: '高等数学' },
  { id: 'physics', name: '大学物理' },
  { id: 'econ', name: '经济学' },
];

const ALLOWED_EXT = ['.pdf', '.docx', '.txt', '.md', '.markdown', '.epub'];
const STATUS_META = {
  pending: ['排队中', 'info'],
  parsing: ['解析中', 'info'],
  embedding: ['向量化', 'warning'],
  ready: ['可用', 'success'],
  failed: ['失败', 'danger'],
  needs_reindex: ['待重建', 'warning'],
};

function _loggedIn() {
  return !!(localStorage.getItem('cm_token') && localStorage.getItem('cm_user'));
}

function _msg(text, ok = false) {
  const el = document.getElementById('books-msg');
  if (!el) return;
  el.textContent = text;
  el.className = ok ? 'msg-ok mb-3' : 'msg-err mb-3';
  el.classList.remove('hidden');
}

function _clearMsg() {
  document.getElementById('books-msg')?.classList.add('hidden');
}

function _fmtSize(bytes) {
  const n = Number(bytes) || 0;
  if (n >= 1024 * 1024) return (n / 1024 / 1024).toFixed(1) + ' MB';
  if (n >= 1024) return (n / 1024).toFixed(0) + ' KB';
  return n + ' B';
}

function _statusLabel(status) {
  const [label, tone] = STATUS_META[status] || [status || '未知', 'info'];
  return `<span class="book-status status-${tone}">${escapeHtml(label)}</span>`;
}

function _majorList() {
  return _majors.length ? _majors : FALLBACK_MAJORS;
}

async function _loadMajors() {
  if (_majors.length) return;
  try {
    const resp = await fetch('/api/knowledge/majors');
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();
    if (Array.isArray(data.majors) && data.majors.length) _majors = data.majors;
  } catch (_) {
    // 接口不可用时使用本地兜底列表，不阻塞知识库弹层
  }
}

function _selectedTitles() {
  const scope = getKnowledgeScope();
  return _books.filter(b => b.status === 'ready' && scope.books.includes(b.id));
}

function _scopeLabel() {
  const scope = getKnowledgeScope();
  const names = _majorList()
    .filter(m => scope.majors.includes(m.id))
    .map(m => m.name);
  const titles = _selectedTitles().map(b => `《${b.title}》`);
  return names.concat(titles).join(' + ') || '未选择';
}

function _updateHeader() {
  const btn = document.getElementById('btn-books');
  const count = document.getElementById('books-count');
  if (btn) btn.title = '知识范围：' + _scopeLabel();
  if (!count) return;
  const scope = getKnowledgeScope();
  const n = scope.majors.length + (_loggedIn() ? _selectedTitles().length : 0);
  if (n > 0) {
    count.textContent = String(n);
    count.classList.remove('hidden');
  } else {
    count.classList.add('hidden');
  }
}

function _renderScope() {
  const box = document.getElementById('books-scope');
  if (!box) return;
  const scope = getKnowledgeScope();
  const rows = _majorList().map(m => {
    const stat = m.nodes ? `${m.nodes} 节点 · ${m.documents || 0} 篇片段` : '';
    return `
      <label class="books-check">
        <input type="checkbox" ${scope.majors.includes(m.id) ? 'checked' : ''}
               onchange="toggleMajorScope(${jsStr(m.id)}, this.checked)">
        <span class="books-check-text">
          <strong>${escapeHtml(m.name)}</strong>
          ${stat ? `<span class="footnote">${escapeHtml(stat)}</span>` : ''}
        </span>
      </label>`;
  }).join('');
  box.innerHTML = `
    <div class="books-scope-row books-majors">
      <div class="books-majors-head">
        <span class="eyebrow">专业知识库（可多选）</span>
        <span class="book-scope-note">当前：${escapeHtml(_scopeLabel())}</span>
      </div>
      ${rows}
    </div>`;
}

function _renderBooks() {
  const box = document.getElementById('book-list');
  if (!box) return;
  const scope = getKnowledgeScope();
  const formats = _formats.join(' / ');

  if (!_loggedIn()) {
    box.innerHTML = `
      <div class="books-empty">
        <p>登录后可以上传自己的 PDF / Word / 电子书，和专业知识库一起检索。</p>
        <button class="btn btn-primary btn-sm mt-2" onclick="openLogin()">登录</button>
      </div>`;
    _updateUploadHint(formats);
    return;
  }

  if (!_books.length) {
    box.innerHTML = `
      <div class="books-empty">
        <p>书架还是空的。上传一本教材或笔记，它会成为本次对话的检索范围。</p>
        <p class="footnote mt-1">支持 ${escapeHtml(formats)}，单文件 ≤ ${_maxMb}MB。</p>
      </div>`;
    _updateUploadHint(formats);
    return;
  }

  const rows = _books.map(book => {
    const selected = scope.books.includes(book.id);
    const ready = book.status === 'ready';
    const progress = Math.max(0, Math.min(100, Number(book.progress) || 0));
    const processing = ['pending', 'parsing', 'embedding'].includes(book.status);
    const canReindex = ['failed', 'needs_reindex'].includes(book.status);
    // 知识点候选（章节标题 + 高频术语）：默认显示前 6 个，可展开查看全部；点击直接向 AI 提问
    const allConcepts = _conceptsByBook[book.id] || [];
    const expanded = _expandedConcepts.has(book.id);
    const concepts = expanded ? allConcepts : allConcepts.slice(0, 6);
    const toggleConcepts = allConcepts.length > 6
      ? `<button type="button" class="tool-link book-concepts-toggle"
            onclick="event.preventDefault();event.stopPropagation();toggleBookConcepts(${jsStr(book.id)})">
            ${expanded ? '收起' : `展开全部 ${allConcepts.length} 个知识点`}</button>`
      : '';
    const conceptChips = ready && allConcepts.length
      ? `<div class="book-concepts">
          <span class="footnote">知识点（${allConcepts.length}）</span>
          ${concepts.map(c => `<button type="button" class="graph-chip"
              onclick="event.preventDefault();event.stopPropagation();askBookConcept(${jsStr(c.name)})"
              title="${c.kind === 'chapter' ? '章节' : '术语'} · 向 AI 提问「${escapeHtml(c.name)}」">${escapeHtml(c.name)}</button>`).join('')}
          ${toggleConcepts}
        </div>`
      : '';
    return `
      <label class="book-item ${selected ? 'selected' : ''} ${ready ? '' : 'disabled'}">
        <input type="checkbox" ${selected ? 'checked' : ''} ${ready ? '' : 'disabled'}
               onchange="toggleBookScope(${jsStr(book.id)}, this.checked)">
        <div class="book-main">
          <div class="book-title">
            ${escapeHtml(book.title || book.filename || '未命名')}
            <span class="book-format">${escapeHtml(book.format || '')}</span>
            ${_statusLabel(book.status)}
          </div>
          <div class="book-meta">
            ${escapeHtml(book.filename || '')} · ${_fmtSize(book.size)} · ${Number(book.chunk_count) || 0} 片
          </div>
          ${conceptChips}
          ${processing ? `<div class="book-bar"><span style="width:${progress}%"></span></div>
            <div class="book-meta">处理中 ${progress}%</div>` : ''}
          ${book.error ? `<div class="book-error">${escapeHtml(book.error)}</div>` : ''}
        </div>
        <div class="book-actions">
          ${canReindex ? `<button class="btn btn-ghost btn-xs" onclick="event.preventDefault();event.stopPropagation();reindexBook(${jsStr(book.id)})">重建索引</button>` : ''}
          <button class="btn btn-quiet btn-xs" onclick="event.preventDefault();event.stopPropagation();deleteBook(${jsStr(book.id)})">
            <svg class="cm-icon cm-icon-sm" aria-hidden="true"><use href="#i-trash"></use></svg>删除
          </button>
        </div>
      </label>`;
  }).join('');

  box.innerHTML = `
    <div class="book-list-head">
      <span class="eyebrow">我的书架</span>
      <span class="footnote">${_books.length} 本 · 仅自己可见</span>
    </div>
    <div class="book-items">${rows}</div>`;
  _updateUploadHint(formats);
}

function _updateUploadHint(formats) {
  const hint = document.getElementById('books-upload-hint');
  if (hint) {
    const ocr = _ocrMode === 'off' ? '' : '；扫描版 PDF 自动本地 OCR';
    hint.textContent = `支持 ${formats}，单文件 ≤ ${_maxMb}MB${ocr}`;
  }
  const btn = document.getElementById('book-upload-btn');
  if (btn) {
    btn.disabled = !_loggedIn();
    btn.title = _loggedIn() ? '上传电子书' : '请先登录';
  }
}

function _schedulePoll() {
  clearTimeout(_pollTimer);
  if (!_modalOpen) return;
  if (_books.some(b => ['pending', 'parsing', 'embedding'].includes(b.status))) {
    _pollTimer = setTimeout(() => refreshBooks({ silent: true }), 2000);
  }
}

export async function openBooks() {
  _modalOpen = true;
  openModal('books-modal');
  _clearMsg();
  await _loadMajors();
  _renderScope();
  _renderBooks();
  _updateHeader();
  refreshBooks({ silent: true });
}

export function closeBooks() {
  _modalOpen = false;
  clearTimeout(_pollTimer);
  closeModal('books-modal');
}

/** 确认当前知识范围：勾选时已即时保存，这里提示并关闭弹层。 */
export function confirmScope() {
  showToast('知识范围：' + _scopeLabel(), 'success', 2000);
  _notifyScopeChanged();
  closeBooks();
}

/** 通知练一练 / 图谱按新的知识范围刷新（专业变化会改变可选题目与图谱）。 */
function _notifyScopeChanged() {
  window.dispatchEvent(new CustomEvent('cm:scope-changed'));
}

/** 拉取已就绪书籍的知识点候选（失败不影响书架展示；结果按 book_id 缓存）。 */
async function _loadBookConcepts() {
  const readyIds = _books.filter(b => b.status === 'ready').map(b => b.id);
  const alive = new Set(readyIds);
  Object.keys(_conceptsByBook).forEach(id => { if (!alive.has(id)) delete _conceptsByBook[id]; });
  const missing = readyIds.filter(id => !_conceptsByBook[id]);
  await Promise.all(missing.map(async (id) => {
    try {
      const resp = await fetch(`/api/books/${encodeURIComponent(id)}/concepts`);
      if (!resp.ok) return;
      const data = await resp.json();
      _conceptsByBook[id] = Array.isArray(data.concepts) ? data.concepts : [];
    } catch (_) { /* 知识点抽取是增强功能，失败时书架照常可用 */ }
  }));
}

/** 点击书架的知识点标签：关闭弹层并带着该知识点去对话提问。 */
export function askBookConcept(name) {
  const concept = String(name || '').trim();
  if (!concept) return;
  closeBooks();
  window.switchTab?.('chat');
  window.sendQuick?.(`请结合我书架里的内容讲解「${concept}」：它是什么、关键性质，以及一个常见易错点。`);
}

/** 展开 / 收起某本书的全部知识点（弹层内共 7 个以上才显示切换按钮）。 */
export function toggleBookConcepts(bookId) {
  if (_expandedConcepts.has(bookId)) _expandedConcepts.delete(bookId);
  else _expandedConcepts.add(bookId);
  _renderBooks();
}

export async function refreshBooks({ silent = false } = {}) {
  await _loadMajors();
  if (!_loggedIn()) {
    _books = [];
    _renderScope();
    _renderBooks();
    _updateHeader();
    return;
  }
  try {
    if (!silent) showSkeleton(document.getElementById('book-list'), 3);
    const resp = await fetch('/api/books');
    if (resp.status === 401) {
      _books = [];
      if (!silent) _msg('请先登录后再使用我的书架', false);
    } else {
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      _books = Array.isArray(data.books) ? data.books : [];
      _maxMb = Number(data.max_mb) || _maxMb;
      _ocrMode = String(data.ocr?.mode || _ocrMode);
      _formats = Array.isArray(data.supported_formats) && data.supported_formats.length
        ? data.supported_formats : _formats;
      await _loadBookConcepts();
      pruneKnowledgeScope(_books.filter(b => b.status === 'ready').map(b => b.id));
    }
  } catch (e) {
    if (!silent) _msg('读取书架失败：' + (e.message || e), false);
  }
  _renderScope();
  _renderBooks();
  _updateHeader();
  _schedulePoll();
}

export async function handleBookFile(event) {
  const input = event.target;
  const file = input.files && input.files[0];
  if (!file) return;
  if (!_loggedIn()) {
    _msg('请先登录后再上传', false);
    input.value = '';
    return;
  }
  const ext = (file.name.match(/\.[^.]+$/) || [''])[0].toLowerCase();
  if (!ALLOWED_EXT.includes(ext)) {
    _msg(`不支持 ${ext || '该'} 格式，请上传 ${_formats.join(' / ')}`, false);
    input.value = '';
    return;
  }
  if (file.size > _maxMb * 1024 * 1024) {
    _msg(`文件超过 ${_maxMb}MB 上限`, false);
    input.value = '';
    return;
  }

  const form = new FormData();
  form.append('file', file, file.name);
  const btn = document.getElementById('book-upload-btn');
  if (btn) btn.disabled = true;
  _msg('正在上传…', true);
  try {
    const resp = await fetch('/api/books', { method: 'POST', body: form });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
    _msg('已上传，正在后台解析与向量化；完成后可在列表中勾选。', true);
    await refreshBooks({ silent: true });
    _schedulePoll();
  } catch (e) {
    _msg('上传失败：' + (e.message || e), false);
  } finally {
    input.value = '';
    if (btn) btn.disabled = false;
  }
}

export function toggleMajorScope(majorId, checked) {
  const scope = getKnowledgeScope();
  const majors = checked
    ? [...new Set([...scope.majors, majorId])]
    : scope.majors.filter(id => id !== majorId);
  const saved = saveKnowledgeScope({ majors, books: scope.books });
  if (!checked && saved.majors.length === 0 && saved.books.length === 0) {
    _msg('至少保留一个知识范围：请勾选一个专业或一本可用书籍', false);
  }
  _renderScope();
  _updateHeader();
  _notifyScopeChanged();
}

export function toggleBookScope(bookId, checked) {
  const scope = getKnowledgeScope();
  const books = checked
    ? [...new Set([...scope.books, bookId])]
    : scope.books.filter(id => id !== bookId);
  saveKnowledgeScope({ majors: scope.majors, books });
  _renderScope();
  _renderBooks();
  _updateHeader();
}

export async function deleteBook(bookId) {
  if (!confirm('删除后本书的切片与向量索引都会清除，确定吗？')) return;
  try {
    const resp = await fetch(`/api/books/${encodeURIComponent(bookId)}`, { method: 'DELETE' });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
    removeBookFromScope(bookId);
    delete _conceptsByBook[bookId];
    _msg('已删除', true);
    await refreshBooks({ silent: true });
  } catch (e) {
    _msg('删除失败：' + (e.message || e), false);
  }
}

export async function reindexBook(bookId) {
  try {
    const resp = await fetch(`/api/books/${encodeURIComponent(bookId)}/reindex`, { method: 'POST' });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
    delete _conceptsByBook[bookId];
    _msg('已开始重建索引…', true);
    await refreshBooks({ silent: true });
    _schedulePoll();
  } catch (e) {
    _msg('重建失败：' + (e.message || e), false);
  }
}

// 供 HTML 内联事件使用；同时在 app.js 登录/退出后刷新
Object.assign(window, {
  openBooks,
  closeBooks,
  confirmScope,
  refreshBooks,
  handleBookFile,
  toggleMajorScope,
  toggleBookScope,
  deleteBook,
  reindexBook,
  askBookConcept,
  toggleBookConcepts,
});
