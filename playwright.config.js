import { defineConfig, devices } from '@playwright/test';

/**
 * 端到端测试：启动真实 FastAPI 后端，验证零构建前端的核心交互。
 * 不覆盖依赖用户 Key 的 AI 生成链路，避免 E2E 依赖外部模型。
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 45000,
  expect: { timeout: 10000 },
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:8099',
    trace: 'retain-on-failure',
    ...devices['Desktop Chrome'],
  },
  webServer: {
    command: 'python -m uvicorn app.main:app --host 127.0.0.1 --port 8099',
    cwd: './backend',
    url: 'http://127.0.0.1:8099/health',
    reuseExistingServer: true,
    timeout: 180000,
    // E2E 一轮会连发大量 API 请求；放宽限流避免测试被 429 打断（生产默认不变）
    env: {
      RATE_LIMIT_PER_MIN: '100000',
      CHAT_RATE_LIMIT_PER_MIN: '100000',
    },
  },
});
