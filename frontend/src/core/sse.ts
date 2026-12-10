/**
 * @file SSE 解析：把 fetch 的 ReadableStream 拆成事件对象
 * @module core/sse
 *
 * 后端事件格式：`data: {json}\n\n`，并可能夹杂 `: ping` 心跳注释帧。
 */

/** 单个 SSE 事件（后端字段均为可选，未知字段原样保留）。 */
export interface SseEvent {
  type?: string;
  content?: string;
  stage?: string;
  detail?: string;
  items?: unknown[];
  [key: string]: unknown;
}

/**
 * 解析一个完整 SSE 事件块（不含结尾空行）。
 * @param raw 形如 "data: {...}" 的文本
 * @returns JSON 对象；心跳/坏数据返回 null
 */
export function parseSseEvent(raw: string): SseEvent | null {
  let data: SseEvent | null = null;
  for (const line of String(raw || '').split('\n')) {
    if (!line.startsWith('data: ')) continue;
    try {
      data = JSON.parse(line.slice(6)) as SseEvent;
    } catch {
      // 半截 JSON 在完整帧里不应出现；忽略坏帧，避免整条流中断
    }
  }
  return data;
}

/** 增量缓冲区：网络分片可能把一行/一个事件拆开。 */
export class SseBuffer {
  private buffer = '';

  /** 追加一段文本，返回其中已完整的事件对象。 */
  push(text: string): SseEvent[] {
    this.buffer += text;
    const events: SseEvent[] = [];
    let idx: number;
    while ((idx = this.buffer.indexOf('\n\n')) !== -1) {
      const raw = this.buffer.slice(0, idx);
      this.buffer = this.buffer.slice(idx + 2);
      const data = parseSseEvent(raw);
      if (data) events.push(data);
    }
    return events;
  }
}

/** 逐事件读取 SSE 流。 */
export async function* parseSseStream(body: ReadableStream<Uint8Array>): AsyncGenerator<SseEvent> {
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
    } catch {
      // reader 已关闭时忽略
    }
  }
}
