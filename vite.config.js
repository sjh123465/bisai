import { defineConfig } from 'vite';
import { cpSync } from 'node:fs';
import { fileURLToPath, URL } from 'node:url';

const vendorDir = fileURLToPath(new URL('./frontend/vendor', import.meta.url));
const distVendorDir = fileURLToPath(new URL('./frontend/dist/vendor', import.meta.url));

/**
 * 生产构建（可选）：把前端 ES Modules 打包、压缩并按需分包到 frontend/dist。
 * 默认运行方式仍是零构建静态文件（backend 直接服务 frontend/），
 * 构建产物仅作为可选的部署形态，断网演示不依赖本配置。
 */
export default defineConfig({
  root: fileURLToPath(new URL('./frontend', import.meta.url)),
  base: './',
  // vendor 不交给 Vite 打包，构建后原样复制到 dist/vendor：
  // 页面里的 <script src="./vendor/..."> 继续用本地全局库，端侧 AI 也能按 baseURI 找到 wasm。
  publicDir: false,
  plugins: [{
    name: 'copy-vendor',
    closeBundle() {
      cpSync(vendorDir, distVendorDir, { recursive: true });
    },
  }],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    target: 'es2020',
    cssCodeSplit: false,
    rollupOptions: {
      input: fileURLToPath(new URL('./frontend/index.html', import.meta.url)),
      output: {
        // 端侧 AI 适配层按需加载，不阻塞首屏
        manualChunks(id) {
          if (id.includes('localAi')) return 'local-ai';
        },
      },
    },
  },
});
