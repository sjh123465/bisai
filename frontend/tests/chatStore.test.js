import { beforeEach, describe, expect, it } from 'vitest';

import {
  appendChatMessage,
  appendChatTurn,
  clearChatMessages,
  loadChatMessages,
  saveChatMessages,
} from '../js/core/chatStore.js';

describe('对话本地持久化', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('cm_user', 'tester');
  });

  it('一问一答写入后可读回', () => {
    appendChatTurn('什么是红黑树', '一种自平衡二叉搜索树');
    const messages = loadChatMessages();
    expect(messages.map(m => m.role)).toEqual(['user', 'assistant']);
    expect(messages[0].content).toBe('什么是红黑树');
  });

  it('按账号隔离', () => {
    appendChatMessage('user', '账号 A 的消息');
    localStorage.setItem('cm_user', 'other');
    expect(loadChatMessages()).toEqual([]);
  });

  it('超过 120 条时裁剪最旧消息', () => {
    const many = Array.from({ length: 130 }, (_, i) => ({
      role: i % 2 ? 'assistant' : 'user',
      content: 'm' + i,
      time: '',
    }));
    const kept = saveChatMessages(many);
    expect(kept.length).toBe(120);
    expect(kept[kept.length - 1].content).toBe('m129');
  });

  it('清空只影响当前账号', () => {
    appendChatMessage('user', 'hello');
    clearChatMessages();
    expect(loadChatMessages()).toEqual([]);
    localStorage.setItem('cm_user', 'another');
    expect(loadChatMessages()).toEqual([]);
  });

  it('空内容不写入', () => {
    appendChatMessage('user', '   ');
    expect(loadChatMessages()).toEqual([]);
  });
});
