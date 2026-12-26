import { test, expect } from '@playwright/test';

const HOME = '/static/index.html';

test('首页加载与机构版演示入口', async ({ page }) => {
  await page.goto(HOME);
  await expect(page).toHaveTitle(/CodeMentor/);
  await expect(page.locator('#btn-org')).toBeVisible();

  // 首次引导条：可见 → 点“知道了”必须真的消失（类选择器会覆盖 UA 的 [hidden]）
  const strip = page.locator('#onboarding-strip');
  await expect(strip).toBeVisible();
  await strip.getByRole('button').click();
  await expect(strip).toBeHidden();
  await page.reload();
  await expect(strip).toBeHidden();

  await page.click('#btn-org');
  await expect(page.locator('#org-modal')).toBeVisible();
  await expect(page.locator('#org-summary')).toContainText('席位');
  await expect(page.locator('#org-summary')).toContainText('不产生真实支付');
  await expect(page.locator('#org-summary')).toContainText('试点进展');
});

test('图谱节点可进入学习画布并看到四步闭环', async ({ page }) => {
  await page.goto(HOME);
  await page.click('#tab-graph');

  const node = page.locator('#graph-svg circle.graph-node').first();
  await expect(node).toBeVisible({ timeout: 20000 });
  await node.dispatchEvent('click'); // 力导向节点持续运动，直接派发 click 避免点偏
  await expect(page.locator('#graph-detail')).toBeVisible();

  await page.getByRole('button', { name: '进入学习画布' }).click();
  const canvas = page.locator('#graph-canvas');
  await expect(canvas).toBeVisible();
  await expect(canvas).toContainText('微讲解');
  await expect(canvas).toContainText('练一题');
  await expect(canvas.locator('#canvas-gap-step')).toContainText('缺口与补练');
  await expect(canvas.getByRole('button', { name: 'AI 三句话讲解' })).toBeVisible();
});

test('学习画布出题与判分闭环（mock 出题/判分）', async ({ page }) => {
  // 画布出题依赖用户自带 Key；E2E 不接真实模型，用路由 mock 验证前端闭环
  await page.addInitScript(() => {
    sessionStorage.setItem('cm_llm_config_session', JSON.stringify({
      provider: 'deepseek', apiKey: 'sk-e2e-placeholder', model: 'deepseek-chat',
    }));
  });

  let generatePayload = null;
  await page.route('**/api/exam/generate', async route => {
    generatePayload = route.request().postDataJSON();
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        question: {
          type: 'choice',
          question: '下列关于该知识点的说法，哪一项正确？',
          options: ['A. 选项甲', 'B. 选项乙', 'C. 选项丙'],
          explanation: 'E2E 桩解释',
          concept: 'E2E 概念',
          concept_id: 'ds_intro',
        },
      }),
    });
  });
  await page.route('**/api/exam/grade', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ correct: true, feedback: '' }),
  }));

  await page.goto(HOME);
  await page.click('#tab-graph');
  const node = page.locator('#graph-svg circle.graph-node').first();
  await expect(node).toBeVisible({ timeout: 20000 });
  await node.dispatchEvent('click'); // 力导向节点持续运动，直接派发 click 避免点偏
  await page.getByRole('button', { name: '进入学习画布' }).click();

  await page.getByRole('button', { name: '生成一道选择题' }).click();
  const options = page.locator('#canvas-question .canvas-option');
  await expect(options).toHaveCount(3);
  expect(generatePayload?.qtype).toBe('choice');

  await options.first().click();
  await expect(page.locator('#canvas-answer-result')).toContainText('✓ 通过');
  await expect(page.locator('#canvas-answer-result')).toContainText('再练一题');
});

test('苏格拉底阶梯与教回模式互斥切换', async ({ page }) => {
  await page.goto(HOME);

  await page.check('#socratic-toggle');
  const hintGroup = page.locator('#hint-level-group');
  await expect(hintGroup).toBeVisible();
  await page.click('.hint-chip[data-hint="3"]');
  await expect(page.locator('.hint-chip[data-hint="3"]')).toHaveClass(/active/);

  await page.check('#teachback-toggle');
  await expect(page.locator('#socratic-toggle')).not.toBeChecked();
  await expect(hintGroup).toBeHidden();

  // 迁移学习情境（类比 / 迁移 / 应试 / 项目）与苏格拉底、教回互斥
  await page.selectOption('#transfer-mode', 'transfer');
  await expect(page.locator('#teachback-toggle')).not.toBeChecked();
  await expect(page.locator('#transfer-mode')).toHaveClass(/transfer-active/);
  await page.check('#socratic-toggle');
  await expect(page.locator('#transfer-mode')).toHaveValue('');
  await expect(hintGroup).toBeVisible();
});

test('公式按需加载，不进入首屏请求', async ({ page }) => {
  const katexRequests = [];
  page.on('request', req => {
    if (req.url().includes('/vendor/katex/')) katexRequests.push(req.url());
  });

  await page.goto(HOME);
  await expect(page.locator('#chat-messages')).toBeVisible();
  expect(katexRequests).toHaveLength(0);

  const rendered = await page.evaluate(async () => {
    const wrap = window.addMessage('assistant', '', false);
    window.updateMessage(wrap, '质能方程 $E=mc^2$', false);
    for (let i = 0; i < 40; i += 1) {
      if (wrap.querySelector('.katex')) return true;
      await new Promise(resolve => setTimeout(resolve, 250));
    }
    return false;
  });

  expect(rendered).toBe(true);
  expect(katexRequests.length).toBeGreaterThan(0);
});

test('学生演示账号可登录并显示用户标识', async ({ page }) => {
  await page.goto(HOME);
  await page.click('#btn-login');
  await page.fill('#login-user', 'student');
  await page.fill('#login-pass', '123456');
  await page.locator('#login-modal').getByRole('button', { name: '登录', exact: true }).click();

  await expect(page.locator('#user-chip')).toContainText('student');
  await expect(page.locator('#btn-logout')).toBeVisible();
});

test('背单词：加载词库、评分推进并支持自测', async ({ page }) => {
  await page.goto(HOME);
  await page.click('#tab-vocab');
  const word = page.locator('#vocab-card .vocab-word');
  await expect(word).toBeVisible({ timeout: 15000 });
  const first = (await word.textContent()).trim();
  expect(first.length).toBeGreaterThan(1);
  await expect(page.locator('#vocab-card .vocab-trans')).not.toBeEmpty();

  // 认识（四档：重来/困难/良好/简单）→ 推进到下个词、已学 +1
  await expect(page.locator('#vocab-card .vocab-grade-again')).toBeVisible();
  await expect(page.locator('#vocab-card .vocab-grade-easy')).toBeVisible();
  await page.click('#vocab-card .vocab-grade-good');
  await expect(word).not.toHaveText(first);
  await expect(page.locator('#vocab-stat-learned')).toHaveText('1');

  // 切到「自测」分区：默认题型（选释义）自动出题，作答显示对错
  await page.click('#vocab-sub-quiz');
  await expect(page.locator('#vocab-sub-quiz')).toHaveClass(/active/);
  await expect(page.locator('#vocab-view-quiz')).toBeVisible();
  await expect(page.locator('#vocab-card .vocab-option')).toHaveCount(4);
  await page.locator('#vocab-card .vocab-option').first().click();
  await expect(page.locator('#vocab-card .vocab-quiz-result')).toBeVisible();

  // 点题型卡片直接切换到「拼写」并出新题
  await page.click('.vocab-quiz-type[data-type="spelling"]');
  await expect(page.locator('.vocab-quiz-type[data-type="spelling"]')).toHaveClass(/active/);
  await expect(page.locator('#vocab-spell-input')).toBeVisible();
  await page.fill('#vocab-spell-input', 'zzzz');
  await page.getByRole('button', { name: '提交' }).click();
  await expect(page.locator('#vocab-card .vocab-quiz-result')).toContainText('正确答案');

  // 切到「错词本」分区：刚才的错词已记录（不再堆在学习卡片下面）
  await page.click('#vocab-sub-mistakes');
  await expect(page.locator('#vocab-view-mistakes')).toBeVisible();
  await expect(page.locator('#vocab-mistakes-list .vocab-mistake-item').first()).toBeVisible();
  await expect(page.locator('#vocab-mistakes-count')).not.toHaveText('0 个词 · 0 次错误');

  // 回「自测」：点题型卡片直接切换题型
  await page.click('#vocab-sub-quiz');
  await page.click('.vocab-quiz-type[data-type="multi"]');
  await expect(page.locator('#vocab-card .vocab-option')).toHaveCount(5);
  await page.getByRole('button', { name: '提交答案' }).click();
  await expect(page.locator('#vocab-card .vocab-quiz-result')).toBeVisible();

  // 熟词生义：只有精选条目（有熟义 + 生义选项）
  await page.click('.vocab-quiz-type[data-type="polysemy"]');
  await expect(page.locator('#vocab-card .vocab-poly-common')).toBeVisible();
  await expect(page.locator('#vocab-card .vocab-option')).toHaveCount(4);
  await page.locator('#vocab-card .vocab-option').first().click();
  await expect(page.locator('#vocab-card .vocab-quiz-result')).toBeVisible();

  // 看义选词
  await page.click('.vocab-quiz-type[data-type="meaning"]');
  await expect(page.locator('#vocab-card .vocab-quiz-prompt')).toBeVisible();
  await expect(page.locator('#vocab-card .vocab-option')).toHaveCount(4);

  // 返回学习：同一张 #vocab-card 移回学习区，继续卡片学习
  await page.getByRole('button', { name: '返回学习' }).click();
  await expect(page.locator('#vocab-sub-study')).toHaveClass(/active/);
  await expect(page.locator('#vocab-card .vocab-word')).toBeVisible();
});

test('背单词：登录后导入并删除自定义词书', async ({ page }) => {
  await page.goto(HOME);
  await page.click('#btn-login');
  await page.fill('#login-user', 'student');
  await page.fill('#login-pass', '123456');
  await page.locator('#login-modal').getByRole('button', { name: '登录', exact: true }).click();
  await expect(page.locator('#user-chip')).toContainText('student');
  await page.click('#tab-vocab');
  await expect(page.locator('#vocab-card .vocab-word')).toBeVisible({ timeout: 15000 });

  await page.setInputFiles('#vocab-file', {
    name: '我的补漏词书.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('abandon\tabandon vt. 放弃\nbook\tn. 书\n', 'utf8'),
  });
  await expect(page.locator('#vocab-msg')).toContainText('已导入');
  await expect(page.locator('#vocab-book')).toHaveValue(/^user:/);
  await expect(page.locator('#vocab-delete-btn')).toBeVisible();
  await expect(page.locator('#vocab-card .vocab-word')).toHaveText('abandon');

  page.on('dialog', (dialog) => dialog.accept());
  await page.click('#vocab-delete-btn');
  await expect(page.locator('#vocab-book')).toHaveValue('cet4');
  await expect(page.locator('#vocab-delete-btn')).toBeHidden();
});
