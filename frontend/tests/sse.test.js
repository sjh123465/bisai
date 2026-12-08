import { describe, expect, it } from 'vitest';

import { parseSseEvent, SseBuffer } from '../js/core/sse.js';

describe('SSE 解析', () => {
  it('忽略心跳注释帧', () => {
    const buf = new SseBuffer();
    expect(buf.push(': ping\n\n')).toEqual([]);
  });

  it('事件被网络分片切开时也能拼回', () => {
    const buf = new SseBuffer();
    expect(buf.push('data: {"type":"chu')).toEqual([]);
    expect(buf.push('nk","content":"红黑树"}\n\n')).toEqual([
      { type: 'chunk', content: '红黑树' },
    ]);
  });

  it('一次读到多个事件时按顺序返回', () => {
    const buf = new SseBuffer();
    const events = buf.push(
      'data: {"type":"start"}\n\ndata: {"type":"end","full_length":3}\n\n',
    );
    expect(events).toEqual([{ type: 'start' }, { type: 'end', full_length: 3 }]);
  });

  it('坏 JSON 不阻断后续事件', () => {
    const buf = new SseBuffer();
    const events = buf.push('data: {oops}\n\ndata: {"type":"chunk","content":"x"}\n\n');
    expect(events).toEqual([{ type: 'chunk', content: 'x' }]);
  });

  it('parseSseEvent 只识别 data: 行', () => {
    expect(parseSseEvent('event: ping\ndata: {"a":1}')).toEqual({ a: 1 });
    expect(parseSseEvent('event: ping')).toBeNull();
  });
});
