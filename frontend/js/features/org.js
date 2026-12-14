/**
 * @file 机构版演示：席位、用量、成本与试点报告导出
 * @module features/org
 *
 * 这里的数字是演示数据，不连接任何计费系统，也不代表真实采购结果。
 * 目的：让评审在不接触真实学校环境的前提下，看到机构采购关注的指标结构。
 */
import { openModal, closeModal } from '../components/ui.js';
import { escapeHtml } from '../core/render.js';

const ORG_DEMO = {
  org: '示例大学 · 计算机科学学院',
  seats: { used: 120, total: 200 },
  classes: 3,
  teachers: 2,
  usage: {
    generated: 46,
    graded: 312,
    chats: 1280,
  },
  cost: {
    model: '¥0（学生/学校自带 Key）',
    gradingLlmCalls: 0,
    deploy: '单机私有化（演示环境）',
  },
  pilot: {
    classes: 2,
    pretestRate: 0.68,
    posttestRate: 0.42,
    weakGain: '+0.0276',
    weakGainSource: 'BKT 机制仿真',
  },
};

function _metric(label, value, hint = '') {
  return `
    <div class="row-item" style="flex-direction:column;align-items:flex-start;gap:2px">
      <span class="text-[10px] text-slate-500">${escapeHtml(label)}</span>
      <span class="text-sm text-slate-100">${escapeHtml(value)}</span>
      ${hint ? `<span class="text-[10px] text-slate-500">${escapeHtml(hint)}</span>` : ''}
    </div>`;
}

function _bar(label, value, total, hint) {
  const pct = total > 0 ? Math.min(100, Math.round((value / total) * 100)) : 0;
  return `
    <div class="py-1">
      <div class="flex items-center justify-between gap-2 mb-1">
        <span class="text-[11px] text-slate-300">${escapeHtml(label)}</span>
        <span class="text-[11px] text-slate-400">${escapeHtml(hint)}</span>
      </div>
      <div class="wrong-bar"><span style="width:${pct}%"></span></div>
    </div>`;
}

function renderOrgSummary() {
  const box = document.getElementById('org-summary');
  if (!box) return;
  const d = ORG_DEMO;
  box.innerHTML = `
    <p class="text-xs text-slate-400">${escapeHtml(d.org)} · 演示数据，不产生真实支付或计费</p>
    <div class="section-block">
      <div class="chart-title">席位与成员</div>
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
        ${_metric('席位', `${d.seats.used} / ${d.seats.total}`, '已用 / 已购')}
        ${_metric('班级', String(d.classes), '机构版可批量管理')}
        ${_metric('教师', String(d.teachers), '按院系统一身份')}
        ${_metric('部署', '私有化', d.cost.deploy)}
      </div>
    </div>
    <div class="section-block">
      <div class="chart-title">本月用量 · 不按 token 加价</div>
      ${_bar('出题次数', d.usage.generated, 100, `${d.usage.generated} 次（仅出题调用 LLM）`)}
      ${_bar('判分份数', d.usage.graded, 400, `${d.usage.graded} 份 · LLM 调用 ${d.cost.gradingLlmCalls} 次`)}
      ${_bar('对话次数', d.usage.chats, 2000, `${d.usage.chats} 次 · 模型成本 ${d.cost.model}`)}
    </div>
    <div class="section-block">
      <div class="chart-title">试点进展（示例）</div>
      <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
        ${_metric('试点班', String(d.pilot.classes), '前后测平行卷')}
        ${_metric('前测完成率', `${Math.round(d.pilot.pretestRate * 100)}%`, '进入分析的最低门槛')}
        ${_metric('后测完成率', `${Math.round(d.pilot.posttestRate * 100)}%`, '试点进行中')}
        ${_metric('薄弱点增益', d.pilot.weakGain, d.pilot.weakGainSource + '，非真实实验')}
      </div>
      <p class="text-[10px] text-slate-500 mt-2">真实教学效果以试点前后测为准；检索与仿真的口径与限制见 docs/eval-report.md。</p>
    </div>`;
}

function openOrg() {
  renderOrgSummary();
  openModal('org-modal');
}

function closeOrg() {
  closeModal('org-modal');
}

/** 导出演示试点报告（Markdown，纯前端生成，不上传任何数据）。 */
function exportOrgReport() {
  const d = ORG_DEMO;
  const now = new Date().toLocaleString('zh-CN');
  const lines = [
    '# CodeMentor 机构版试点报告（演示）',
    '',
    `- 生成时间：${now}`,
    `- 机构：${d.org}`,
    '- 数据性质：界面演示数据，不连接计费系统，不代表真实采购或教学结果',
    '',
    '## 席位与部署',
    '',
    '| 项目 | 数值 | 说明 |',
    '| --- | --- | --- |',
    `| 席位 | ${d.seats.used} / ${d.seats.total} | 已用 / 已购 |`,
    `| 班级 | ${d.classes} | 机构版批量管理 |`,
    `| 教师 | ${d.teachers} | 院系统一身份 |`,
    `| 部署 | 私有化 | ${d.cost.deploy} |`,
    '',
    '## 本月用量与成本',
    '',
    '| 指标 | 数值 | 说明 |',
    '| --- | --- | --- |',
    `| 出题 | ${d.usage.generated} 次 | 仅出题调用 LLM |`,
    `| 判分 | ${d.usage.graded} 份 | LLM 调用 ${d.cost.gradingLlmCalls} 次，按冻结方案确定性判分 |`,
    `| 对话 | ${d.usage.chats} 次 | 模型成本：${d.cost.model} |`,
    '',
    '## 试点指标（待真实数据替换）',
    '',
    `- 试点班：${d.pilot.classes} 个，前后测使用平行卷；`,
    `- 前测完成率：${Math.round(d.pilot.pretestRate * 100)}%；后测完成率：${Math.round(d.pilot.posttestRate * 100)}%；`,
    `- 薄弱知识点掌握增益：${d.pilot.weakGain}（来源：${d.pilot.weakGainSource}，非真实学生实验）；`,
    '- 真实试点需采集：教师批改时长、作业完成率、薄弱点得分率、继续使用意愿。',
    '',
    '## ROI 计算框架',
    '',
    '```text',
    '年净收益 = 教师节省工时 × 课时成本',
    '         + 减少的补考/重修成本（按校情估算）',
    '         - 席位订阅费',
    '         - 部署与培训一次性摊销',
    '```',
    '',
    '## 引用与限制',
    '',
    '- 检索评测：84 条自然语言问句，Recall@5 从纯向量 38.1% 提升到图谱扩展 98.8%；',
    '- 学习闭环：BKT 机制仿真，薄弱点增益约为随机练习 3 倍，不是真实教学实验；',
    '- 详细口径与试点方案见 docs/eval-report.md；商业假设见 docs/BUSINESS.md。',
    '',
  ];
  const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'codementor-org-pilot-demo.md';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

export { openOrg, closeOrg, exportOrgReport };
Object.assign(window, { openOrg, closeOrg, exportOrgReport });
