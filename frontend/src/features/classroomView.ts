/**
 * @file 班级作业视图模板（纯函数）
 * @module features/classroomView
 *
 * 教师端作业列表 / 提交名单、学生端作业列表 / 答题卡 / 结果页，
 * 全部在这里生成 HTML，classroom.js 只负责取数与挂载。
 */
import { escapeHtml, jsStr } from '../components/html.js';

export interface AssignmentSummary {
  id: string;
  title?: string;
  question_count?: number;
  submitted_count?: number;
  total_students?: number | null;
  avg_score?: number | null;
  status?: string;
}

export interface SubmissionSummary {
  student_id?: string;
  score?: number;
  teacher_override?: number | null;
  correct_count?: number;
  total?: number;
  late?: boolean;
  submitted_at?: string;
}

export interface StudentAssignmentView {
  id: string;
  title?: string;
  class_names?: string[];
  question_count?: number;
  due_at?: string;
  my_submission?: { score?: number } | null;
}

export interface QuestionOptionLike {
  type?: string;
  id?: string;
  concept?: string;
  question?: string;
  options?: unknown[];
  test_cases?: { input?: unknown; expected?: unknown }[];
}

export interface ResolvedResultRow {
  correct: boolean;
  concept: string;
  score?: number;
  feedback?: string;
}

export interface AssignmentResultView {
  title?: string;
  classNames?: string[];
  late?: boolean;
  score?: number;
  correctCount?: number;
  total?: number;
  rows: ResolvedResultRow[];
}

const TYPE_LABEL: Record<string, string> = {
  choice: '选择题',
  judge: '判断题',
  code: '编程题',
  blank: '填空题',
  short: '简答题',
};

/** 教师端：作业列表行 */
export function teacherAssignmentRowsHtml(items: AssignmentSummary[]): string {
  return items
    .map((a) => {
      const closed = a.status === 'closed';
      return `
      <div class="row-item">
        <span class="text-slate-200 font-medium flex-1 min-w-[140px]">${escapeHtml(a.title)}</span>
        <span class="text-slate-500">${escapeHtml(a.question_count)} 题</span>
        <span class="text-slate-400">提交 ${escapeHtml(a.submitted_count)}/${escapeHtml(a.total_students ?? '—')}</span>
        <span class="text-slate-400">均分 ${escapeHtml(a.avg_score == null ? '—' : a.avg_score)}</span>
        <span class="${closed ? 'text-rose-300' : 'text-emerald-300'}">${closed ? '已关闭' : '进行中'}</span>
        <button onclick="viewTeacherAssignment(${jsStr(a.id)})" class="btn btn-ghost btn-xs">查看提交</button>
      </div>
    `;
    })
    .join('');
}

/** 教师端：某次作业的提交名单（含空状态） */
export function teacherSubmissionsHtml(subs: SubmissionSummary[]): string {
  if (!subs.length) {
    return '<div class="empty-state" style="padding:24px 0"><p class="empty-sub">还没有学生提交。</p></div>';
  }
  const rows = subs
    .map(
      (s) => `
            <div class="row-item">
              <span class="text-slate-200 font-medium flex-1">${escapeHtml(s.student_id)}</span>
              <span class="text-accent">得分 ${escapeHtml(s.teacher_override ?? s.score)}</span>
              <span class="text-slate-400">${escapeHtml(s.correct_count)}/${escapeHtml(s.total)} 正确</span>
              ${s.late ? '<span class="tag tag-warning">迟交</span>' : ''}
              <span class="text-[10px] text-slate-500">${escapeHtml((s.submitted_at || '').slice(0, 16).replace('T', ' '))}</span>
            </div>
          `,
    )
    .join('');
  return `<div class="space-y-2">${rows}</div>`;
}

/** 学生端：我的作业列表行 */
export function studentAssignmentRowsHtml(items: StudentAssignmentView[]): string {
  return items
    .map((a) => {
      const sub = a.my_submission;
      const submitted = sub
        ? `<span class="tag tag-success">已提交 · ${escapeHtml(sub.score)} 分</span>` +
          `<button onclick="openAssignment(${jsStr(a.id)})" class="btn btn-ghost btn-xs">查看结果</button>`
        : '<span class="tag tag-warning">待完成</span>' +
          `<button onclick="openAssignment(${jsStr(a.id)})" class="btn btn-primary btn-xs">开始作答</button>`;
      const due = a.due_at
        ? `<span class="text-slate-500">截止 ${escapeHtml(a.due_at.slice(0, 16).replace('T', ' '))}</span>`
        : '';
      return `
        <div class="row-item">
          <span class="text-slate-200 font-medium flex-1 min-w-[140px]">${escapeHtml(a.title)}</span>
          <span class="text-slate-500">${escapeHtml((a.class_names || []).join('、'))}</span>
          <span class="text-slate-500">${escapeHtml(a.question_count)} 题</span>
          ${due}
          ${submitted}
        </div>`;
    })
    .join('');
}

/**
 * 答题卡：一道题（选择 / 判断 / 编程 / 主观）
 * @param questionHtml 已经过 mdSafe 消毒的题干 HTML；不传则按纯文本转义
 */
export function questionCardHtml(q: QuestionOptionLike, index: number, questionHtml?: string): string {
  const typeLabel = TYPE_LABEL[String(q.type)] || String(q.type);
  let inputHtml = '';
  if (q.type === 'choice') {
    const options = Array.isArray(q.options) ? q.options : [];
    const optionHtml = options
      .map((opt, i) => {
        const raw = String(opt);
        // LLM 偶尔不返回 A./B. 前缀；前端统一补上，避免“正确选项看不出来”
        const display = /^\s*[A-Ha-h]\s*[.、:：)]/.test(raw) ? raw : String.fromCharCode(65 + i) + '. ' + raw;
        return `
      <label class="option-btn flex items-start gap-2 cursor-pointer">
        <input type="radio" name="ans_${escapeHtml(q.id)}" value="${escapeHtml(display)}" class="mt-0.5">
        <span>${escapeHtml(display)}</span>
      </label>`;
      })
      .join('');
    inputHtml = `<div class="option-list mt-3">${optionHtml}</div>`;
  } else if (q.type === 'judge') {
    inputHtml = `<div class="flex gap-3 mt-3">
      <label class="option-btn flex items-center gap-2 cursor-pointer"><input type="radio" name="ans_${escapeHtml(q.id)}" value="正确">正确</label>
      <label class="option-btn flex items-center gap-2 cursor-pointer"><input type="radio" name="ans_${escapeHtml(q.id)}" value="错误">错误</label>
    </div>`;
  } else if (q.type === 'code') {
    const cases = (q.test_cases || [])
      .slice(0, 5)
      .map(
        (c) =>
          `<div class="font-mono text-[11px] text-slate-400">输入 ${escapeHtml(String(c.input ?? ''))} → 期望 ${escapeHtml(String(c.expected ?? ''))}</div>`,
      )
      .join('');
    inputHtml = `
      ${cases ? `<div class="mt-3 p-2 rounded bg-slate-950/70 border border-slate-700/40">${cases}</div>` : ''}
      <textarea id="code_${escapeHtml(q.id)}" rows="6" placeholder="# 写你的 Python 代码"
        class="code-editor w-full mt-3 p-3"></textarea>`;
  } else {
    inputHtml = `<textarea id="ans_${escapeHtml(q.id)}" rows="4" class="w-full mt-3 p-3 text-sm" placeholder="写下你的答案..."></textarea>`;
  }
  return `
    <div class="question-card">
      <div class="question-meta">
        <span class="tag tag-accent">第 ${index + 1} 题 · ${escapeHtml(typeLabel)}</span>
        ${q.concept ? `<span class="tag">${escapeHtml(q.concept)}</span>` : ''}
      </div>
      <div class="question-text prose-cm">${questionHtml ?? escapeHtml(q.question || '')}</div>
      ${inputHtml}
    </div>`;
}

/** 学生端：交卷后的结果页 */
export function assignmentResultHtml(view: AssignmentResultView): string {
  const rows = view.rows
    .map(
      (r, i) => `<div class="row-item" style="align-items:flex-start">
          <div class="flex flex-wrap items-center gap-2 text-sm w-full">
            <span class="${r.correct ? 'text-emerald-300' : 'text-rose-300'} font-medium">第 ${i + 1} 题 · ${r.correct ? '正确' : '错误'}</span>
            <span class="text-slate-400 flex-1 min-w-[120px]">${escapeHtml(r.concept)}</span>
            <span class="text-accent">${escapeHtml(r.score ?? 0)} 分</span>
          </div>
          ${r.feedback ? `<div class="text-xs text-slate-400 mt-1 w-full">${escapeHtml(r.feedback)}</div>` : ''}
        </div>`,
    )
    .join('');
  return `
    <div class="modal-head">
      <div>
        <h2 class="modal-title">${escapeHtml(view.title)} · 已提交</h2>
        <p class="modal-sub">${escapeHtml((view.classNames || []).join('、'))}${view.late ? ' · 迟交' : ''}</p>
      </div>
      <button onclick="closeTakeAssignment()" class="modal-close" aria-label="关闭">
        <svg class="cm-icon cm-icon-lg" aria-hidden="true"><use href="#i-x"></use></svg>
      </button>
    </div>
    <div class="score-strip mb-4">
      <div>
        <div class="score-number">${escapeHtml(view.score ?? 0)}</div>
        <div class="score-label">分</div>
      </div>
      <div class="text-sm text-slate-300">答对 ${escapeHtml(view.correctCount ?? 0)} / ${escapeHtml(view.total ?? view.rows.length)}</div>
      <div class="footnote ml-auto">服务端按冻结的判题方案判分</div>
    </div>
    <div class="space-y-2">${rows}</div>
    <div class="modal-actions">
      <button onclick="closeTakeAssignment()" class="btn btn-primary btn-sm">关闭</button>
    </div>`;
}
