/**
 * @file 前端唯一的 HTML / JS 字面量转义实现
 * @module components/html
 *
 * 业务 JS 一律从编译产物 `js/components/html.js` 复用这两个函数，
 * 不再各自实现一份，避免某处漏改导致 XSS 回归。
 */

const ESCAPE_MAP: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
};

/**
 * HTML 文本 / 属性转义。
 * @param value 任意值，内部按 String 转换（与旧实现保持一致）
 */
export function escapeHtml(value: unknown): string {
  return String(value).replace(/[&<>"']/g, (ch) => ESCAPE_MAP[ch]);
}

/**
 * 把任意文本安全地嵌进 `onclick="fn('...')"`：先做 JS 字面量转义，再做 HTML 属性转义。
 * @param value 任意值，内部按 String 转换
 */
export function jsStr(value: unknown): string {
  const literal =
    "'" +
    String(value)
      .replace(/\\/g, '\\\\')
      .replace(/'/g, "\\'")
      .replace(/[\r\n]+/g, ' ') +
    "'";
  return literal.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
