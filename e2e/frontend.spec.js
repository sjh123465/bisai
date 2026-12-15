import { test, expect } from '@playwright/test';

const HOME = '/static/index.html';

test('首页加载与机构版演示入口', async ({ page }) => {
  await page.goto(HOME);
  await expect(page).toHaveTitle(/CodeMentor/);
  await expect(page.locator('#btn-org')).toBeVisible();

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
  await node.click();
  await expect(page.locator('#graph-detail')).toBeVisible();

  await page.getByRole('button', { name: '进入学习画布' }).click();
  const canvas = page.locator('#graph-canvas');
  await expect(canvas).toBeVisible();
  await expect(canvas).toContainText('微讲解');
  await expect(canvas).toContainText('练一题');
  await expect(canvas.locator('#canvas-gap-step')).toContainText('缺口与补练');
  await expect(canvas.getByRole('button', { name: 'AI 三句话讲解' })).toBeVisible();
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
