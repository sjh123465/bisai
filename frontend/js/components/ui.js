/**
 * @file 可复用浮层组件：toast 提示、模态框显隐、骨架屏
 * @module components
 *
 * 前端保持零构建，这里只提供最小可复用单元，避免各 feature 重复拼 DOM。
 */

let _toastHost = null;

function _ensureToastHost() {
  if (_toastHost && document.body.contains(_toastHost)) return _toastHost;
  _toastHost = document.createElement('div');
  _toastHost.id = 'cm-toast-host';
  _toastHost.style.cssText =
    'position:fixed;top:16px;left:50%;transform:translateX(-50%);z-index:200;display:flex;flex-direction:column;gap:8px;align-items:center;pointer-events:none';
  document.body.appendChild(_toastHost);
  return _toastHost;
}

/**
 * 轻提示（替代 alert，不阻塞交互）
 * @param {string} message - 提示文本
 * @param {'info'|'error'|'success'} [type='info'] - 类型
 * @param {number} [duration=2400] - 显示时长（毫秒）
 */
export function showToast(message, type = 'info', duration = 2400) {
  const host = _ensureToastHost();
  const el = document.createElement('div');
  el.textContent = message;
  el.setAttribute('role', type === 'error' ? 'alert' : 'status');
  const palette = {
    info: 'background:#253646;color:#F6F2E9',
    error: 'background:#8C3624;color:#FBF8F1',
    success: 'background:#2F402C;color:#FBF8F1',
  };
  el.style.cssText = `padding:8px 14px;border-radius:8px;font-size:13px;box-shadow:0 4px 14px rgba(0,0,0,.18);pointer-events:auto;transition:opacity .2s;${palette[type] || palette.info}`;
  host.appendChild(el);
  setTimeout(() => {
    el.style.opacity = '0';
    setTimeout(() => el.remove(), 200);
  }, duration);
  return el;
}

/**
 * 打开模态框
 * @param {string} id - 弹层元素 id
 */
export function openModal(id) {
  document.getElementById(id)?.classList.remove('hidden');
}

/**
 * 关闭模态框
 * @param {string} id - 弹层元素 id
 */
export function closeModal(id) {
  document.getElementById(id)?.classList.add('hidden');
}

/**
 * 在容器内渲染骨架屏
 * @param {HTMLElement|null} el - 容器
 * @param {number} [rows=3] - 行数
 */
export function showSkeleton(el, rows = 3) {
  if (!el) return;
  const items = Array.from({ length: rows }, () => '<div class="skeleton-row"></div>').join('');
  el.innerHTML = `<div class="skeleton-wrap" aria-busy="true" aria-live="polite">${items}</div>`;
}

/**
 * 移除容器内的骨架屏
 * @param {HTMLElement|null} el - 容器
 */
export function clearSkeleton(el) {
  if (!el) return;
  el.querySelector('.skeleton-wrap')?.remove();
}
