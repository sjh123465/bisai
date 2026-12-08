/**
 * @file SSE 解析：把 fetch 的 ReadableStream 拆成事件对象
 * @module core/sse
 *
 * 后端事件格式：`data: {json}\n\n`，并可能夹杂 `: ping` 心跳注释帧。
 */

/**
 * 解析一个完整 SSE 事件块（不含结尾空行）。
 * @param {string} raw - 形如 "data: {...}" 的文本
 * @returns {object|null} JSON 对象；心跳/坏数据返回 null
 */
export function parseSseEvent(raw) {
  let data = null;
  for (const line of String(raw || '').split('\n')) {
    if (!line.startsWith('data: ')) continue;
    try {
      data = JSON.parse(line.slice(6));
    } catch (_) {
      // 半截 JSON 在完整帧里不应出现；忽略坏帧，避免整条流中断
    }
  }
  return data;
}

/** 增量缓冲区：网络分片可能把一行/一个事件拆开 */
export class SseBuffer {
  constructor() {
    this.buffer = '';
  }

  /**
   * 追加一段文本，返回其中已完整的事件对象。
   * @param {string} text
   * @returns {object[]}
   */
  push(text) {
    this.buffer += text;
    const events = [];
    let idx;
    while ((idx = this.buffer.indexOf('\n\n')) !== -1) {
      const raw = this.buffer.slice(0, idx);
      this.buffer = this.buffer.slice(idx + 2);
      const data = parseSseEvent(raw);
      if (data) events.push(data);
    }
    return events;
  }
}

/**
 * 逐事件读取 SSE 流。
 * @param {ReadableStream<Uint8Array>} body - resp.body
 * @returns {AsyncGenerator<object>}
 */
export async function* parseSseStream(body) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  const buf = new SseBuffer();
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      for (const event of buf.push(decoder.decode(value, { stream: true }))) {
        yield event;
      }
    }
  } finally {
    try {
      reader.releaseLock();
    } catch (_) {
      // reader 已关闭时忽略
    }
  }
}
