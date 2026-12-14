/**
 * Lighthouse CI：对零构建前端做性能 / 可访问性 / 最佳实践基线门禁。
 * 只作为告警门禁（warn），避免本地机器抖动导致 CI 直接失败。
 */
module.exports = {
  ci: {
    collect: {
      url: [
        'http://127.0.0.1:8099/static/index.html',
        'http://127.0.0.1:8099/static/dist/index.html',
      ],
      startServerCommand: 'npm run serve:lighthouse',
      startServerReadyPattern: 'Application startup complete',
      startServerReadyTimeout: 180000,
      numberOfRuns: 1,
      settings: {
        chromeFlags: '--headless=new --no-sandbox --disable-gpu',
      },
    },
    assert: {
      assertions: {
        'categories:performance': ['warn', { minScore: 0.6 }],
        'categories:accessibility': ['warn', { minScore: 0.8 }],
        'categories:best-practices': ['warn', { minScore: 0.8 }],
        'categories:seo': ['warn', { minScore: 0.8 }],
      },
    },
    upload: {
      target: 'filesystem',
      outputDir: './reports/lighthouse',
    },
  },
};
