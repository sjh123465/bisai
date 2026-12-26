/**
 * @file 应用主入口：认证 / Tab 切换 / SSE 对话 / 代码面板 / 多模态 / 初始化
 * @module app
 */
import { API } from './core/env.js';
import { addMessage, updateMessage, jsStr, escapeHtml, formatChatTime } from './core/render.js';
import { llmHeaders, hasLLMSettings } from './core/llmSettings.js';
import { getWeakPoints } from './core/localStore.js';
import { getScopedHotConcepts } from './features/knowledgeExamples.js';
import { loadChatMessages, appendChatMessage, clearChatMessages } from './core/chatStore.js';
import { uploadStore } from './state/store.js';
import {
  sendMessage,
  sendPrompt,
  sendQuick,
  startFromCard,
  trackTopics,
  clearTopics,
  hideWelcome,
  isChatStreaming,
  setChatHistory,
  clearChatHistory,
} from './features/chat.js';
// 设置窗口与班级/作业 UI 通过 window 暴露内联事件入口
import './features/settings.js';
import './features/books.js';
import './features/classroom.js';
import './features/org.js';
import './features/profile.js';
import './features/review.js';
import './features/vocab.js';
import { loadGraph } from './features/graph.js';
import { loadTeacher } from './features/analytics.js';
import { loadExamConcepts } from './features/exam.js';
// 语音模块只注册 window.toggleVoiceInput（由 HTML 内联 onclick 调用），无需命名导入
import './features/voice.js';
import { showToast, openModal, closeModal } from './components/ui.js';

// ---------- 主题：深色 / 浅色（localStorage 优先，其次跟随系统） ----------
const THEME_KEY = 'cm_theme';
let _chatExamplesToken = 0;

function _preferredTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved === 'dark' || saved === 'light') return saved;
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function applyTheme(theme) {
  const mode = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.setAttribute('data-theme', mode);
  const label = document.getElementById('theme-label');
  if (label) label.textContent = mode === 'dark' ? '浅色' : '深色';
  document.querySelector('#btn-theme use')?.setAttribute('href', mode === 'dark' ? '#i-sun' : '#i-moon');
  document.querySelector('meta[name="theme-color"]')
    ?.setAttribute('content', mode === 'dark' ? '#161513' : '#F6F2E9');
}

function toggleTheme() {
  const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  localStorage.setItem(THEME_KEY, next);
  applyTheme(next);
}

applyTheme(_preferredTheme());
window.toggleTheme = toggleTheme;

// 教学交互模式：直接讲解 / 苏格拉底阶梯 / 教回模式 + 迁移式学习情境（类比 / 迁移 / 应试 / 项目），只存浏览器
const _socraticToggle = document.getElementById('socratic-toggle');
const _teachbackToggle = document.getElementById('teachback-toggle');
const _transferSelect = document.getElementById('transfer-mode');
const _hintGroup = document.getElementById('hint-level-group');
const _TRANSFER_MODES = ['analogy', 'transfer', 'exam', 'project'];

function refreshChatModeUI() {
  const socratic = !!_socraticToggle?.checked;
  _hintGroup?.classList.toggle('hidden', !socratic);
  _hintGroup?.classList.toggle('flex', socratic);
  const level = Number(localStorage.getItem('cm_hint_level') || 1);
  document.querySelectorAll('.hint-chip').forEach(b => {
    b.classList.toggle('active', Number(b.dataset.hint) === level);
  });
  // 选中迁移情境时高亮，提醒当前不是默认的「直接讲解」
  _transferSelect?.classList.toggle('transfer-active', !!usableTransferMode(_transferSelect.value));
}

function usableTransferMode(value) {
  return _TRANSFER_MODES.includes(value) ? value : '';
}

function currentChatMode() {
  if (_teachbackToggle?.checked) return 'teach_back';
  if (_socraticToggle?.checked) return 'socratic';
  return usableTransferMode(_transferSelect?.value || '') || 'direct';
}

/** 选择迁移学习情境：与苏格拉底 / 教回互斥（同一时刻只用一种教学模式）。 */
function setTransferMode(value) {
  const mode = usableTransferMode(value);
  if (_transferSelect) _transferSelect.value = mode;
  if (mode) {
    if (_socraticToggle) {
      _socraticToggle.checked = false;
      localStorage.setItem('cm_socratic', '0');
    }
    if (_teachbackToggle) {
      _teachbackToggle.checked = false;
      localStorage.setItem('cm_teachback', '0');
    }
    localStorage.setItem('cm_transfer_mode', mode);
  } else {
    localStorage.removeItem('cm_transfer_mode');
  }
  refreshChatModeUI();
}

function currentHintLevel() {
  const level = Number(localStorage.getItem('cm_hint_level') || 1);
  return Number.isFinite(level) ? Math.min(4, Math.max(1, level)) : 1;
}

function setHintLevel(level) {
  const n = Math.min(4, Math.max(1, Number(level) || 1));
  localStorage.setItem('cm_hint_level', String(n));
  refreshChatModeUI();
}

if (_socraticToggle) {
  _socraticToggle.checked = localStorage.getItem('cm_socratic') === '1';
  _socraticToggle.addEventListener('change', () => {
    localStorage.setItem('cm_socratic', _socraticToggle.checked ? '1' : '0');
    if (_socraticToggle.checked) {
      if (_teachbackToggle) {
        _teachbackToggle.checked = false;
        localStorage.setItem('cm_teachback', '0');
      }
      if (_transferSelect) {
        _transferSelect.value = '';
        localStorage.removeItem('cm_transfer_mode');
      }
    }
    refreshChatModeUI();
  });
}

if (_teachbackToggle) {
  _teachbackToggle.checked = localStorage.getItem('cm_teachback') === '1';
  _teachbackToggle.addEventListener('change', () => {
    localStorage.setItem('cm_teachback', _teachbackToggle.checked ? '1' : '0');
    if (_teachbackToggle.checked) {
      if (_socraticToggle) {
        _socraticToggle.checked = false;
        localStorage.setItem('cm_socratic', '0');
      }
      if (_transferSelect) {
        _transferSelect.value = '';
        localStorage.removeItem('cm_transfer_mode');
      }
    }
    refreshChatModeUI();
  });
}

// 初始化：恢复迁移学习情境；它同样与苏格拉底 / 教回互斥（同一时刻只用一种教学模式）
if (_transferSelect) {
  const savedTransfer = usableTransferMode(localStorage.getItem('cm_transfer_mode') || '');
  _transferSelect.value = savedTransfer;
  if (savedTransfer) {
    if (_socraticToggle) _socraticToggle.checked = false;
    if (_teachbackToggle) _teachbackToggle.checked = false;
    localStorage.setItem('cm_socratic', '0');
    localStorage.setItem('cm_teachback', '0');
  }
}

// 历史状态可能同时打开两种模式；初始化时统一为互斥，避免“界面显示苏格拉底、实际按教回发送”
if (_socraticToggle?.checked && _teachbackToggle?.checked) {
  _socraticToggle.checked = false;
  localStorage.setItem('cm_socratic', '0');
}
refreshChatModeUI();

/** 首次使用引导：展示三步说明，关闭后不再出现。 */
function dismissOnboarding() {
  localStorage.setItem('cm_onboarded', '1');
  document.getElementById('onboarding-strip')?.setAttribute('hidden', '');
}

if (localStorage.getItem('cm_onboarded') !== '1') {
  document.getElementById('onboarding-strip')?.removeAttribute('hidden');
}

Object.assign(window, { currentChatMode, currentHintLevel, setHintLevel, setTransferMode, dismissOnboarding });

  marked.setOptions({
    breaks: true,
    gfm: true,
  });

  function _removeRenderedChat() {
    document.querySelectorAll('#chat-messages .chat-msg-wrap, #chat-messages .cm-status-summary').forEach(el => el.remove());
  }

  function _renderStoredMessage(msg) {
    const wrap = addMessage(
      msg.role,
      msg.role === 'assistant' ? '' : msg.content,
      false,
      formatChatTime(msg.time),
    );    if (msg.role === 'assistant') updateMessage(wrap, msg.content, false);
  }

  /** 切换/恢复当前账号的本地对话；greeting 只在新账号没有任何历史时写入。 */
  function reloadChatForCurrentUser({ greeting = '' } = {}) {
    const box = document.getElementById('chat-messages');
    const welcome = document.getElementById('chat-welcome');
    if (!box) return;
    // 切换账号/重渲染历史时，清掉上一条实时提问，避免历史消息误挂渐进式按钮
    window.__cmLastQuery = '';
    _removeRenderedChat();
    let messages = loadChatMessages();
    if (!messages.length && greeting) {
      appendChatMessage('assistant', greeting, new Date().toISOString());
      messages = loadChatMessages();
    }
    setChatHistory(messages.map(m => ({ role: m.role, content: m.content })));
    if (!messages.length) {
      if (welcome) welcome.classList.remove('hidden');
      box.scrollTop = 0;
      return;
    }
    if (welcome) welcome.classList.add('hidden');
    messages.forEach(_renderStoredMessage);
    box.scrollTop = box.scrollHeight;
  }

  function clearChatUI() {
    if (isChatStreaming()) {
      alert('请等待当前回答生成完成后再清空对话。');
      return;
    }
    if (!confirm('确定清空当前账号的本地对话记录吗？此操作只影响当前浏览器。')) return;
    clearChatMessages();
    clearChatHistory();
    _removeRenderedChat();
    const welcome = document.getElementById('chat-welcome');
    if (welcome) welcome.classList.remove('hidden');
    const box = document.getElementById('chat-messages');
    if (box) box.scrollTop = 0;
  }

  // ---------- 认证：全局 fetch 拦截 ----------
  const _origFetch = window.fetch.bind(window);
  window.fetch = async function(input, init = {}) {
    const url = typeof input === 'string'
      ? input
      : (input instanceof URL ? input.href : (input && input.url) || '');
    const isApi = url.startsWith('/api') || url.startsWith(API);
    if (isApi) {
      const authHeaders = {};
      if (!url.includes('/auth/login') && !url.includes('/auth/register')) {
        const token = localStorage.getItem('cm_token');
        if (token) authHeaders['Authorization'] = 'Bearer ' + token;
      }
      // 用户自己的远程模型 Key：只放在请求头里，后端不落盘。
      // 显式传入的 X-LLM-* 头（如设置窗口的连接测试）优先于已保存配置。
      const modelHeaders = llmHeaders();
      init.headers = Object.assign({}, modelHeaders, init.headers, authHeaders);
    }
    const resp = await _origFetch(input, init);
    // 后台定时刷新教师数据时的 401 不自动弹登录框，避免每 30 秒打扰用户；
    // 用户主动操作（聊天、答题等）遇到 401 时才提示登录。
    if (resp.status === 401 && isApi && !url.includes('/auth/') && !url.includes('/teacher/')) {
      showLoginHint('请先登录（演示账号 teacher/123456 或 student/123456）');
    }
    return resp;
  };

  function openLogin() {
    const msg = document.getElementById('login-msg');
    if (msg) { msg.textContent = ''; msg.className = 'hidden'; }
    openModal('login-modal');
    setTimeout(() => document.getElementById('login-user').focus(), 100);
  }
  function closeLogin() { closeModal('login-modal'); }

  function showLoginHint(msg) {
    openLogin();
    const el = document.getElementById('login-msg');
    el.textContent = msg;
    el.className = 'msg-err mb-3';
    el.classList.remove('hidden');
  }

  function fillDemo(role) {
    const u = document.getElementById('login-user');
    const p = document.getElementById('login-pass');
    const r = document.getElementById('login-role');
    u.value = role; p.value = '123456'; r.value = role;
    u.focus();
    document.getElementById('login-msg').classList.add('hidden');
  }

  // ---------- 全局快捷键 ----------
  document.addEventListener('keydown', (e) => {
    // Esc 关闭弹窗（设置 / 隐私 / 学情档案等）
    if (e.key === 'Escape') {
      closeLogin();
      document.querySelectorAll('.modal-overlay:not(.hidden) .modal-close').forEach(btn => {
        if (btn instanceof HTMLElement) btn.click();
      });
    }
    // Ctrl+Enter / Cmd+Enter 发送消息
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !document.getElementById('login-modal').classList.contains('hidden')) {
      doLogin('login'); return;
    }
  });

  // 兜底：未捕获的 Promise 失败给出可见提示，避免静默失败
  window.addEventListener('unhandledrejection', (e) => {
    console.error('[unhandledrejection]', e.reason);
    showToast('操作失败：' + (e.reason?.message || e.reason || '未知错误'), 'error');
  });

  // 登录输入框 Enter 提交
  ['login-user', 'login-pass'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') doLogin('login');
    });
  });

  function refreshUserUI() {    const token = localStorage.getItem('cm_token');
    const user = localStorage.getItem('cm_user');
    const role = localStorage.getItem('cm_role');
    const chip = document.getElementById('user-chip');
    if (token && user) {
      chip.innerHTML = '<svg class="cm-icon cm-icon-sm" aria-hidden="true"><use href="#i-user"></use></svg>'
        + escapeHtml(user) + '<span class="footnote">· ' + (role === 'teacher' ? '教师' : '学生') + '</span>';
      chip.classList.remove('hidden'); chip.classList.add('flex');
      document.getElementById('btn-login').classList.add('hidden');
      document.getElementById('btn-logout').classList.remove('hidden');
    } else {
      chip.classList.add('hidden');
      document.getElementById('btn-login').classList.remove('hidden');
      document.getElementById('btn-logout').classList.add('hidden');
    }
    window.updateRoleUI?.();
    // 登录/退出会切换账号级知识范围，通知练一练与图谱按新范围刷新
    window.dispatchEvent(new CustomEvent('cm:scope-changed'));
  }

  function doLogout() {
    localStorage.removeItem('cm_token');
    localStorage.removeItem('cm_user');
    localStorage.removeItem('cm_role');
    refreshUserUI();
    reloadChatForCurrentUser();
    window.loadStudentAssignments?.();
    window.refreshBooks?.();
  }

  async function doLogin(mode) {
    const username = document.getElementById('login-user').value.trim();
    const password = document.getElementById('login-pass').value;
    const role = document.getElementById('login-role').value;
    const msg = document.getElementById('login-msg');
    if (!username || !password) { msg.textContent = '请输入用户名和密码'; msg.className = 'msg-err mb-3'; return; }
    try {
      const resp = await _origFetch(API + '/auth/' + mode, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ username, password, role }),
      });
      const data = await resp.json();
      if (!resp.ok) { msg.textContent = data.detail || '登录失败'; msg.className = 'msg-err mb-3'; return; }
      localStorage.setItem('cm_token', data.token);
      localStorage.setItem('cm_user', data.username);
      localStorage.setItem('cm_role', data.role);
      refreshUserUI();
      closeLogin();
      window.updateRoleUI?.();
      // 登录成功后显示当前账号的本地对话；新账号没有历史时写入一条欢迎语
      const welcomeMsg = data.role === 'teacher'
        ? `欢迎回来，${data.username}。已为你切到「学情」。\n\n你可以：\n- 查看班级作业完成情况与薄弱知识点\n- 创建班级并批量布置统一作业\n- 生成班级学情分析报告`
        : `欢迎，${data.username}。可以从这里开始：\n\n- 直接问你正在学的知识点\n- 切到「练一练」按当前知识范围做题\n- 在「图谱」里浏览所选专业结构`;
      reloadChatForCurrentUser({ greeting: welcomeMsg });
      window.refreshBooks?.();
      if (data.role === 'teacher') switchTab('teacher');
    } catch (e) {
      msg.textContent = '网络错误：' + e.message; msg.className = 'msg-err mb-3';
    }
  }

  refreshUserUI();
  window.updateLLMStatus?.();
  switchTab('chat'); // 初始化 Tab 面板显隐（刷新后主区空白的根因）
  renderChatExamples(); // 欢迎卡片与快捷提问按当前知识范围生成示例
  reloadChatForCurrentUser(); // 刷新后恢复当前账号的本地对话
  window.refreshBooks?.(); // 更新顶栏知识库徽标（此时全局 fetch 拦截器已就绪）

  // ---------- 启动检查 ----------
  async function checkAPI() {
    try {
      const resp = await fetch('/health');
      const data = await resp.json();
      if (data.status === 'ok') {
        const el = document.getElementById('api-status');
        el.dataset.status = 'online';
        el.innerHTML = '<span class="status-dot"></span><span>后端在线</span>';
      }
    } catch(e) {
      const el = document.getElementById('api-status');
      el.dataset.status = 'offline';
      el.innerHTML = '<span class="status-dot"></span><span>后端离线</span>';
      const tip = document.getElementById('api-tip');
      if (tip) tip.classList.remove('hidden');
    }
  }
  checkAPI();

  // ---------- Tab 切换 ----------
  /**
   * 切换主区 Tab（对话 / 练一练 / 图谱 / 学情），并同步右侧边栏与懒加载数据。
   * @param {'chat'|'practice'|'vocab'|'graph'|'teacher'} name - Tab 标识
   * @returns {void}
   */
  function switchTab(name) {
    ['chat','practice','vocab','graph','teacher'].forEach(t => {
      const p = document.getElementById('panel-' + t);
      const b = document.getElementById('tab-' + t);
      if (t === name) {
        p.classList.remove('hidden');
        b.classList.add('active');
      } else {
        p.classList.add('hidden');
        b.classList.remove('active');
      }
    });
    updateSidebar(name);
    if (name === 'graph') loadGraph();
    if (name === 'teacher') { loadTeacher(); window.refreshProgressCurve?.(); }
    if (name === 'practice') {
      loadExamConcepts();
      window.refreshTodayStats?.();
      window.loadStudentAssignments?.();
      window.refreshReviewPlan?.();
    }
    if (name === 'vocab') {
      window.refreshVocabPanel?.();
    }
  }

  // 根据当前 Tab 显示所有 data-tabs 元素（通用：右侧边栏 + 输入栏快捷操作等）
  function updateSidebar(tab) {
    document.querySelectorAll('[data-tabs]').forEach(el => {
      const tabs = (el.dataset.tabs || '').split(',');
      if (tabs.includes(tab)) el.classList.remove('hidden');
      else el.classList.add('hidden');
    });
    if (tab === 'practice') loadSidePractice();
    if (tab === 'teacher') loadSideWeak();
  }

  // 练一练：热门知识点一键出题（跟随「知识库」勾选的专业）
  async function loadSidePractice() {
    const list = document.getElementById('side-practice-list');
    if (!list || list.dataset.loaded === '1') return;
    try {
      const { majors, items } = await getScopedHotConcepts(12);
      if (!majors.length) {
        list.innerHTML = '<span class="text-xs text-slate-500">请先在右上角「知识库」勾选专业</span>';
        return;
      }
      if (items.length === 0) {
        list.innerHTML = '<span class="text-xs text-slate-500">暂无知识点</span>';
        return;
      }
      list.innerHTML = items.map(c => {
        const type = c.major === 'cs' ? '编程题' : '任意题型';
        return `<button onclick="quickExam(${jsStr(c.id)},${jsStr(type)})" class="quick-chip" title="${escapeHtml(c.name)}">${escapeHtml(c.name)}</button>`;
      }).join('');
      list.dataset.loaded = '1';
    } catch (e) {
      list.innerHTML = '<span class="text-xs text-rose-400">加载失败</span>';
    }
  }

  // 对话欢迎卡片与快捷提问：按当前知识范围取示例知识点
  async function renderChatExamples() {
    const card = document.getElementById('welcome-card-concept');
    const chips = /** @type {HTMLElement[]} */ (Array.from(document.querySelectorAll('.composer-tools .quick-chip')));
    if (!card && !chips.length) return;
    const token = ++_chatExamplesToken;
    const { majors, items } = await getScopedHotConcepts(4);
    if (token !== _chatExamplesToken) return;
    const concepts = items.slice(0, 4);

    if (card) {
      const desc = card.querySelector('.welcome-card-desc');
      if (concepts.length) {
        const first = concepts[0];
        card.onclick = () => startFromCard(
          `请讲解「${first.name}」：概念、原理，以及它在知识图谱中的前置和后继关系。`
        );
        if (desc) desc.textContent = `概念、原理与图谱关系 · ${first.name}`;
      } else {
        card.onclick = () => startFromCard('请讲解当前知识范围里的一个核心概念，并说明它的前置知识。');
        if (desc) desc.textContent = majors.length ? '按当前知识范围讲解核心概念' : '请先在「知识库」勾选专业';
      }
    }

    const fallbackLabels = ['梳理重点', '复习路径', '概念对比', '薄弱练习'];
    const fallbackPrompts = [
      '请帮我梳理当前知识范围的重点。',
      '我想系统复习当前专业，应该从哪开始？',
      '帮我对比两个容易混淆的概念。',
      '根据我的薄弱点推荐下一步练习。',
    ];
    chips.forEach((chip, i) => {
      if (concepts.length) {
        const concept = concepts[i] || concepts[0];
        chip.style.display = '';
        chip.textContent = `讲解「${concept.name}」`;
        chip.onclick = () => sendQuick(`请讲解「${concept.name}」，并给出一个具体例子。`);
      } else {
        chip.style.display = '';
        chip.textContent = fallbackLabels[i] || fallbackLabels[0];
        chip.onclick = () => sendQuick(fallbackPrompts[i] || fallbackPrompts[0]);
      }
    });
  }

  // 知识范围变化后，热门知识点、对话示例与薄弱知识点一起刷新
  window.addEventListener('cm:scope-changed', () => {
    const list = document.getElementById('side-practice-list');
    if (list) list.dataset.loaded = '';
    const panel = document.getElementById('panel-practice');
    if (panel && !panel.classList.contains('hidden')) loadSidePractice();
    const teacherPanel = document.getElementById('panel-teacher');
    if (teacherPanel && !teacherPanel.classList.contains('hidden')) loadSideWeak();
    renderChatExamples();
  });

  // 学情：薄弱知识点 Top 3（只统计当前知识范围内的知识点）
  async function loadSideWeak() {
    const list = document.getElementById('side-weak-list');
    const role = localStorage.getItem('cm_role');
    if (role !== 'teacher') {
      const { majors, items } = await getScopedHotConcepts(Number.POSITIVE_INFINITY);
      if (!majors.length) {
        list.innerHTML = '<p class="text-xs text-slate-500">请先在右上角「知识库」勾选专业</p>';
        return;
      }
      const allowed = new Set(items.map(c => c.id));
      const weak = getWeakPoints(0.6, 12)
        .filter(item => allowed.has(item.concept_id))
        .slice(0, 3);
      if (!weak.length) {
        list.innerHTML = '<p class="text-xs text-slate-500">当前知识范围暂无薄弱知识点 · 去练一练生成画像</p>';
        return;
      }
      const rank = ['01', '02', '03'];
      list.innerHTML = weak.map((item, i) => `
        <div class="flex items-center gap-2 text-xs">
          <span class="w-5 font-serif text-[10px] text-slate-500">${rank[i]}</span>
          <span class="flex-1 text-slate-200 truncate">${escapeHtml(item.name || item.concept_id)}</span>
          <span class="text-amber-300">${Math.round((item.mastery || 0) * 100)}%</span>
        </div>
      `).join('');
      return;
    }
    // 教师：直接使用班级看板缓存的作业错题榜，不再读取个人错题本
    const top = (window.__teacherDashboard?.wrong_ranking || []).slice(0, 3);
    if (!top.length) {
      list.innerHTML = '<p class="text-xs text-slate-500">暂无作业错题数据</p>';
      return;
    }
    const rank = ['01','02','03'];
    list.innerHTML = top.map((item, i) => `
      <div class="flex items-center gap-2 text-xs">
        <span class="w-5 font-serif text-[10px] text-slate-500">${rank[i]}</span>
        <span class="flex-1 text-slate-200 truncate">${escapeHtml(item.concept_name || item.concept_id || '')}</span>
        <span class="text-rose-300">错 ${escapeHtml(String(item.wrong_count ?? 0))}</span>
      </div>
    `).join('');
  }

  function toggleCodePanel() {
    const p = document.getElementById('code-panel');
    p.classList.toggle('hidden');
  }
  function clearCode() {
    document.getElementById('code-input').value = '';
    document.getElementById('code-output').classList.add('hidden');
  }

  async function runCode() {
    const code = document.getElementById('code-input').value;
    if (!code.trim()) return showToast('请先输入代码', 'info');
    const out = document.getElementById('code-output');
    // 执行接口需要登录：沙箱会真正在本机跑代码，不能对匿名访问者开放
    if (!localStorage.getItem('cm_token')) {
      out.classList.add('hidden');
      showLoginHint('运行代码需要先登录（演示账号 teacher/123456 或 student/123456）');
      return;
    }
    out.classList.remove('hidden');
    out.textContent = '沙箱执行中...';
    try {
      const resp = await fetch(API + '/code/execute', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({code})
      });
      const data = await resp.json().catch(() => ({}));
      if (resp.status === 401) {
        out.textContent = '请先登录后再运行代码。';
        return;
      }
      if (!resp.ok) {
        out.textContent = '执行失败：' + (data.detail || ('HTTP ' + resp.status));
        return;
      }
      out.textContent = data.success
        ? `执行成功 (${data.execution_time}s)\n\n${data.output || '(无输出)'}`
        : `执行失败\n\n${data.output || ''}\n${data.error || ''}`;
    } catch(e) { out.textContent = '执行失败：' + e.message; }
  }

  async function analyzeCode() {
    const code = document.getElementById('code-input').value;
    if (!code.trim()) return showToast('请先输入代码', 'info');
    const out = document.getElementById('code-output');
    out.classList.remove('hidden');
    out.textContent = 'AST 分析中...';
    try {
      const resp = await fetch(API + '/code/analyze', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({code})
      });
      const data = await resp.json();
      out.textContent = data.text;
    } catch(e) { out.textContent = '分析失败：' + e.message; }
  }

  // ==================== 多模态截图提问 ====================
  /** 从多模态回答中提取第一段代码（优先 ``` 围栏，其次连续缩进行） */
  function _extractCode(text) {
    if (!text) return '';
    const fenced = text.match(/```(?:python|py)?\s*\n([\s\S]*?)```/i);
    if (fenced) return fenced[1].trim();
    const lines = text.split('\n').filter((l) =>
      /^\s{2,}/.test(l) || /^\s*(def|class|for|while|if|import|from|print\()/.test(l));
    return lines.length >= 3 ? lines.join('\n').trim() : '';
  }

  /** 识别到代码时，提供「一键 AST 分析」入口，避免学生再手动复制 */
  function _offerCodeAnalysis(wrap, answer) {
    const code = _extractCode(answer);
    if (!code) return;
    const bubble = wrap.querySelector('.prose-cm');
    if (!bubble) return;
    const bar = document.createElement('div');
    bar.className = 'mt-2';
    const btn = document.createElement('button');
    btn.className = 'btn btn-ghost btn-sm';
    btn.textContent = '分析识别出的代码（AST）';
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      btn.textContent = '分析中...';
      try {
        const resp = await fetch(API + '/code/analyze', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code }),
        });
        const data = await resp.json();
        addMessage('assistant', data.text || '分析失败', false, formatChatTime(new Date().toISOString()));
      } catch (e) {
        showToast('AST 分析失败：' + e.message, 'error');
      } finally {
        btn.disabled = false;
        btn.textContent = '分析识别出的代码（AST）';
      }
    });
    bar.appendChild(btn);
    bubble.appendChild(bar);
  }

  async function uploadImage(event) {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = '';
    if (!hasLLMSettings()) {
      window.requireLLMConfigured?.();
      return;
    }
    if (isChatStreaming() || uploadStore.get().busy) {
      showToast('请等待当前回答生成完成后再上传图片', 'info');
      return;
    }
    uploadStore.set({ busy: true, kind: 'image', status: '正在识别图片…' });
    const reader = new FileReader();
    reader.onload = async (e) => {
      const dataUrl = e.target.result;   // 完整 data URL，保留真实 MIME（png/jpeg 等）
      const input = document.getElementById('user-input');
      const q = input.value.trim() || '这张图里有什么算法或数据结构？请详细讲解。';
      input.value = '';
      const userTime = new Date().toISOString();
      const userLabel = `[图片] ${file.name}\n${q}`;
      hideWelcome();
      const wrap = addMessage('user', userLabel, false, formatChatTime(userTime));
      // 直接在用户消息后追加图片预览（文件名可能来自本地任意字符，必须转义）
      const bubble = wrap.querySelector('.prose-cm');
      bubble.innerHTML = `<div><div class="text-xs text-slate-400 mb-1">上传图片：${escapeHtml(file.name)}</div><img src="${e.target.result}" class="max-w-xs rounded-lg inline-block" /><div class="mt-1 text-xs text-slate-400">${escapeHtml(q)}</div></div>`;
      window.__cmLastQuery = q;

      const ph = addMessage('assistant', '正在识别图片内容（OCR / 代码 / 结构）…', true);
      try {
        const res = await fetch(API + '/multimodal/describe', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image: dataUrl, question: q }),
        }).then(r => r.json());
        ph.remove();
        if (!res.ok) {
          addMessage('assistant', res.message || '图片识别失败', false);
          return;
        }
        const desc = String(res.description || '').trim();
        if (!desc) {
          addMessage('assistant', '未能从图片中识别出有效内容，请换一张更清晰的截图。', false);
          return;
        }
        // 融合链路：视觉模型只做转写，讲解交给 Agent（GraphRAG + 工具），回答因此带参考来源
        const prompt = `【用户上传图片的识别结果】\n${desc}\n\n【用户问题】\n${q}\n\n请结合图片中的内容回答，排版清晰；涉及代码时给出可运行示例。`;
        await sendPrompt(prompt, {
          displayText: userLabel,
          skipUserBubble: true,
          userTime,
          onEnd: (answer, aiWrap) => _offerCodeAnalysis(aiWrap, answer),
        });
      } catch (err) {
        ph.remove();
        addMessage('assistant', `图片识别失败：${err.message}`, false);
      } finally {
        uploadStore.set({ busy: false, kind: '', status: '' });
      }
    };
    reader.onerror = () => uploadStore.set({ busy: false, kind: '', status: '' });
    reader.readAsDataURL(file);
  }

  /**
   * 视频讲解：上传本地教学视频，服务端抽关键帧后交给视觉模型转写，
   * 转写结果再进入同一条 Agent + GraphRAG 链路（与截图提问完全一致的讲解流程）。
   */
  async function uploadVideo(event) {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = '';
    if (!hasLLMSettings()) {
      window.requireLLMConfigured?.();
      return;
    }
    if (!localStorage.getItem('cm_token')) {
      showToast('视频讲解需要登录（抽帧在服务端完成）', 'info', 2600);
      return;
    }
    if (isChatStreaming() || uploadStore.get().busy) {
      showToast('请等待当前任务完成后再上传视频', 'info');
      return;
    }
    if (file.size > 60 * 1024 * 1024) {
      showToast('视频超过 60MB 上限，请压缩或截取片段后再上传', 'info', 3000);
      return;
    }
    const input = document.getElementById('user-input');
    const q = input.value.trim() || '这段视频讲了什么？请提取板书与代码，并讲解关键步骤。';
    input.value = '';
    const userTime = new Date().toISOString();
    const userLabel = `[视频] ${file.name}\n${q}`;
    hideWelcome();
    addMessage('user', userLabel, false, formatChatTime(userTime));
    window.__cmLastQuery = q;
    uploadStore.set({ busy: true, kind: 'video', status: '正在抽取关键帧…' });
    const ph = addMessage('assistant', '正在抽取视频关键帧并转写（只在本机抽帧，原视频不上传云端）…', true);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('question', q);
      /** @type {Record<string, string>} */
      const headers = {};
      const token = localStorage.getItem('cm_token');
      if (token) headers['Authorization'] = 'Bearer ' + token;
      const res = await fetch(API + '/multimodal/describe-video', {
        method: 'POST',
        headers,
        body: form,
      }).then((r) => r.json());
      ph.remove();
      if (!res.ok) {
        addMessage('assistant', res.message || '视频识别失败', false);
        return;
      }
      const desc = String(res.description || '').trim();
      if (!desc) {
        addMessage('assistant', '未能从视频中识别出有效内容，请换一段更清晰的视频。', false);
        return;
      }
      const prompt = `【用户上传视频的识别结果（关键帧转写）】\n${desc}\n\n【用户问题】\n${q}\n\n`
        + '请按帧顺序串起讲解，指出板书或代码中的关键步骤；涉及代码时给出可运行示例。';
      await sendPrompt(prompt, {
        displayText: userLabel,
        skipUserBubble: true,
        userTime,
        onEnd: (answer, aiWrap) => _offerCodeAnalysis(aiWrap, answer),
      });
    } catch (err) {
      ph.remove();
      addMessage('assistant', `视频识别失败：${err.message || err}`, false);
    } finally {
      uploadStore.set({ busy: false, kind: '', status: '' });
    }
  }

  // 可选 PWA：静态资源离线缓存，仅注册在 http(s) 环境下
  if ('serviceWorker' in navigator && location.protocol.startsWith('http')) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/static/sw.js').catch(() => {});
    });
  }

// HTML 内联 onclick / onchange 需要全局可见
Object.assign(window, { openLogin, closeLogin, showLoginHint, fillDemo, refreshUserUI, doLogout, doLogin, checkAPI, switchTab, updateSidebar, loadSidePractice, loadSideWeak, sendMessage, sendQuick, startFromCard, trackTopics, clearTopics, hideWelcome, toggleCodePanel, clearCode, runCode, analyzeCode, uploadImage, uploadVideo, reloadChatForCurrentUser, clearChatUI });
