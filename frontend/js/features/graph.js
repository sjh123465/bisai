/**
 * @file 知识图谱力导向可视化与节点检索定位
 * @module features/graph
 */
import { API } from '../core/env.js';
import { escapeHtml, jsStr, mdSafe } from '../core/render.js';
import { getKnowledgeScope } from '../core/knowledgeScope.js';
import { getMastery, getWrongCounts, recordAnswer } from '../core/localStore.js';
import { getCache, setCache } from '../core/idb.js';
import { hasLLMSettings } from '../core/llmSettings.js';
import { showToast } from '../components/ui.js';

// 端侧语义检索按需加载：不进主包，开启时再拉取 Transformers.js 适配层
let _localAiModule = null;
async function loadLocalAi() {
  if (!_localAiModule) _localAiModule = await import('../core/localAi.js');
  return _localAiModule;
}

  // ---------- 知识图谱可视化（力导向布局） ----------
  let graphData = null;
  // 当前专业与可选专业（多专业知识库）
  let graphMajor = localStorage.getItem('cm_graph_major') || 'cs';
  let graphMajors = [];
  const FALLBACK_MAJORS = [
    { id: 'cs', name: '计算机科学' },
    { id: 'math', name: '高等数学' },
    { id: 'physics', name: '大学物理' },
    { id: 'econ', name: '经济学' },
  ];
  let graphDragState = null;    // 当前拖拽的节点及渲染引用
  let graphJustDragged = false; // 拖拽后抑制误触发节点点击
  // 图谱增强：缩放 / 分类筛选 / hover 数据联动
  let graphNodeEls = {};        // id -> {circle, text, bg, category}
  let graphEdgeEls = [];        // [{source, target, line}]
  let graphDegree = {};         // id -> 连接度
  let graphHiddenCats = new Set();
  let graphMastery = {};        // id -> 掌握度
  let graphWrong = {};          // id -> 错题次数
  let graphPrereq = {};         // id -> [前置节点名]
  let graphZoom = 1;

  /** 图谱 hover 数据全部来自浏览器本地个人学情，不再请求服务端。 */
  function loadGraphMeta() {
    graphMastery = getMastery();
    graphWrong = getWrongCounts();
  }

  /** 填充专业下拉框：只显示「知识库」中勾选的专业；接口失败时使用本地兜底列表。 */
  async function ensureMajorSelect() {
    const sel = document.getElementById('graph-major');
    if (!sel) return [];
    if (!graphMajors.length) {
      try {
        const resp = await fetch(API + '/knowledge/majors');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        graphMajors = Array.isArray(data.majors) && data.majors.length
          ? data.majors : FALLBACK_MAJORS;
      } catch (_) {
        graphMajors = FALLBACK_MAJORS;
      }
    }
    // 只允许选择当前知识范围中的专业，不再把全部图谱都列出来
    const allowedIds = getKnowledgeScope().majors;
    let allowed = graphMajors.filter(m => allowedIds.includes(m.id));
    if (!allowed.length && allowedIds.length) {
      allowed = allowedIds.map(id => ({ id, name: id }));
    }
    if (!allowed.length) {
      sel.innerHTML = '<option value="">请先在「知识库」勾选专业</option>';
      sel.disabled = true;
      return [];
    }
    sel.innerHTML = allowed
      .map(m => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.name)}</option>`)
      .join('');
    sel.disabled = allowed.length <= 1;
    // 当前专业不在范围内时自动切到第一个可选专业
    if (!allowedIds.includes(graphMajor)) {
      graphMajor = allowed[0].id;
      localStorage.setItem('cm_graph_major', graphMajor);
    }
    sel.value = graphMajor;
    return allowed;
  }

  function majorName(id = graphMajor) {
    const list = graphMajors.length ? graphMajors : FALLBACK_MAJORS;
    const found = list.find(m => m.id === id);
    return found ? found.name : id;
  }

  /** 图例只展示当前图谱实际存在的分类 */
  function applyGraphLegend(nodes) {
    const cats = new Set((nodes || []).map(n => n.category || 'concept'));
    document.querySelectorAll('.legend-item').forEach(el => {
      el.style.display = cats.has(el.dataset.cat) ? '' : 'none';
    });
  }

  /** 搜索框占位符使用当前专业的节点示例 */
  function updateSearchPlaceholder(nodes) {
    const el = document.getElementById('quick-search');
    if (!el) return;
    const names = (nodes || [])
      .filter(n => n.category !== 'chapter')
      .slice(0, 2)
      .map(n => n.name || n.id);
    el.placeholder = names.length ? `搜索：${names.join('、')}...` : '搜索知识点...';
  }

  async function loadGraph() {
    const statsEl = document.getElementById('graph-stats');
    const loader = document.getElementById('graph-loader');
    const allowed = await ensureMajorSelect();
    if (!allowed.length) {
      // 纯书架模式：没有勾选任何专业，不展示任何专业图谱
      graphData = null;
      graphNodeEls = {};
      graphEdgeEls = [];
      const svg = document.getElementById('graph-svg');
      if (svg) svg.innerHTML = '';
      hideGraphDetail();
      applyGraphLegend([]);
      updateSearchPlaceholder([]);
      statsEl.textContent = '当前知识范围未包含专业，请先在右上角「知识库」勾选专业';
      loader.classList.add('hidden');
      return;
    }
    const major = graphMajor;
    const cacheKey = 'knowledge_graph:' + major;
    statsEl.textContent = '加载中...';
    loader.classList.remove('hidden');
    let painted = false;

    // 先用 IndexedDB 缓存秒开，再拉最新数据校正
    try {
      const cached = await getCache(cacheKey);
      if (cached && Array.isArray(cached.nodes) && cached.nodes.length) {
        graphData = cached;
        statsEl.textContent = `共 ${cached.nodes.length} 节点 · ${cached.edges.length} 边 · ${majorName(major)}（本地缓存）`;
        loadGraphMeta();
        rebuildPrereq();
        renderGraph(cached);
        applyGraphLegend(cached.nodes);
        updateSearchPlaceholder(cached.nodes);
        painted = true;
        loader.classList.add('hidden');
      }
    } catch (e) {
      console.warn('[graph] 本地缓存读取失败', e);
    }

    try {
      const resp = await fetch(API + '/knowledge/graph?major=' + encodeURIComponent(major));
      // 条件请求命中 ETag：沿用已渲染数据
      if (resp.status === 304) {
        if (!painted) statsEl.textContent = '图谱未变化';
        loader.classList.add('hidden');
        return;
      }
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const fresh = await resp.json();
      // 加载期间用户切了专业，丢弃过期响应
      if (major !== graphMajor) return;
      if (!Array.isArray(fresh.nodes) || fresh.nodes.length === 0) {
        graphData = { nodes: [], edges: [] };
        applyGraphLegend([]);
        updateSearchPlaceholder([]);
        statsEl.textContent = `${majorName(major)}暂无图谱数据`;
        loader.classList.add('hidden');
        return;
      }
      const changed = !painted
        || !graphData
        || fresh.nodes.length !== graphData.nodes.length
        || fresh.edges.length !== graphData.edges.length;
      graphData = fresh;
      statsEl.textContent = `共 ${fresh.nodes.length} 节点 · ${fresh.edges.length} 边 · ${majorName(major)}`;
      applyGraphLegend(fresh.nodes);
      updateSearchPlaceholder(fresh.nodes);
      if (changed) {
        loadGraphMeta();
        rebuildPrereq();
        renderGraph(fresh);
      }
      setCache(cacheKey, fresh).catch(() => {});
    } catch (e) {
      if (!painted) statsEl.textContent = '加载失败，可切换专业重试：' + e.message;
    } finally {
      loader.classList.add('hidden');
    }
  }

  /** 切换图谱专业并重新加载。 */
  function switchGraphMajor(majorId) {
    if (!majorId || majorId === graphMajor) return;
    if (!getKnowledgeScope().majors.includes(majorId)) return;
    graphMajor = majorId;
    localStorage.setItem('cm_graph_major', majorId);
    graphData = null;
    const svg = document.getElementById('graph-svg');
    if (svg) svg.innerHTML = '';
    loadGraph();
  }

  /** 知识范围变化后同步图谱：更新下拉框，当前专业越界时自动切换。 */
  async function refreshGraphScope() {
    await ensureMajorSelect();
    const panel = document.getElementById('panel-graph');
    if (panel && !panel.classList.contains('hidden')) loadGraph();
  }

  // 6 类节点颜色 —— 低饱和墨阶，选中态统一用朱砂
  const categoryColors = {
    chapter:    '#6B665E',
    structure:  '#8A7B5C',
    algorithm:  '#4F6B4A',
    operation:  '#9A6B2F',
    paradigm:   '#A8442E',
    concept:    '#3E5C76',
  };
  const categoryLabels = {
    chapter: '章节', structure: '数据结构', algorithm: '算法',
    operation: '操作', paradigm: '范式', concept: '概念',
  };

  /**
   * 力导向布局渲染知识图谱（边 → 圆 → 标签 三层，避免标签被节点遮挡）。
   * @param {{nodes: Array<{id:string,name?:string,category?:string}>, edges: Array<{source:string,target:string}>}} data
   * @returns {void}
   */
  function renderGraph(data) {
    const svg = document.getElementById('graph-svg');
    const width = svg.clientWidth || 900;
    // 用实际渲染高度，避免布局按 600px 计算导致底部节点被容器裁掉
    const height = svg.clientHeight || 600;
    const css = getComputedStyle(document.documentElement);
    const paperRaised = css.getPropertyValue('--paper-raised').trim() || '#FBF8F1';
    const inkColor = css.getPropertyValue('--ink').trim() || '#1F1D1A';
    const lineColor = css.getPropertyValue('--line').trim() || '#DDD5C6';
    svg.innerHTML = '';

    // 为每个节点分配位置（圆形布局 + 轻微随机偏移）
    const nodes = data.nodes.map(n => {
      const angle = Math.random() * Math.PI * 2;
      const radius = 180 + Math.random() * 60;
      return {
        id: n.id, name: n.name || n.id, category: n.category || 'concept',
        x: width/2 + Math.cos(angle) * radius,
        y: height/2 + Math.sin(angle) * radius,
        vx: 0, vy: 0, r: 7,
      };
    });
    const nodeMap = Object.fromEntries(nodes.map(n => [n.id, n]));
    const edges = data.edges
      .map(e => ({source: e.source, target: e.target}))
      .filter(e => nodeMap[e.source] && nodeMap[e.target]);

    // 连接度 → 节点半径（枢纽节点更大）
    const degree = {};
    for (const e of edges) {
      degree[e.source] = (degree[e.source] || 0) + 1;
      degree[e.target] = (degree[e.target] || 0) + 1;
    }
    for (const n of nodes) n.r = 6 + Math.min(9, (degree[n.id] || 0) * 1.1);

    // 力导向模拟（斥力 + 弹簧 + 中心引力，180 次迭代）
    for (let iter = 0; iter < 180; iter++) {
      const cooling = 1 - iter / 200;  // 逐步冷却防震荡
      // 排斥力（库仑斥力，距离截断避免无限大）
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = nodes[i], b = nodes[j];
          let dx = a.x - b.x, dy = a.y - b.y;
          let dist = Math.sqrt(dx*dx + dy*dy) || 1;
          if (dist < 1) { dx = Math.random() - 0.5; dy = Math.random() - 0.5; dist = 1; }
          const force = Math.min(3000 / (dist * dist), 2.5);
          a.vx += dx/dist * force * cooling; a.vy += dy/dist * force * cooling;
          b.vx -= dx/dist * force * cooling; b.vy -= dy/dist * force * cooling;
        }
      }
      // 弹簧引力（边）
      for (const e of edges) {
        const a = nodeMap[e.source], b = nodeMap[e.target];
        const dx = b.x - a.x, dy = b.y - a.y;
        const dist = Math.sqrt(dx*dx + dy*dy) || 1;
        const rest = 118 + a.r + b.r;
        const force = (dist - rest) * 0.02;
        a.vx += dx/dist * force; a.vy += dy/dist * force;
        b.vx -= dx/dist * force; b.vy -= dy/dist * force;
      }
      // 中心引力（弱） + 阻尼 + 应用
      const cx = width/2, cy = height/2;
      for (const n of nodes) {
        n.vx += (cx - n.x) * 0.003;
        n.vy += (cy - n.y) * 0.003;
        n.vx *= 0.82; n.vy *= 0.82;
        n.x += n.vx; n.y += n.vy;
      }
    }
    // 碰撞分离：保证节点 + 标签互不重叠
    for (let pass = 0; pass < 60; pass++) {
      for (let i = 0; i < nodes.length; i++) {
        for (let j = i + 1; j < nodes.length; j++) {
          const a = nodes[i], b = nodes[j];
          const minDist = a.r + b.r + 26;
          let dx = a.x - b.x, dy = a.y - b.y;
          let dist = Math.sqrt(dx*dx + dy*dy) || 0.01;
          if (dist < minDist) {
            const push = (minDist - dist) / 2;
            const ux = dx/dist, uy = dy/dist;
            a.x += ux * push; a.y += uy * push;
            b.x -= ux * push; b.y -= uy * push;
          }
        }
      }
    }
    // 标签避让交给渲染阶段的智能选位处理，这里只做边界收缩
    for (const n of nodes) {
      n.x = Math.max(34, Math.min(width - 34, n.x));
      n.y = Math.max(30, Math.min(height - n.r - 32, n.y));
    }

    // 渲染边
    const edgeEls = [];
    for (const e of edges) {
      const a = nodeMap[e.source], b = nodeMap[e.target];
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('x1', a.x); line.setAttribute('y1', a.y);
      line.setAttribute('x2', b.x); line.setAttribute('y2', b.y);
      line.setAttribute('class', 'graph-edge');
      svg.appendChild(line);
      edgeEls.push({...e, line});
    }
    // 渲染节点：分两层绘制 —— 先画全部圆形，再统一画全部标签
    // 这样任何节点的圆都不会盖住其他节点的文字
    const nodeEls = {};

    // ---- 第一层：圆形节点 ----
    for (const n of nodes) {
      const color = categoryColors[n.category] || '#6366f1';
      const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
      circle.setAttribute('cx', n.x); circle.setAttribute('cy', n.y);
      circle.setAttribute('r', n.r);
      circle.setAttribute('fill', color);
      circle.setAttribute('stroke', paperRaised);
      circle.setAttribute('stroke-width', 1.2);
      circle.setAttribute('class', 'graph-node');
      circle.setAttribute('data-id', n.id);
      circle.setAttribute('data-name', n.name);
      circle.setAttribute('data-category', n.category);
      // 原生 SVG tooltip（hover 显示类型和连接度）
      const deg = degree[n.id] || 0;
      circle.innerHTML = `<title>${escapeHtml(n.name)}\n类型：${escapeHtml(categoryLabels[n.category] || n.category)}\n连接度：${deg}</title>`;
      circle.onmouseenter = (ev) => {
        circle.setAttribute('stroke', '#A8442E');
        circle.setAttribute('stroke-width', 2);
        // 同类型节点保持，其他类型淡出
        Object.values(nodeEls).forEach(ne => {
          if (ne.circle) ne.circle.style.opacity = ne.circle.dataset.category === n.category ? '1' : '0.28';
        });
        showGraphTooltip(ev, n, deg, categoryLabels);
      };
      circle.onmousemove = (ev) => showGraphTooltip(ev, n, deg, categoryLabels);
      circle.onmouseleave = () => {
        circle.setAttribute('stroke', paperRaised);
        circle.setAttribute('stroke-width', 1.2);
        Object.values(nodeEls).forEach(ne => {
          if (ne.circle) ne.circle.style.opacity = '1';
        });
        hideGraphTooltip();
      };
      circle.onclick = () => {
        if (graphJustDragged) { graphJustDragged = false; return; }
        showGraphDetail(n);
      };
      svg.appendChild(circle);
      nodeEls[n.id] = {circle, text: null, category: n.category};

      // ---- 拖拽交互 ----
      circle.addEventListener('pointerdown', (ev) => {
        ev.preventDefault(); ev.stopPropagation();
        graphDragState = {node: n, svg, width, height, nodeEls, edgeEls, nodeMap};
      });
      circle.addEventListener('pointerenter', () => {
        circle.setAttribute('stroke', '#A8442E');
        circle.setAttribute('stroke-width', 2);
      });
      circle.addEventListener('pointerleave', () => {
        circle.setAttribute('stroke', paperRaised);
        circle.setAttribute('stroke-width', 1.2);
      });
    }

    // ---- 第二层：全部文字标签（永远在所有圆之上，自动避让 + 半透明底衬） ----
    const placed = [];
    // 连接度高的节点优先选位，重要标签优先获得最佳位置
    const labelOrder = [...nodes].sort((a, b) => (degree[b.id] || 0) - (degree[a.id] || 0));

    for (const n of labelOrder) {
      const label = n.name.length > 10 ? n.name.slice(0, 10) + '…' : n.name;
      const w = label.length * 11 + 8;
      const h = 15;
      // 8 个候选方位：下/上/右/左 + 四个对角
      const cands = [
        { x: n.x - w / 2, y: n.y + n.r + 4 },
        { x: n.x - w / 2, y: n.y - n.r - 4 - h },
        { x: n.x + n.r + 4, y: n.y - h / 2 },
        { x: n.x - n.r - 4 - w, y: n.y - h / 2 },
        { x: n.x + n.r * 0.7 + 2, y: n.y + n.r * 0.7 + 2 },
        { x: n.x - n.r * 0.7 - 2 - w, y: n.y + n.r * 0.7 + 2 },
        { x: n.x + n.r * 0.7 + 2, y: n.y - n.r * 0.7 - 2 - h },
        { x: n.x - n.r * 0.7 - 2 - w, y: n.y - n.r * 0.7 - 2 - h },
      ];
      const overlapArea = (a, b) => {
        const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        return ox > 0 && oy > 0 ? ox * oy : 0;
      };
      // 逐候选计算惩罚分，取重叠最少的位置（而不是硬塞第一个）
      let box = cands[0], bestPenalty = Infinity;
      for (const c of cands) {
        const rr = { ...c, w, h };
        let penalty = 0;
        // 越界惩罚
        penalty += (Math.max(0, 2 - c.x) + Math.max(0, c.x + w - (width - 2))) * 400;
        penalty += (Math.max(0, 2 - c.y) + Math.max(0, c.y + h - (height - 2))) * 400;
        // 与其他已放置标签的重叠面积
        for (const p of placed) penalty += overlapArea(rr, p) * 3;
        // 与其他节点圆的重叠
        for (const o of nodes) {
          if (o === n) continue;
          const nx = Math.max(c.x, Math.min(o.x, c.x + w));
          const ny = Math.max(c.y, Math.min(o.y, c.y + h));
          const ddx = o.x - nx, ddy = o.y - ny;
          if (ddx * ddx + ddy * ddy < (o.r + 1) * (o.r + 1)) penalty += 300;
        }
        if (penalty < bestPenalty) { bestPenalty = penalty; box = c; }
        if (penalty === 0) break;
      }
      placed.push({ ...box, w, h });

      // 半透明底衬：即使节点密集，文字也清晰可读
      const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      bg.setAttribute('x', box.x); bg.setAttribute('y', box.y);
      bg.setAttribute('width', w); bg.setAttribute('height', h);
      bg.setAttribute('rx', 2);
      bg.setAttribute('fill', paperRaised);
      bg.setAttribute('stroke', lineColor);
      bg.setAttribute('stroke-width', 0.6);
      bg.setAttribute('class', 'graph-label-bg');
      svg.appendChild(bg);

      const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      text.setAttribute('x', box.x + w / 2);
      text.setAttribute('y', box.y + h / 2 + 4);
      text.setAttribute('class', 'graph-node label');
      text.setAttribute('text-anchor', 'middle');
      text.setAttribute('fill', inkColor);
      text.textContent = label;
      svg.appendChild(text);
      nodeEls[n.id].text = text;
      nodeEls[n.id].bg = bg;
    }


    // 全局拖拽监听（只挂载一次）
    if (!svg._dragInit) {
      svg._dragInit = true;
      svg.addEventListener('pointermove', (ev) => {
        if (!graphDragState) return;
        const st = graphDragState, n = st.node;
        const pt = st.svg.createSVGPoint();
        pt.x = ev.clientX; pt.y = ev.clientY;
        const p = pt.matrixTransform(st.svg.getScreenCTM().inverse());
        if (Math.abs(p.x - n.x) > 1 || Math.abs(p.y - n.y) > 1) graphJustDragged = true;
        n.x = Math.max(34, Math.min(st.width - 34, p.x));
        n.y = Math.max(30, Math.min(st.height - 46, p.y));
        const els = st.nodeEls[n.id];
        els.circle.setAttribute('cx', n.x); els.circle.setAttribute('cy', n.y);
        // 拖拽时标签固定在节点下方，底衬同步移动
        const tw = els.text.textContent.length * 11 + 8;
        els.text.setAttribute('x', n.x);
        els.text.setAttribute('y', n.y + n.r + 15.5);
        if (els.bg) {
          els.bg.setAttribute('x', n.x - tw / 2);
          els.bg.setAttribute('y', n.y + n.r + 4);
          els.bg.setAttribute('width', tw);
        }
        for (const e of st.edgeEls) {
          const a = st.nodeMap[e.source], b = st.nodeMap[e.target];
          if (e.source === n.id) { e.line.setAttribute('x1', a.x); e.line.setAttribute('y1', a.y); }
          if (e.target === n.id) { e.line.setAttribute('x2', b.x); e.line.setAttribute('y2', b.y); }
        }
      });
      svg.addEventListener('pointerup', () => { graphDragState = null; });
      svg.addEventListener('pointerleave', () => { graphDragState = null; });
    }

    // 暴露渲染结果给筛选 / 缩放 / hover 模块
    graphNodeEls = nodeEls;
    graphEdgeEls = edgeEls;
    graphDegree = degree;
    initGraphZoom(svg, width, height);
    applyGraphFilter();
    applyLabelDensity();
  }

  /** 点击节点：展示描述、前置/后继与「就此提问」入口 */
  async function showGraphDetail(node) {
    const box = document.getElementById('graph-detail');
    if (!box) return;
    box.classList.remove('hidden');
    box.innerHTML = `<div class="graph-detail-head"><strong>${escapeHtml(node.name)}</strong>
      <span class="footnote">加载中…</span></div>`;
    try {
      const resp = await fetch(
        `${API}/knowledge/node/${encodeURIComponent(node.id)}?major=${encodeURIComponent(graphMajor)}`
      );
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      const info = data.node || {};
      const upNodes = data.upstream || [];
      const downNodes = data.downstream || [];
      const upNames = upNodes.map(x => x.name || x.id);
      const downNames = downNodes.map(x => x.name || x.id);
      const link = (x) => `<button class="tool-link" onclick="focusGraphNode(${jsStr(x.id)})">${escapeHtml(x.name || x.id)}</button>`;
      const up = upNodes.map(link);
      const down = downNodes.map(link);
      const name = info.name || node.name;
      const category = categoryLabels[info.category] || info.category || '';
      const desc = String(info.description || '').trim();
      // 把图谱上下文一起带进提问，AI 不必再猜节点含义与前后关系
      const ask = [
        `我在知识图谱里看到「${name}」${category ? `（${category}）` : ''}。`,
        desc ? `简介：${desc}` : '',
        upNames.length ? `前置知识：${upNames.join('、')}。` : '',
        downNames.length ? `后继知识：${downNames.join('、')}。` : '',
        '请结合这些关系系统讲解它，并给出一个具体例子。',
      ].filter(Boolean).join(' ');
      box.innerHTML = `
        <div class="graph-detail-head">
          <strong>${escapeHtml(name)}</strong>
          <span class="footnote">${escapeHtml(category)}</span>
          <button class="tool-link ml-auto" onclick="hideGraphDetail()">收起</button>
        </div>
        <p>${escapeHtml(desc || '暂无描述')}</p>
        ${up.length ? `<p class="footnote">前置：${up.join('、')}</p>` : ''}
        ${down.length ? `<p class="footnote">后继：${down.join('、')}</p>` : ''}
        <div class="graph-actions">
          <button class="btn btn-ghost btn-sm" onclick="sendQuick(${jsStr(ask)})">结合图谱提问</button>
          <button class="btn btn-ghost btn-sm"
            onclick="quickExam(${jsStr(node.id)},${jsStr(graphMajor === 'cs' ? '编程题' : '任意题型')})">练一题</button>
          <button class="btn btn-primary btn-sm" onclick="openGraphCanvas(${jsStr(node.id)})">进入学习画布</button>
        </div>`;
    } catch (e) {
      box.innerHTML = `<p class="footnote">详情加载失败：${escapeHtml(e.message)}</p>`;
    }
  }

  function hideGraphDetail() {
    document.getElementById('graph-detail')?.classList.add('hidden');
  }

  // ---------- 图谱学习画布：微讲解 → 练一题 → 缺口 → 补练 ----------
  let canvasNode = null;
  let canvasQuestion = null;
  let canvasAnswered = false;
  let _canvasToken = 0;

  function _canvasEl() { return document.getElementById('graph-canvas'); }

  function openGraphCanvas(nodeId) {
    const node = (graphData?.nodes || []).find(n => n.id === nodeId);
    if (!node) {
      showToast('图谱数据尚未加载，请稍后重试', 'info');
      return;
    }
    canvasNode = { id: node.id, name: node.name || node.id, category: node.category || 'concept' };
    canvasQuestion = null;
    canvasAnswered = false;
    _canvasEl()?.classList.remove('hidden');
    renderGraphCanvas();
    _canvasEl()?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function closeGraphCanvas() {
    _canvasEl()?.classList.add('hidden');
    canvasNode = null;
    canvasQuestion = null;
    canvasAnswered = false;
  }

  /** 渲染学习画布：节点描述 + 前置掌握情况 + 出题入口，全部留在图谱 Tab 内。 */
  async function renderGraphCanvas() {
    const body = document.getElementById('graph-canvas-body');
    if (!body || !canvasNode) return;
    const node = canvasNode;
    const title = document.getElementById('graph-canvas-title');
    if (title) title.textContent = node.name;
    const token = ++_canvasToken;
    body.innerHTML = '<p class="footnote">正在读取节点与前置关系…</p>';

    let info = {};
    let upstream = [];
    let downstream = [];
    try {
      const resp = await fetch(
        `${API}/knowledge/node/${encodeURIComponent(node.id)}?major=${encodeURIComponent(graphMajor)}`
      );
      if (resp.ok) {
        const data = await resp.json();
        info = data.node || {};
        upstream = Array.isArray(data.upstream) ? data.upstream : [];
        downstream = Array.isArray(data.downstream) ? data.downstream : [];
      }
    } catch (_) {
      // 详情接口失败时退回本地图谱边，画布仍可使用
    }
    if (token !== _canvasToken || !canvasNode || canvasNode.id !== node.id) return;

    if (!upstream.length && graphData) {
      const byId = Object.fromEntries((graphData.nodes || []).map(n => [n.id, n]));
      upstream = (graphData.edges || [])
        .filter(e => e.target === node.id)
        .map(e => byId[e.source])
        .filter(Boolean);
    }

    const mastery = getMastery();
    const chips = upstream.map(p => {
      const score = mastery[p.id];
      const missing = score === undefined || score === null || score < 0.6;
      const label = `${escapeHtml(p.name || p.id)}${missing ? ' · 缺失' : ` · ${Math.round(score * 100)}%`}`;
      return `
        <div class="flex items-center gap-2 flex-wrap">
          <span class="tag ${missing ? 'tag-warning' : ''}">${label}</span>
          <button class="tool-link" onclick="graphCanvasPractice(${jsStr(p.id)})">补练</button>
          <button class="tool-link" onclick="focusGraphNode(${jsStr(p.id)})">定位</button>
        </div>`;
    }).join('');
    const desc = String(info.description || '').trim();
    const category = categoryLabels[info.category || node.category] || '';

    body.innerHTML = `
      <div class="canvas-grid">
        <div class="canvas-step">
          <div class="canvas-step-title"><span>01</span>微讲解</div>
          <p>${escapeHtml(desc || '该节点暂无描述，可直接让 AI 用三句话讲清。')}</p>
          <div class="flex flex-wrap gap-2 mt-2">
            <button class="btn btn-ghost btn-xs" onclick="graphCanvasExplain()">AI 三句话讲解</button>
          </div>
          <div id="canvas-explain-ai" class="footnote mt-2"></div>
        </div>
        <div class="canvas-step">
          <div class="canvas-step-title"><span>02</span>练一题</div>
          <p class="footnote">${escapeHtml(category)} · 答完立即判分并更新本地掌握度</p>
          <div id="canvas-question" class="mt-2">
            <button class="btn btn-primary btn-xs" onclick="graphCanvasPractice()">生成一道选择题</button>
          </div>
        </div>
        <div class="canvas-step" id="canvas-gap-step">
          <div class="canvas-step-title"><span>03</span>缺口与补练</div>
          ${chips ? `<div class="space-y-2">${chips}</div>` : '<p class="footnote">该节点暂无前置关系；练完仍不稳可继续练当前知识点。</p>'}
          ${downstream.length ? `<p class="footnote mt-2">后继：${downstream.slice(0, 3).map(d =>
            `<button class="tool-link" onclick="openGraphCanvas(${jsStr(d.id)})">${escapeHtml(d.name || d.id)}</button>`
          ).join('、')}</p>` : ''}
        </div>
      </div>`;
  }

  async function graphCanvasExplain() {
    if (!canvasNode) return;
    if (!hasLLMSettings()) {
      window.requireLLMConfigured?.();
      return;
    }
    const box = document.getElementById('canvas-explain-ai');
    if (!box) return;
    box.textContent = 'AI 正在组织三句话讲解…';
    try {
      const resp = await fetch(API + '/chat/quick', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: `请用 3 句话讲清「${canvasNode.name}」：它是什么、为什么重要、一个常见误区。不要展开长文。`,
          majors: [graphMajor],
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
      box.innerHTML = mdSafe(data.answer || '（未返回内容）');
    } catch (e) {
      box.textContent = '讲解失败：' + (e.message || e);
    }
  }

  /** 生成一道选择题；传入 nodeId 时先切换画布节点（用于补练前置）。 */
  async function graphCanvasPractice(nodeId) {
    if (nodeId && (!canvasNode || canvasNode.id !== nodeId)) {
      const node = (graphData?.nodes || []).find(n => n.id === nodeId);
      if (node) {
        canvasNode = { id: node.id, name: node.name || node.id, category: node.category || 'concept' };
        canvasQuestion = null;
        canvasAnswered = false;
        // 必须等画布重新渲染完成，否则 #canvas-question 已被清空，补练会静默失效
        await renderGraphCanvas();
      }
    }
    if (!canvasNode) return;
    if (nodeId && canvasNode.id !== nodeId) return;
    if (!hasLLMSettings()) {
      window.requireLLMConfigured?.();
      return;
    }
    const box = document.getElementById('canvas-question');
    if (!box) return;
    box.innerHTML = '<p class="footnote">AI 正在出题…</p>';
    try {
      const resp = await fetch(API + '/exam/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          concept: canvasNode.name,
          qtype: 'choice',
          difficulty: 'medium',
          major: graphMajor,
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.question) {
        throw new Error(data.error || data.detail || 'AI 未返回有效题目');
      }
      canvasQuestion = data.question;
      canvasAnswered = false;
      renderCanvasQuestion(canvasQuestion);
    } catch (e) {
      box.innerHTML = `<p class="msg-err">出题失败：${escapeHtml(e.message || String(e))}</p>`;
    }
  }

  function renderCanvasQuestion(q) {
    const box = document.getElementById('canvas-question');
    if (!box) return;
    const options = Array.isArray(q.options) ? q.options : [];
    let controls = '';
    if (q.type === 'choice' && options.length) {
      controls = `<div class="canvas-options">${options.map((o, i) => {
        const raw = String(o);
        const display = /^\s*[A-Ha-h]\s*[.、:：)]/.test(raw)
          ? raw
          : String.fromCharCode(65 + i) + '. ' + raw;
        return `<button class="canvas-option" onclick="graphCanvasAnswer(${jsStr(display)}, this)">${escapeHtml(display)}</button>`;
      }).join('')}</div>`;
    } else if (q.type === 'judge') {
      controls = `<div class="canvas-options">
        <button class="canvas-option" onclick="graphCanvasAnswer('正确', this)">正确</button>
        <button class="canvas-option" onclick="graphCanvasAnswer('错误', this)">错误</button>
      </div>`;
    } else {
      controls = '<p class="footnote">这道题不是选择题，请到「练一练」提交；画布可先继续补前置。</p>';
    }
    box.innerHTML = `
      <p class="text-xs text-slate-200 leading-relaxed">${mdSafe(q.question || '（题干为空）')}</p>
      ${controls}
      <div id="canvas-answer-result" class="mt-2"></div>
      <button class="tool-link mt-2" onclick="graphCanvasPractice()">换一题</button>`;
  }

  async function graphCanvasAnswer(selected, btn) {
    if (!canvasQuestion || canvasAnswered) return;
    canvasAnswered = true;
    if (btn instanceof HTMLElement) btn.classList.add('selected');
    document.getElementById('canvas-question')?.querySelectorAll('.canvas-option').forEach(b => {
      b.disabled = true;
      b.classList.add('opacity-60');
    });
    const q = canvasQuestion;
    const result = document.getElementById('canvas-answer-result');
    if (result) result.innerHTML = '<p class="footnote">判分中…</p>';
    try {
      const resp = await fetch(API + '/exam/grade', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, answer: String(selected) }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || ('HTTP ' + resp.status));
      const correct = data.correct === true;
      // 关闭画布后 canvasNode 可能已清空；判分结果仍按题目自身的知识点归档
      const nodeId = q.concept_id || canvasNode?.id;
      const nodeName = q.concept || canvasNode?.name;
      if (nodeId) recordAnswer(nodeId, nodeName || nodeId, q, selected, correct);
      if (result) {
        result.innerHTML = `
          <div class="hint-box">${correct ? '✓ 通过' : '✗ 未通过'}
            ${q.explanation ? `<p class="mt-1">${escapeHtml(q.explanation)}</p>` : ''}
            ${data.feedback ? `<p class="mt-1">${escapeHtml(data.feedback)}</p>` : ''}
          </div>
          ${correct
            ? '<button class="btn btn-ghost btn-xs mt-2" onclick="graphCanvasPractice()">再练一题</button>'
            : '<p class="footnote mt-1">先看「缺口与补练」，补上前置再回来。</p>'}`;
      }
      document.getElementById('canvas-gap-step')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      window.refreshTodayStats?.();
      window.refreshPersonalRadar?.();
      window.loadSideWeak?.();
    } catch (e) {
      canvasAnswered = false;
      if (result) result.innerHTML = `<p class="msg-err">判分失败：${escapeHtml(e.message || String(e))}</p>`;
    }
  }

  /** 从边关系推导每个节点的前置知识点（边的 source → target） */
  function rebuildPrereq() {
    if (!graphData) return;
    const byId = Object.fromEntries((graphData.nodes || []).map(n => [n.id, n.name || n.id]));
    graphPrereq = {};
    for (const e of (graphData.edges || [])) {
      (graphPrereq[e.target] = graphPrereq[e.target] || []).push(byId[e.source] || e.source);
    }
  }

  /** 分类筛选：点击图例隐藏 / 显示某一类节点（连带隐藏其边） */
  function toggleGraphCategory(cat) {
    if (graphHiddenCats.has(cat)) graphHiddenCats.delete(cat);
    else graphHiddenCats.add(cat);
    applyGraphFilter();
  }

  function resetGraphFilter() {
    graphHiddenCats.clear();
    applyGraphFilter();
  }

  function applyGraphFilter() {
    for (const els of Object.values(graphNodeEls)) {
      const hidden = graphHiddenCats.has(els.category);
      const disp = hidden ? 'none' : '';
      if (els.circle) els.circle.style.display = disp;
      if (els.text) els.text.style.display = disp;
      if (els.bg) els.bg.style.display = disp;
    }
    for (const e of graphEdgeEls) {
      const a = graphNodeEls[e.source], b = graphNodeEls[e.target];
      const hidden = (a && graphHiddenCats.has(a.category)) || (b && graphHiddenCats.has(b.category));
      if (e.line) e.line.style.display = hidden ? 'none' : '';
    }
    document.querySelectorAll('.legend-item').forEach(el => {
      const off = graphHiddenCats.has(el.dataset.cat);
      el.style.opacity = off ? '0.35' : '1';
      el.style.textDecoration = off ? 'line-through' : '';
    });
  }

  /** 缩小视图只保留高权重（连接度高）节点标签，放大后全部展示 */
  function applyLabelDensity() {
    const entries = Object.entries(graphNodeEls);
    if (!entries.length) return;
    const sorted = entries.slice().sort((a, b) => (graphDegree[b[0]] || 0) - (graphDegree[a[0]] || 0));
    const limit = graphZoom < 0.9 ? 10 : graphZoom < 1.3 ? 22 : graphZoom < 1.8 ? 40 : sorted.length;
    const keep = new Set(sorted.slice(0, limit).map(x => x[0]));
    for (const [id, els] of entries) {
      if (!els.text) continue;
      const show = keep.has(id);
      els.text.style.display = show ? '' : 'none';
      if (els.bg) els.bg.style.display = show ? '' : 'none';
    }
    // 被分类筛选隐藏的节点保持隐藏
    if (graphHiddenCats.size) applyGraphFilter();
  }

  /** 滚轮缩放（以鼠标位置为中心），viewBox 越大=越缩小 */
  function initGraphZoom(svg, width, height) {
    if (svg._zoomInit) return;
    svg._zoomInit = true;
    svg.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      const rect = svg.getBoundingClientRect();
      const vb = (svg.getAttribute('viewBox') || `0 0 ${width} ${height}`).split(/\s+/).map(Number);
      let [x, y, w, h] = vb;
      const factor = ev.deltaY > 0 ? 1.15 : 0.87;
      const nw = w * factor;
      const minW = width / 4, maxW = width * 1.5;
      if (nw < minW || nw > maxW) return;
      const mx = x + ((ev.clientX - rect.left) / rect.width) * w;
      const my = y + ((ev.clientY - rect.top) / rect.height) * h;
      const ratio = nw / w;
      x = mx - (mx - x) * ratio;
      y = my - (my - y) * ratio;
      h = h * ratio;
      svg.setAttribute('viewBox', `${x} ${y} ${nw} ${h}`);
      graphZoom = width / nw;
      applyLabelDensity();
    }, { passive: false });
  }

  /** hover 浮层：掌握度 + 前置知识点 + 错题次数 / 连接度 */
  function showGraphTooltip(ev, node, deg, catLabels) {
    const tip = document.getElementById('graph-tooltip');
    const panel = document.getElementById('panel-graph');
    if (!tip || !panel) return;
    const score = graphMastery[node.id];
    const mastery = (score === undefined || score === null)
      ? '<span class="text-slate-500">未练习</span>'
      : `<span class="${score >= 0.6 ? 'text-emerald-300' : 'text-rose-300'} font-semibold">${Math.round(score * 100)}%</span>`;
    const wrong = graphWrong[node.id] || 0;
    const prereqs = (graphPrereq[node.id] || []).slice(0, 3);
    tip.innerHTML = `
      <div class="font-serif text-sm font-semibold text-slate-100 mb-1">${escapeHtml(node.name || node.id)}</div>
      <div class="text-slate-400 mb-1.5">${escapeHtml(catLabels[node.category] || node.category)} · 连接度 ${deg}</div>
      <div class="flex items-center justify-between gap-3"><span class="text-slate-400">BKT 掌握度</span>${mastery}</div>
      <div class="flex items-center justify-between gap-3"><span class="text-slate-400">累计错题</span><span class="${wrong ? 'text-rose-300' : 'text-slate-500'}">${wrong ? wrong + ' 次' : '0 次'}</span></div>
      <div class="mt-1 text-slate-400">前置：${prereqs.length ? escapeHtml(prereqs.join('、')) : '<span class="text-slate-600">无</span>'}</div>
      <div class="mt-1.5 text-[10px] text-accent">点击节点，让 AI 讲解</div>`;
    tip.classList.remove('hidden');
    const r = panel.getBoundingClientRect();
    const left = Math.min(ev.clientX - r.left + 14, r.width - 250);
    const top = Math.max(8, Math.min(ev.clientY - r.top + 14, r.height - 150));
    tip.style.left = left + 'px';
    tip.style.top = top + 'px';
  }

  function hideGraphTooltip() {
    const tip = document.getElementById('graph-tooltip');
    if (tip) tip.classList.add('hidden');
  }

  // ---------- 端侧语义检索（可选） ----------
  let _localSemanticOn = localStorage.getItem('cm_local_semantic') === '1';

  function _localStatus(text) {
    const el = document.getElementById('local-semantic-status');
    if (!el) return;
    if (!text) { el.classList.add('hidden'); return; }
    el.textContent = text;
    el.classList.remove('hidden');
  }

  async function toggleLocalSemantic(on) {
    _localSemanticOn = !!on;
    localStorage.setItem('cm_local_semantic', on ? '1' : '0');
    if (!on) { _localStatus(''); return; }
    try {
      const { isSupported } = await loadLocalAi();
      if (!isSupported()) {
        _localStatus('当前浏览器不支持 WebAssembly，已回退服务端检索');
        return;
      }
    } catch (_) {
      _localStatus('端侧检索模块加载失败，已回退服务端检索');
      return;
    }
    _localStatus('已开启：首次搜索会下载端侧模型（约 24 MB）');
  }

  function _renderSearchResults(nodes, q, meta) {
    const box = document.getElementById('search-results');
    if (!box) return;
    if (!nodes.length) {
      box.innerHTML = '<div class="text-xs text-slate-500 p-2">未找到匹配节点</div>';
      box.classList.remove('hidden');
      return;
    }
    const catLabel = {chapter:'章节', structure:'数据结构', algorithm:'算法', operation:'操作', paradigm:'范式', concept:'概念'};
    box.innerHTML = nodes.map(n => {
      const name = n.name || n.id;
      const ask = name + '是什么？';
      const badge = meta ? `<span class="text-[10px] text-accent">${meta(n)}</span>` : `<span class="text-slate-500 text-[10px]">${escapeHtml(catLabel[n.category]||n.category||'')}</span>`;
      return `
        <div class="search-result group" onclick="sendQuick(${jsStr(ask)})">
          <span class="legend-swatch flex-shrink-0" style="background:${categoryColors[n.category]||'#6B665E'}"></span>
          <span class="flex-1 truncate">${highlightMatch(name, q)}</span>
          ${badge}
          <button onclick="event.stopPropagation();focusGraphNode(${jsStr(n.id)})" title="在图谱中定位"
            class="opacity-0 group-hover:opacity-100 transition p-1 text-slate-400 hover:text-accent"><svg class="cm-icon cm-icon-sm" aria-hidden="true"><use href="#i-target"></use></svg></button>
          <button onclick="event.stopPropagation();sendQuick(${jsStr(ask)})" title="向 AI 提问"
            class="opacity-0 group-hover:opacity-100 transition p-1 text-slate-400 hover:text-accent"><svg class="cm-icon cm-icon-sm" aria-hidden="true"><use href="#i-chat"></use></svg></button>
        </div>`;
    }).join('');
    box.classList.remove('hidden');
  }

  // ---------- 图谱快速搜索 ----------
  async function graphQuickSearch(focusOnly) {
    const q = document.getElementById('quick-search').value.trim();
    const box = document.getElementById('search-results');
    if (!q) { box.classList.add('hidden'); return; }

    // 端侧模式：浏览器内向量检索；任何失败都回退到服务端，不阻塞用户
    if (_localSemanticOn && graphData && Array.isArray(graphData.nodes)) {
      try {
        const { searchNodesLocally } = await loadLocalAi();
        const nodes = await searchNodesLocally(graphData.nodes, q, 8, _localStatus);
        _localStatus('端侧检索完成（本地模型，未上传查询）');
        _renderSearchResults(nodes, q, (n) => `相似 ${(n.score * 100).toFixed(0)}%`);
        if (focusOnly && nodes.length === 1) focusGraphNode(nodes[0].id);
        return;
      } catch (e) {
        _localStatus('端侧模型不可用，已回退服务端检索：' + (e.message || e));
      }
    }

    try {
      const resp = await fetch(
        API + '/knowledge/search?query=' + encodeURIComponent(q)
        + '&top_k=8&major=' + encodeURIComponent(graphMajor)
      );
      const nodes = await resp.json();
      _renderSearchResults(nodes, q);
      if (focusOnly && nodes.length === 1) focusGraphNode(nodes[0].id);
    } catch (e) {
      _localStatus('检索失败：' + (e.message || e));
    }
  }

  // 高亮搜索匹配字符（大小写不敏感）；先转义再高亮，避免节点名/查询词注入 HTML
  function highlightMatch(text, q) {
    const safeText = escapeHtml(text || '');
    if (!q) return safeText;
    const safeQ = escapeHtml(q);
    const re = new RegExp('(' + safeQ.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi');
    return safeText.replace(re, '<mark>$1</mark>');
  }

  // 在图谱 Tab 定位节点（切换 Tab → 刷新图谱 → 用脉冲动画标记）
  /**
   * 切到图谱 Tab 并把视口定位到指定节点（3 秒黄色脉冲高亮）。
   * @param {string} nodeId - 图谱节点 ID
   * @param {boolean} [retried] - 是否已因数据未就绪重试过一次，避免无限递归
   * @returns {void}
   */
  function focusGraphNode(nodeId, retried = false) {
    window.switchTab('graph');
    setTimeout(() => {
      const svg = document.getElementById('graph-svg');
      if (!svg) return;
      let node = null;
      try {
        node = svg.querySelector(`.graph-node[data-id="${CSS.escape(nodeId)}"]`);
      } catch (_) { /* 非法选择器时退回线性查找 */ }
      if (!node) {
        node = Array.from(svg.querySelectorAll('.graph-node')).find(el => el.dataset.id === nodeId) || null;
      }
      if (node) {
        node.setAttribute('stroke', '#A8442E');
        node.setAttribute('stroke-width', 2.5);
        try {
          const pt = svg.createSVGPoint();
          pt.x = parseFloat(node.getAttribute('cx')) || 0;
          pt.y = parseFloat(node.getAttribute('cy')) || 0;
          svg.setAttribute('viewBox', `${pt.x - 300} ${pt.y - 200} 600 400`);
          graphZoom = (svg.clientWidth || 900) / 600;
          applyLabelDensity();
        } catch(_) {}
        setTimeout(() => {
          node.setAttribute('stroke', 'rgba(251,248,241,0.95)');
          node.setAttribute('stroke-width', 1.2);
        }, 3000);
        const item = graphData && graphData.nodes
          ? graphData.nodes.find(n => n.id === nodeId)
          : null;
        if (item) setTimeout(() => showGraphDetail(item), 500);
      } else if (!retried) {
        // 数据可能尚未加载完；只重试一次，节点不在当前知识范围时不再递归
        loadGraph().then(() => setTimeout(() => focusGraphNode(nodeId, true), 800));
      }
    }, 500);
  }

  // 知识范围变化后同步图谱下拉框与当前数据
  window.addEventListener('cm:scope-changed', () => { refreshGraphScope(); });

// 导出 + 供 HTML 内联 onclick 使用
export { loadGraph, renderGraph, graphQuickSearch, focusGraphNode, toggleGraphCategory, resetGraphFilter, toggleLocalSemantic, switchGraphMajor, showGraphDetail, hideGraphDetail, refreshGraphScope, openGraphCanvas, closeGraphCanvas, renderGraphCanvas, graphCanvasExplain, graphCanvasPractice, graphCanvasAnswer };
Object.assign(window, {
  loadGraph, renderGraph, graphQuickSearch, focusGraphNode, toggleGraphCategory,
  resetGraphFilter, hideGraphTooltip, toggleLocalSemantic, switchGraphMajor,
  showGraphDetail, hideGraphDetail, refreshGraphScope,
  openGraphCanvas, closeGraphCanvas, graphCanvasExplain, graphCanvasPractice, graphCanvasAnswer,
});
