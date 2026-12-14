/**
 * @file 端侧语义检索（可选）：Transformers.js + ONNX Runtime Web 在浏览器内做向量化
 * @module core/localAi
 *
 * 设计取舍：
 * - 只在用户显式开启时加载，失败自动回退到服务端检索，不影响主流程；
 * - 采用中文语义模型 bge-small-zh-v1.5（与服务端同系，中文提问效果明显好于英文 MiniLM），
 *   首次需联网下载约 25 MB，之后由浏览器缓存，离线可用；
 * - 节点向量缓存在 IndexedDB，切换页面不重复计算（换模型时缓存 key 会升级）。
 */

import { getCache, setCache } from './idb.js';

const MODEL_ID = 'Xenova/bge-small-zh-v1.5';
const VECTOR_CACHE_KEY = 'localai:bge-small-zh:v1';
// 首次下载 ~24 MB，镜像慢时可能长时间无进展；超时后回退服务端检索，避免界面一直转圈
const LOAD_TIMEOUT_MS = 120000;
// wasm 运行时与 bundle 一起放在 vendor，避免依赖外部 CDN（离线可用）。
// 用页面 baseURI 定位，保证源码直出（/static/）与 Vite 生产构建（/static/dist/）都能找到 vendor。
const WASM_DIR = new URL('vendor/transformers/', document.baseURI).href;

let _embedderPromise = null;
let _cache = null; // { ids: string[], vectors: number[][] }

/**
 * 加载端侧模型（单例）
 * @param {(text: string) => void} [onStatus] - 进度回调
 * @returns {Promise<any>} feature-extraction pipeline
 */
export async function loadEmbedder(onStatus) {
  if (_embedderPromise) return _embedderPromise;
  _embedderPromise = _loadOnce(onStatus);
  try {
    return await _embedderPromise;
  } catch (e) {
    // 失败后清掉单例，下一次搜索可以重新尝试
    _embedderPromise = null;
    throw e;
  }
}

async function _loadOnce(onStatus) {
  onStatus?.('正在加载端侧运行时...');
  // 用变量形式的动态 import，避免打包/类型检查把 0.86 MB 的 vendor 文件纳入分析
  // 注意：本文件在 /static/js/core/，vendor 在 /static/vendor/
  const bundleUrl = new URL('../../vendor/transformers/transformers.min.js', import.meta.url).href;
  const mod = await import(bundleUrl);
  const { pipeline, env } = mod;
  env.allowLocalModels = false;
  env.allowRemoteModels = true;
  env.remoteHost = 'https://hf-mirror.com';
  env.remotePathTemplate = '{model}/resolve/{revision}/';
  if (env.backends?.onnx?.wasm) env.backends.onnx.wasm.wasmPaths = WASM_DIR;
  onStatus?.('正在下载模型（首次约 24 MB，可缓存）...');
  let timer;
  try {
    return await Promise.race([
      pipeline('feature-extraction', MODEL_ID, {
        quantized: true,
        progress_callback: (p) => {
          if (p && p.status === 'progress' && p.file) {
            onStatus?.(`下载 ${p.file} ${Math.round(p.progress || 0)}%`);
          }
        },
      }),
      new Promise((_, reject) => {
        timer = setTimeout(
          () => reject(new Error('端侧模型加载超时（网络较慢）')),
          LOAD_TIMEOUT_MS,
        );
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

async function _embed(text, onStatus) {
  const embedder = await loadEmbedder(onStatus);
  const out = await embedder(text, { pooling: 'mean', normalize: true });
  return Array.from(out.data);
}

function _nodeText(node) {
  return `${node.name || node.id}：${node.description || ''}`;
}

async function _ensureVectors(nodes, onStatus) {
  const ids = nodes.map((n) => n.id);
  if (_cache && _cache.ids.length === ids.length && _cache.ids.every((id, i) => id === ids[i])) {
    return _cache.vectors;
  }
  const cached = await getCache(VECTOR_CACHE_KEY);
  if (
    cached &&
    Array.isArray(cached.ids) &&
    cached.ids.length === ids.length &&
    cached.ids.every((id, i) => id === ids[i])
  ) {
    _cache = cached;
    return cached.vectors;
  }
  const vectors = [];
  for (let i = 0; i < nodes.length; i += 1) {
    onStatus?.(`本地向量化 ${i + 1}/${nodes.length}`);
    vectors.push(await _embed(_nodeText(nodes[i]), onStatus));
  }
  _cache = { ids, vectors };
  setCache(VECTOR_CACHE_KEY, _cache).catch(() => {});
  return vectors;
}

function _cosine(a, b) {
  let dot = 0;
  for (let i = 0; i < a.length; i += 1) dot += a[i] * b[i];
  return dot;
}

/**
 * 端侧语义检索：把查询与节点描述分别向量化后按余弦相似度排序
 * @param {Array<{id:string,name?:string,description?:string,category?:string}>} nodes - 图谱节点
 * @param {string} query - 查询
 * @param {number} [topK=8] - 返回条数
 * @param {(text: string) => void} [onStatus] - 进度回调
 * @returns {Promise<Array<object>>} 排序后的节点（带 score）
 */
export async function searchNodesLocally(nodes, query, topK = 8, onStatus) {
  const vectors = await _ensureVectors(nodes, onStatus);
  onStatus?.('正在计算相似度...');
  const qv = await _embed(query, onStatus);
  const scored = nodes.map((node, i) => ({ ...node, score: _cosine(qv, vectors[i]) }));
  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, topK);
}

/** 是否支持（WebAssembly 必备，WebGPU 仅加速） */
export function isSupported() {
  return typeof WebAssembly === 'object';
}
