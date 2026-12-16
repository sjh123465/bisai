/**
 * 创建一个类型化 store。
 * @param initial 初始状态
 */
export function createStore(initial) {
    let state = { ...initial };
    const listeners = new Set();
    return {
        get: () => state,
        set(patch) {
            const prev = state;
            state = { ...state, ...patch };
            listeners.forEach((listener) => {
                try {
                    listener(state, prev);
                }
                catch (e) {
                    console.error('[store] 订阅回调抛错', e);
                }
            });
            return state;
        },
        subscribe(listener) {
            listeners.add(listener);
            return () => listeners.delete(listener);
        },
    };
}
/** 多模态上传状态：图片与视频共用一条串行通道 */
export const uploadStore = createStore({ busy: false, kind: '', status: '' });
