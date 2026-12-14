/**
 * Lighthouse CI 启动器：复用 Playwright 已安装的 Chromium，
 * 避免要求使用者手动配置 CHROME_PATH。
 */
import { spawnSync } from 'node:child_process';
import { chromium } from 'playwright';

const chromePath = chromium.executablePath();
const npx = process.platform === 'win32' ? 'npx.cmd' : 'npx';
const result = spawnSync(npx, ['lhci', 'autorun'], {
  stdio: 'inherit',
  env: { ...process.env, CHROME_PATH: chromePath },
  shell: process.platform === 'win32',
});
process.exit(result.status ?? 1);
