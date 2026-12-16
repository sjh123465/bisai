/**
 * 类型化 store 的行为约定：浅合并、订阅通知、取消订阅。
 */
import { describe, expect, it, vi } from 'vitest';

import { createStore, uploadStore } from '../js/state/store.js';

describe('state/store', () => {
  it('set 做浅合并并返回最新状态', () => {
    const store = createStore({ a: 1, b: 2 });
    store.set({ b: 3 });
    expect(store.get()).toEqual({ a: 1, b: 3 });
  });

  it('订阅者能拿到新旧状态，取消订阅后不再收到通知', () => {
    const store = createStore({ n: 0 });
    const seen = [];
    const off = store.subscribe((state, prev) => seen.push([prev.n, state.n]));
    store.set({ n: 1 });
    off();
    store.set({ n: 2 });
    expect(seen).toEqual([[0, 1]]);
  });

  it('某个订阅者抛错不影响其他订阅者', () => {
    const store = createStore({ n: 0 });
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {});
    const calls = [];
    store.subscribe(() => {
      throw new Error('boom');
    });
    store.subscribe((state) => calls.push(state.n));
    store.set({ n: 5 });
    expect(calls).toEqual([5]);
    expect(spy).toHaveBeenCalled();
    spy.mockRestore();
  });

  it('上传状态默认空闲', () => {
    expect(uploadStore.get()).toEqual({ busy: false, kind: '', status: '' });
  });
});