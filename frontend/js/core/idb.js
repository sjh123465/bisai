/**
 * @file IndexedDB 轻量缓存（知识图谱等大对象），localStorage 作为回退
 * @module core/idb
 *
 * 只做 KV 缓存：容量比 localStorage 大，适合缓存图谱 JSON。
 * 浏览器禁用 IndexedDB 或隐私模式时自动回退 localStorage（容量小则直接放弃缓存）。
 */

const DB_NAME = 'codementor';
const DB_VERSION = 1;
const STORE = 'cache';
const LS_PREFIX = 'cm_idb_fallback:';

let _dbPromise = null;

function _open() {
  if (_dbPromise) return _dbPromise;
  _dbPromise = new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') {
      reject(new Error('IndexedDB 不可用'));
      return;
    }
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE);
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error('IndexedDB 打开失败'));
  });
  return _dbPromise;
}

/**
 * 读取缓存
 * @param {string} key - 缓存键
 * @returns {Promise<any|null>} 未命中返回 null
 */
export async function getCache(key) {
  try {
    const db = await _open();
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly');
      const req = tx.objectStore(STORE).get(key);
      req.onsuccess = () => resolve(req.result ?? null);
      req.onerror = () => reject(req.error);
    });
  } catch (e) {
    try {
      const raw = localStorage.getItem(LS_PREFIX + key);
      return raw ? JSON.parse(raw) : null;
    } catch (e2) {
      return null;
    }
  }
}

/**
 * 写入缓存（失败静默，不影响主流程）
 * @param {string} key - 缓存键
 * @param {any} value - 可结构化克隆的值
 * @returns {Promise<boolean>} 是否写入成功
 */
export async function setCache(key, value) {
  try {
    const db = await _open();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite');
      tx.objectStore(STORE).put(value, key);
      tx.oncomplete = () => resolve(true);
      tx.onerror = () => reject(tx.error);
    });
    return true;
  } catch (e) {
    try {
      localStorage.setItem(LS_PREFIX + key, JSON.stringify(value));
      return true;
    } catch (e2) {
      return false;
    }
  }
}

/**
 * 删除缓存
 * @param {string} key - 缓存键
 */
export async function delCache(key) {
  try {
    const db = await _open();
    await new Promise((resolve) => {
      const tx = db.transaction(STORE, 'readwrite');
      tx.objectStore(STORE).delete(key);
      tx.oncomplete = () => resolve(true);
      tx.onerror = () => resolve(false);
    });
  } catch (e) {
    localStorage.removeItem(LS_PREFIX + key);
  }
}
