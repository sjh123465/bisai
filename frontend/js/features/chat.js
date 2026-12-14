/**
 * @file 对话发送与流式渲染：SSE 增量、断流重试、耗时展示
 * @module features/chat
 *
 * 从 app.js 拆出，避免主入口继续膨胀；对外只暴露 window 上的少量入口。
 */
import { API } from '../core/env.js';
import { addMessage, updateMessage, formatChatTime, jsStr, escapeHtml } from '../core/render.js';
import { attachStatusBox, updateStatus, collapseStatus } from '../core/status.js';
import { hasLLMSettings } from '../core/llmSettings.js';
import { getProfileSummary } from '../core/localStore.js';
import { appendChatTurn } from '../core/chatStore.js';
import { knowledgeSourcePayload } from '../core/knowledgeScope.js';
import { parseSseStream } from '../core/sse.js';

let chatHistory = [];
let isStreaming = false;
let streamAbort = null;
const chatTopics = new Map(); // nodeId -> {name, hits}

/** 当前是否正在流式回答（清空对话等操作需要判断） */
export function isChatStreaming() {
  return isStreaming;
}

/** 切换账号/恢复历史时同步内存中的对话上下文 */
export function setChatHistory(messages) {
  chatHistory = Array.isArray(messages) ? messages.slice() : [];
}

/** 清空内存对话（服务端不保存） */
export function clearChatHistory() {
  chatHistory = [];
}

/**
 * 发送一条消息：POST /api/chat/stream，按 SSE 事件增量渲染。
 * @returns {Promise<void>}
 */
export async function sendMessage() {
  if (isStreaming) return;
  const input = document.getElementById('user-input');
  const message = input.value.trim();
  if (!message) return;
  if (!hasLLMSettings()) {
    window.requireLLMConfigured?.();
    return;
  }

  const code = document.getElementById('code-input').value.trim();
  const userTime = new Date().toISOString();
  input.value = '';
  hideWelcome();

  addMessage('user', message, false, formatChatTime(userTime));
  // 记录本次提问原文，供渐进式按钮（render.js）生成追问语——比 DOM 回溯可靠
  window.__cmLastQuery = message;

  await _runAssistantTurn({ message, code, userTime });
}

/**
 * 以指定 Prompt 发起一轮对话（多模态融合、图谱上下文等场景复用）。
 * @param {string} prompt - 实际发给模型的内容
 * @param {{displayText?:string, skipUserBubble?:boolean, userTime?:string, onEnd?:(answer:string, wrap:HTMLElement)=>void}} [options]
 * @returns {Promise<void>}
 */
export async function sendPrompt(prompt, options = {}) {
  if (isStreaming) return;
  const message = String(prompt || '').trim();
  if (!message) return;
  if (!hasLLMSettings()) {
    window.requireLLMConfigured?.();
    return;
  }
  const displayText = options.displayText || message;
  const code = document.getElementById('code-input').value.trim();
  const userTime = options.userTime || new Date().toISOString();
  window.switchTab?.('chat');
  hideWelcome();
  if (!options.skipUserBubble) {
    addMessage('user', displayText, false, formatChatTime(userTime));
  }
  // 渐进式追问按钮使用用户可见的问题，而不是内部拼接的 Prompt
  window.__cmLastQuery = displayText;
  await _runAssistantTurn({ message, displayText, code, userTime, onEnd: options.onEnd });
}

/**
 * 执行一轮 AI 回答（可被重试复用）。
 * @param {{message:string, code:string, userTime:string, displayText?:string, onEnd?:(answer:string, wrap:HTMLElement)=>void}} turn
 */
async function _runAssistantTurn(turn) {
  if (isStreaming) return;
  const { message, code, userTime, displayText, onEnd } = turn;
  isStreaming = true;
  const stopBtn = document.getElementById('stop-btn');
  document.getElementById('send-btn').disabled = true;
  stopBtn?.classList.remove('hidden');

  const controller = new AbortController();
  streamAbort = controller;

  const aiWrap = addMessage('assistant', '', true);
  const statusBox = attachStatusBox(aiWrap);
  const startedAt = performance.now();
  let buffer = '';
  let pendingSources = [];
  let streamOpened = false;
  let ended = false;

  try {
    const resp = await fetch(API + '/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: controller.signal,
      body: JSON.stringify({
        message,
        code: code || null,
        history: chatHistory.slice(-12),
        // 本地学情摘要：只用于本次 Prompt，后端不持久化
        profile: getProfileSummary(),
        // 本次知识范围：所选多个专业 / 我的书架（书籍 ID 由服务端校验归属）
        ...knowledgeSourcePayload(),
        // 教学交互模式：直接讲解 / 苏格拉底阶梯 / 教回模式
        mode: window.currentChatMode?.() || 'direct',
        hint_level: window.currentHintLevel?.() || 1,
      }),
    });
    if (!resp.ok) {
      let detail = '';
      try {
        const body = await resp.json();
        detail = body?.detail || '';
      } catch (_) {
        // 非 JSON 错误体时退回状态码
      }
      throw new Error(detail || 'HTTP ' + resp.status);
    }
    streamOpened = true;

    for await (const data of parseSseStream(resp.body)) {
      if (data.type === 'status') {
        updateStatus(statusBox, data.stage, data.detail);
      } else if (data.type === 'chunk') {
        buffer += data.content;
        updateMessage(aiWrap, buffer, true);
      } else if (data.type === 'sources') {
        pendingSources = Array.isArray(data.items) ? data.items : [];
      } else if (data.type === 'end') {
        ended = true;
        updateMessage(aiWrap, buffer, false);
        collapseStatus(statusBox);
        trackTopics(buffer);
        _renderSources(aiWrap, pendingSources, data.citation);
        _markElapsed(aiWrap, performance.now() - startedAt);
        onEnd?.(buffer, aiWrap);
      }
    }

    // 连接被提前关闭（后端异常/网络断开）时没有 end 事件，不能把半截回答当成品
    if (!ended) throw new Error('连接提前结束');

    chatHistory.push({ role: 'user', content: message });
    chatHistory.push({ role: 'assistant', content: buffer });
    appendChatTurn(displayText || message, buffer, userTime, new Date().toISOString());
  } catch (e) {
    collapseStatus(statusBox);
    if (controller.signal.aborted) {
      updateMessage(aiWrap, `${buffer || '（已停止）'}\n\n_已停止生成_`, false);
      _attachRetry(aiWrap, turn);
    } else {
      const interrupted = streamOpened;
      const detail = interrupted && buffer
        ? `已收到 ${buffer.length} 字，连接提前中断（${e.message}）`
        : e.message;
      const tip = interrupted
        ? '可以点击下方「重试」重新生成本次回答。'
        : '请确认后端已启动，并在右上角「配置模型」中填写你自己的远程 API Key';
      updateMessage(aiWrap, `${interrupted ? '回答中断' : '请求失败'}：${detail}\n\n${tip}`, false);
      _attachRetry(aiWrap, turn);
    }
  } finally {
    isStreaming = false;
    streamAbort = null;
    stopBtn?.classList.add('hidden');
    document.getElementById('send-btn').disabled = false;
  }
}

/** 用户主动停止生成：中断 SSE，保留已生成内容。 */
export function stopStreaming() {
  if (!isStreaming) return;
  streamAbort?.abort();
}

/** 在回答下方渲染可折叠的参考来源（专业 / 书籍 + 教材章节）。 */
function _renderSources(wrap, items, citation) {
  if (!Array.isArray(items) || items.length === 0) return;
  const host = wrap.querySelector('.flex-1') || wrap;
  if (host.querySelector('.msg-sources')) return;

  const details = document.createElement('details');
  details.className = 'msg-sources mt-2';
  const summary = document.createElement('summary');
  summary.className = 'text-[11px] text-slate-500 cursor-pointer';
  const cited = citation
    ? (Number(citation.markers) || 0) + (Number(citation.graph_links) || 0)
    : 0;
  summary.textContent = `参考来源（${items.length}）${cited ? ` · 引用 ${cited} 处` : ''}`;
  const list = document.createElement('div');
  list.className = 'mt-1 flex flex-wrap gap-1.5';
  for (const item of items) {
    const chip = document.createElement('span');
    chip.className = 'graph-chip';
    chip.title = item.type === 'book' ? '来自我的书架' : '来自专业知识库';
    chip.textContent = item.source ? `${item.name} · ${item.source}` : item.name;
    list.appendChild(chip);
  }
  details.append(summary, list);
  if (citation && !citation.grounded) {
    const note = document.createElement('div');
    note.className = 'text-[11px] text-amber-400 mt-1';
    note.textContent = '部分内容未标注来源，请结合教材核对。';
    details.appendChild(note);
  }
  host.appendChild(details);
}

/** 在消息末尾追加「用时 x.x 秒」（气泡下方，移动端也可见） */
function _markElapsed(wrap, ms) {
  const host = wrap.querySelector('.flex-1') || wrap;
  if (host.querySelector('.msg-elapsed') || !(ms > 0)) return;
  const span = document.createElement('div');
  span.className = 'msg-elapsed text-[11px] text-slate-400 mt-1';
  span.textContent = `用时 ${(ms / 1000).toFixed(1)} 秒`;
  host.appendChild(span);
}

/** 断流/失败后提供重试：移除失败气泡，用同一提问重新请求 */
function _attachRetry(wrap, turn) {
  const host = wrap.querySelector('.flex-1') || wrap;
  const box = document.createElement('div');
  box.className = 'mt-2';
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'text-xs px-3 py-1 rounded-full border border-slate-300 text-slate-600 hover:bg-slate-100';
  btn.textContent = '重试本次回答';
  btn.addEventListener('click', () => {
    if (isStreaming) return;
    wrap.remove();
    _runAssistantTurn(turn);
  });
  box.appendChild(btn);
  host.appendChild(box);
}

/** 从任意页面发起提问（图谱搜索、出题页等复用） */
export function sendQuick(msg) {
  window.switchTab?.('chat');
  hideWelcome();
  document.getElementById('user-input').value = msg;
  sendMessage();
}

/** 点击欢迎页能力卡片：隐藏欢迎区并直接发起示例提问 */
export function startFromCard(prompt) {
  window.switchTab?.('chat');
  hideWelcome();
  sendQuick(prompt);
}

/** 隐藏欢迎区 */
export function hideWelcome() {
  const w = document.getElementById('chat-welcome');
  if (w) w.classList.add('hidden');
}

/** 从回答内容里提取图谱节点引用（graph: 链接） */
export function trackTopics(text) {
  if (!text) return;
  let m;
  const re = /\[([^\]]+)\]\(graph:([^)]+)\)/g;
  while ((m = re.exec(text)) !== null) {
    const cur = chatTopics.get(m[2]) || { name: m[1] || m[2], hits: 0 };
    cur.hits += 1;
    if (m[1]) cur.name = m[1];
    chatTopics.set(m[2], cur);
  }
  renderTopics();
}

function renderTopics() {
  const list = document.getElementById('side-topic-list');
  const count = document.getElementById('side-topic-count');
  if (!list) return;
  if (chatTopics.size === 0) {
    list.innerHTML = '<p class="text-[11px] text-slate-500">发消息后，AI 命中的图谱节点会自动出现在这里</p>';
    if (count) count.textContent = '0 个';
    return;
  }
  if (count) count.textContent = chatTopics.size + ' 个';
  list.innerHTML = Array.from(chatTopics.entries()).slice(0, 8).map(([id, t]) =>
    `<button onclick="focusGraphNode(${jsStr(id)})" title="点击定位到图谱" class="graph-chip">
      ${escapeHtml(t.name || id)}${t.hits > 1 ? ' ×' + t.hits : ''}
    </button>`
  ).join('');
}

/** 清空右侧「对话涉及知识点」 */
export function clearTopics() {
  chatTopics.clear();
  renderTopics();
}

Object.assign(window, {
  sendMessage,
  stopStreaming,
  sendQuick,
  startFromCard,
  trackTopics,
  clearTopics,
  hideWelcome,
  isChatStreaming,
});
