/**
 * @file 学情 / 教师看板视图模板（纯函数）
 * @module features/analyticsView
 *
 * 学生缺口诊断、教师缺口地图、学生完成情况、错题榜、消融链路对比，
 * 都由这里产出 HTML；analytics.js 只负责图表（ECharts）与挂载。
 */
import { escapeHtml, jsStr } from '../components/html.js';

export interface StudentRow {
  student_id?: string;
  avg_score?: number;
  submitted?: number;
  total_assignments?: number;
  weak_concepts?: unknown[];
  weak_count?: number;
  total_wrong?: number;
}

export interface WrongRankItem {
  concept_name?: string;
  concept_id?: string;
  wrong_count?: number;
  student_count?: number;
}

export interface GapPrereq {
  concept_id?: string;
  concept_name?: string;
  missing?: boolean;
}

export interface GapItem {
  concept_id?: string;
  concept_name?: string;
  mastery?: number | null;
  prerequisites?: GapPrereq[];
}

export interface TeacherGapItem {
  concept_id?: string;
  concept_name?: string;
  major?: string;
  mastery?: number | null;
  missing?: { concept_name?: string }[];
}

export interface AblationMode {
  label?: string;
  recall_at_5?: number;
  mrr?: number | null;
  total?: number;
}

/** 教师端：学生作业完成情况（按均分升序后的行） */
export function studentRowsHtml(students: StudentRow[]): string {
  return students
    .map((s, idx) => {
      const score = Math.max(0, Math.min(100, Number(s.avg_score) || 0));
      const submitted = Number(s.submitted) || 0;
      const total = Number(s.total_assignments) || 0;
      const weak = Array.isArray(s.weak_concepts) ? s.weak_concepts : [];
      const color = score < 40 ? 'text-rose-400' : score < 70 ? 'text-amber-400' : 'text-emerald-400';
      const tone = score < 40 ? 'is-low' : score < 70 ? 'is-mid' : 'is-high';
      const weakChips = weak.length
        ? `<div class="flex flex-wrap gap-1.5 mt-2 pl-7">${weak
            .map((w) => `<span class="tag tag-warning">${escapeHtml(w)}</span>`)
            .join('')}</div>`
        : '';
      return `
        <div class="student-row">
          <div class="flex flex-wrap items-center gap-3">
            <span class="text-[10px] w-5 font-serif text-slate-500 flex-shrink-0">${String(idx + 1).padStart(2, '0')}</span>
            <span class="text-sm text-slate-200 min-w-[80px] truncate flex-1">${escapeHtml(s.student_id)}</span>
            <div class="score-track">
              <span class="${tone}" style="width:${score}%"></span>
            </div>
            <span class="text-xs ${color} w-12 text-right font-medium">${score} 分</span>
            <span class="text-[10px] text-slate-500 w-16 text-right">提交 ${submitted}/${total}</span>
            <span class="text-[10px] text-slate-500 w-24 text-right">薄弱 ${Number(s.weak_count) || 0} · 错题 ${Number(s.total_wrong) || 0}</span>
          </div>
          ${weakChips}
        </div>`;
    })
    .join('');
}

/** 错题榜（教师看班级作业、学生看本地错题） */
export function wrongRankingHtml(ranking: WrongRankItem[], personal = false): string {
  const maxCount = Math.max(1, Number(ranking[0]?.wrong_count) || 1);
  return ranking
    .map((item, i) => {
      const count = Number(item.wrong_count) || 0;
      const width = Math.max(6, (count / maxCount) * 100);
      const countLabel = `错 ${count}${personal ? ' 次' : ''}`;
      const peopleLabel = personal
        ? ''
        : `<span class="text-[10px] text-slate-500">${Number(item.student_count) || 0} 人</span>`;
      return `
      <div class="flex items-center gap-3 text-sm py-2 border-b border-slate-700/50 last:border-b-0">
        <span class="w-6 font-serif text-[10px] text-slate-500">${String(i + 1).padStart(2, '0')}</span>
        <div class="flex-1 min-w-0">
          <div class="flex justify-between items-center mb-1.5">
            <span class="text-slate-200 truncate">${escapeHtml(item.concept_name || item.concept_id || '')}</span>
            <div class="flex items-center gap-2 flex-shrink-0">
              <span class="tag tag-danger">${countLabel}</span>
              ${peopleLabel}
            </div>
          </div>
          <div class="wrong-bar">
            <span style="width:${width}%"></span>
          </div>
        </div>
      </div>`;
    })
    .join('');
}

/** 学生端：知识缺口诊断（缺失前置 + 一键补练） */
export function studentGapHtml(gaps: GapItem[]): string {
  return gaps
    .map((g) => {
      const prereqs = Array.isArray(g.prerequisites) ? g.prerequisites : [];
      const missing = prereqs.filter((p) => p.missing);
      const shown = missing.length ? missing : prereqs.slice(0, 3);
      const label = missing.length ? '缺失前置' : '前置已掌握';
      const chips = shown
        .map(
          (p) => `
          <button class="tag cursor-pointer" title="在图谱中查看"
            onclick="focusGraphNode(${jsStr(p.concept_id)})">${escapeHtml(p.concept_name)}</button>
        `,
        )
        .join('');
      const practice = missing[0] || { concept_id: g.concept_id };
      const masteryTag =
        g.mastery == null ? '' : `<span class="tag tag-warning">${Math.round(Number(g.mastery) * 100)}%</span>`;
      return `
          <div class="row-item" style="flex-direction:column;align-items:flex-start;gap:5px">
            <div class="flex items-center gap-2 w-full">
              <span class="text-sm text-slate-200">${escapeHtml(g.concept_name)}</span>
              ${masteryTag}
              <button class="tool-link ml-auto"
                onclick="quickExam(${jsStr(practice.concept_id)},'任意题型')">去补练</button>
            </div>
            <div class="text-[11px] text-slate-500">${label}</div>
            <div class="flex flex-wrap gap-1.5">${chips || '<span class="text-[11px] text-slate-600">暂无</span>'}</div>
          </div>`;
    })
    .join('');
}

/** 教师端：班级知识缺口地图（含定向布置入口） */
export function teacherGapMapHtml(gaps: TeacherGapItem[]): string {
  return gaps
    .map((g) => {
      const missing = (g.missing || []).slice(0, 3);
      const names = missing.length
        ? missing.map((x) => escapeHtml(x.concept_name)).join('、')
        : '暂无缺失，建议直接巩固当前知识点';
      return `
        <div class="row-item" style="flex-direction:column;align-items:flex-start;gap:4px">
          <div class="flex items-center gap-2 w-full">
            <span class="text-sm text-slate-200">${escapeHtml(g.concept_name)}</span>
            <span class="tag tag-warning">${Math.round((Number(g.mastery) || 0) * 100)}%</span>
            <button class="tool-link ml-auto"
              onclick="openGapAssignment(${jsStr(g.concept_id)},${jsStr(g.major || 'cs')},${jsStr(g.concept_name)})">定向布置</button>
          </div>
          <div class="text-[11px] text-slate-500">缺失前置：${names}</div>
        </div>`;
    })
    .join('');
}

/** 检索消融：各链路 Recall@5 对比条（base：纯向量链路，用于计算增量） */
export function ablationRowsHtml(modes: AblationMode[], total: number, base = 0): string {
  const rows = Array.isArray(modes) ? modes : [];
  const baseline = Number(base) || 0;
  const best = Math.max(...rows.map((r) => Number(r.recall_at_5) || 0), 0.01);
  const bars = rows
    .map((r) => {
      const recall = Number(r.recall_at_5) || 0;
      const pct = (recall * 100).toFixed(1);
      const delta = baseline ? ` (+${((recall - baseline) * 100).toFixed(1)}pt)` : '';
      return `
          <div class="py-1">
            <div class="flex items-center justify-between gap-2 mb-1">
              <span class="text-[11px] text-slate-300">${escapeHtml(r.label || '')}</span>
              <span class="text-[11px] text-slate-400">${pct}%${delta} · MRR ${escapeHtml(r.mrr ?? '—')}</span>
            </div>
            <div class="wrong-bar"><span style="width:${Math.max(4, (recall / best) * 100)}%"></span></div>
          </div>`;
    })
    .join('');
  return `${bars}<p class="text-[10px] text-slate-500 mt-1">Recall@5 · ${Number(total) || 0} 条自然语言问句 · 无外部 Key 的本地链路</p>`;
}
