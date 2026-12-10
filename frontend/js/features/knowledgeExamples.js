/**
 * @file 按知识范围聚合热门知识点，供练一练、对话示例与侧栏复用
 * @module features/knowledgeExamples
 */

import { API } from '../core/env.js';
import { getKnowledgeScope } from '../core/knowledgeScope.js';

/**
 * @typedef {object} HotConcept
 * @property {string} id - 节点 ID
 * @property {string} name - 节点名称
 * @property {string} major - 所属专业 ID
 * @property {string} category - 节点分类
 * @property {number} degree - 连接度（出入度之和）
 * @property {number} inDegree - 入度（用于判断入门节点）
 */

/** @type {Map<string, Promise<{majors: string[], items: HotConcept[]}>>} */
const _cache = new Map();

/** @param {string[]} majors */
function _key(majors) {
  return majors.slice().sort().join(',');
}

/**
 * 读取当前知识范围的热门知识点，按连接度降序返回。
 * @param {number} [limit] - 最多返回多少个；传 Infinity 可取全部
 * @returns {Promise<{majors: string[], items: HotConcept[]}>}
 */
export async function getScopedHotConcepts(limit = 12) {
  const majors = getKnowledgeScope().majors.slice();
  if (!majors.length) return { majors, items: [] };

  const key = _key(majors);
  let pending = _cache.get(key);
  if (!pending) {
    pending = (async () => {
      const graphs = await Promise.all(majors.map(async major => {
        try {
          const resp = await fetch(API + '/knowledge/graph?major=' + encodeURIComponent(major));
          if (!resp.ok) throw new Error('HTTP ' + resp.status);
          return { major, data: await resp.json() };
        } catch (e) {
          console.warn('[knowledgeExamples] 图谱加载失败', major, e);
          return null;
        }
      }));

      /** @type {HotConcept[]} */
      const items = [];
      for (const g of graphs) {
        if (!g || !Array.isArray(g.data.nodes)) continue;
        /** @type {Record<string, number>} */
        const degree = {};
        /** @type {Record<string, number>} */
        const inDegree = {};
        (g.data.edges || []).forEach(e => {
          degree[e.source] = (degree[e.source] || 0) + 1;
          degree[e.target] = (degree[e.target] || 0) + 1;
          inDegree[e.target] = (inDegree[e.target] || 0) + 1;
        });
        g.data.nodes
          .filter(n => n.category !== 'chapter')
          .forEach(n => {
            items.push({
              id: n.id,
              name: n.name || n.id,
              major: g.major,
              category: n.category || 'concept',
              degree: degree[n.id] || 0,
              inDegree: inDegree[n.id] || 0,
            });
          });
      }
      items.sort((a, b) => b.degree - a.degree);
      return { majors, items };
    })();
    _cache.set(key, pending);
  }

  const data = await pending;
  return { majors: data.majors, items: data.items.slice(0, limit) };
}

/** 知识范围变化后清空缓存（一般无需调用，缓存按专业组合分区）。 */
export function clearHotConceptCache() {
  _cache.clear();
}
