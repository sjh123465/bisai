/**
 * 视图模板与转义工具的单测：重点验证“所有插值都转义”和边界数据不崩。
 */
import { describe, expect, it } from 'vitest';

import { escapeHtml, jsStr } from '../js/components/html.js';
import { errorBlock, scoreBar, tagChip } from '../js/components/cards.js';
import {
  beginnerGridHtml,
  gradeResultHtml,
  objectiveResultHtml,
  popularChipsHtml,
  retryListHtml,
  testCasesHtml,
} from '../js/features/examView.js';
import {
  assignmentResultHtml,
  questionCardHtml,
  studentAssignmentRowsHtml,
  teacherAssignmentRowsHtml,
  teacherSubmissionsHtml,
} from '../js/features/classroomView.js';
import {
  ablationRowsHtml,
  studentGapHtml,
  studentRowsHtml,
  teacherGapMapHtml,
  wrongRankingHtml,
} from '../js/features/analyticsView.js';

describe('html 转义', () => {
  it('转义五个危险字符', () => {
    expect(escapeHtml(`<a href="x" title='y'>&</a>`)).toBe(
      '&lt;a href=&quot;x&quot; title=&#39;y&#39;&gt;&amp;&lt;/a&gt;',
    );
  });

  it('jsStr 同时做 JS 字面量与属性转义', () => {
    const out = jsStr(`it's "x"`);
    expect(out).toBe("'it\\'s &quot;x&quot;'");
  });

  it('数字与 null 不会抛错', () => {
    expect(escapeHtml(0)).toBe('0');
    expect(escapeHtml(null)).toBe('null');
  });
});

describe('基础组件', () => {
  it('tagChip 支持语义色', () => {
    expect(tagChip('错题', 'danger')).toBe('<span class="tag tag-danger">错题</span>');
    expect(tagChip('普通')).toBe('<span class="tag">普通</span>');
  });

  it('scoreBar 自动裁剪百分比', () => {
    expect(scoreBar(120, 'is-high')).toContain('width:100%');
    expect(scoreBar(-5)).toContain('width:0%');
  });

  it('errorBlock 不带明细时不输出多余冒号', () => {
    expect(errorBlock('生成失败')).toBe('<div class="msg-err">生成失败</div>');
    expect(errorBlock('生成失败', '<boom>')).toContain('&lt;boom&gt;');
  });
});

describe('练一练视图', () => {
  it('入门卡片转义知识点名并保留出题参数', () => {
    const html = beginnerGridHtml([{ key: '<b>数组</b>', sub: '入门', difficulty: 'easy', start: 'cs-1' }]);
    expect(html).toContain('&lt;b&gt;数组&lt;/b&gt;');
    expect(html).toContain("startBeginner('cs-1','easy')");
  });

  it('热门标签用知识点名当标题、节点 id 当入参', () => {
    const html = popularChipsHtml([{ key: '栈', type: '编程题', tag: '编程' }]);
    expect(html).toContain("quickExam('栈','编程题')");
  });

  it('测试用例只展示前三条并保留总数', () => {
    const cases = [{ input: '1', expected: '1' }, { input: '2', expected: '2' }, { input: '3', expected: '3' }, { input: '4', expected: '4' }];
    const html = testCasesHtml(cases);
    expect(html).toContain('测试用例（4 组）');
    expect(html).toContain('输入 `3`');
    expect(html).not.toContain('输入 `4`');
  });

  it('错题列表无题干时给出占位文案', () => {
    const html = retryListHtml([{ concept_id: 'x', wrong_time: '2026-12-10T10:00:00' }]);
    expect(html).toContain('共 1 道错题');
    expect(html).toContain('（无题干）');
    expect(html).toContain('pickRetry(0)');
  });

  it('客观题结果卡片：答错才出现「查看知识缺口」', () => {
    const wrong = objectiveResultHtml({ isCorrect: false, conceptId: 'x', explanationHtml: '<p>解析</p>' });
    const right = objectiveResultHtml({ isCorrect: true, explanationHtml: '' });
    expect(wrong).toContain('查看知识缺口');
    expect(wrong).toContain('<p>解析</p>');
    expect(right).not.toContain('查看知识缺口');
  });

  it('编程题结果：分数 ≥60 判通过，无沙箱数据时不渲染沙箱行', () => {
    const pass = gradeResultHtml({
      review: { correctness: '通过', correctness_score: 80, style_score: 90, bugs: ['x'] },
      sandbox: {},
      astHtml: '',
      conceptId: 'cs-1',
    });
    expect(pass).toContain('is-correct');
    expect(pass).not.toContain('沙箱 ·');
    expect(pass).not.toContain('查看知识缺口');

    const fail = gradeResultHtml({
      review: { correctness: '不通过', correctness_score: 20 },
      sandbox: { total: 3, passed: 1, runtime_ms: 12 },
      astHtml: '<p>AST</p>',
      conceptId: 'cs-1',
    });
    expect(fail).toContain('is-wrong');
    expect(fail).toContain('沙箱 · 通过');
    expect(fail).toContain('查看知识缺口');
  });
});

describe('班级作业视图', () => {
  it('作业行转义标题并为按钮提供 id', () => {
    const html = teacherAssignmentRowsHtml([
      { id: 'a1', title: '<img src=x>', question_count: 5, submitted_count: 1, total_students: 3, avg_score: null, status: 'closed' },
    ]);
    expect(html).toContain('&lt;img src=x&gt;');
    expect(html).toContain("viewTeacherAssignment('a1')");
    expect(html).toContain('已关闭');
    expect(html).toContain('均分 —');
  });

  it('没有提交学生时展示空状态', () => {
    expect(teacherSubmissionsHtml([])).toContain('还没有学生提交');
  });

  it('学生作业行区分待完成 / 已提交', () => {
    const pending = studentAssignmentRowsHtml([{ id: 'a1', title: 't', class_names: ['班级A'], question_count: 2 }]);
    const done = studentAssignmentRowsHtml([{ id: 'a2', title: 't', my_submission: { score: 88 } }]);
    expect(pending).toContain('待完成');
    expect(done).toContain('已提交 · 88 分');
  });

  it('答题卡给无标号选项补 A/B 前缀，并保留题干 HTML', () => {
    const html = questionCardHtml(
      { id: 'q1', type: 'choice', concept: '栈', options: ['后进先出', 'B. 先进先出'] },
      0,
      '<p>题干</p>',
    );
    expect(html).toContain('A. 后进先出');
    expect(html).toContain('B. 先进先出');
    expect(html).toContain('<p>题干</p>');
    expect(html).toContain('第 1 题');
  });

  it('结果页展示得分与逐题反馈', () => {
    const html = assignmentResultHtml({
      title: '作业一',
      classNames: ['班级A'],
      score: 66,
      correctCount: 2,
      total: 3,
      rows: [{ correct: false, concept: '递归', score: 0, feedback: '用例 2 未通过' }],
    });
    expect(html).toContain('66');
    expect(html).toContain('答对 2 / 3');
    expect(html).toContain('用例 2 未通过');
  });
});

describe('学情视图', () => {
  it('学生行按分数给出不同色调', () => {
    const low = studentRowsHtml([{ student_id: 's1', avg_score: 20 }]);
    const high = studentRowsHtml([{ student_id: 's2', avg_score: 90 }]);
    expect(low).toContain('is-low');
    expect(high).toContain('is-high');
  });

  it('错题榜按最高错题数归一化宽度', () => {
    const html = wrongRankingHtml([{ concept_name: '递归', wrong_count: 10 }, { concept_name: '栈', wrong_count: 5 }]);
    expect(html).toContain('width:100%');
    expect(html).toContain('width:50%');
  });

  it('缺口诊断在没有缺失前置时给「前置已掌握」', () => {
    const html = studentGapHtml([{ concept_id: 'c1', concept_name: '快排', mastery: 0.3, prerequisites: [] }]);
    expect(html).toContain('前置已掌握');
    expect(html).toContain('30%');
  });

  it('教师缺口地图带定向布置入参', () => {
    const html = teacherGapMapHtml([{ concept_id: 'c1', concept_name: '递归', major: 'cs', mastery: 0.4, missing: [{ concept_name: '函数' }] }]);
    expect(html).toContain("openGapAssignment('c1','cs','递归')");
    expect(html).toContain('函数');
  });

  it('消融对比以纯向量为基线计算增量', () => {
    const html = ablationRowsHtml(
      [{ label: '纯向量', recall_at_5: 0.4 }, { label: '完整链路', recall_at_5: 0.98 }],
      84,
      0.4,
    );
    expect(html).toContain('(+58.0pt)');
    expect(html).toContain('84 条自然语言问句');
  });
});