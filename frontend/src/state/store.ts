/**
 * @file 极简类型化状态容器
 * @module state/store
 *
 * 前端没有框架，跨模块共享状态统一用「显式 store + 订阅」表达，
 * 不再各自维护模块级变量或直接读写 window.*。
 */
export type StoreListener<T> = (state: Readonly<T>, prev: Readonly<T>) => void;

export interface Store<T extends object> {
  /** 读取当前状态（只读快照） */
  get(): Readonly<T>;
  /** 浅合并更新，并同步通知订阅者 */
  set(patch: Partial<T>): Readonly<T>;
  /** 订阅变更，返回取消订阅函数 */
  subscribe(listener: StoreListener<T>): () => void;
}

/**
 * 创建一个类型化 store。
 * @param initial 初始状态
 */
export function createStore<T extends object>(initial: T): Store<T> {
  let state: T = { ...initial };
  const listeners = new Set<StoreListener<T>>();
  return {
    get: () => state,
    set(patch: Partial<T>) {
      const prev = state;
      state = { ...state, ...patch };
      listeners.forEach((listener) => {
        try {
          listener(state, prev);
        } catch (e) {
          console.error('[store] 订阅回调抛错', e);
        }
      });
      return state;
    },
    subscribe(listener: StoreListener<T>) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export interface UploadState {
  /** 是否有上传任务在跑（图片 / 视频共用，避免并发抽帧） */
  busy: boolean;
  kind: '' | 'image' | 'video';
  status: string;
}

/** 多模态上传状态：图片与视频共用一条串行通道 */
export const uploadStore = createStore<UploadState>({ busy: false, kind: '', status: '' });
