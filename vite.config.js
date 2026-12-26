import { defineConfig } from 'vite';
import { copyFileSync, mkdirSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, URL } from 'node:url';

const vendorDir = fileURLToPath(new URL('./frontend/vendor', import.meta.url));
const distVendorDir = fileURLToPath(new URL('./frontend/dist/vendor', import.meta.url));
const vocabDir = fileURLToPath(new URL('./frontend/vocab', import.meta.url));
const distVocabDir = fileURLToPath(new URL('./frontend/dist/vocab', import.meta.url));

/**
 * 递归复制目录。不用 fs.cpSync：Node 24 在 Windows 中文路径上用 cpSync 复制目录会报
 * EIO Access is denied（\\?\ 扩展路径被拒），手工 mkdir + copyFile 则正常。
 */
function copyDir(src, dest) {
  mkdirSync(dest, { recursive: true });
  for (const entry of readdirSync(src, { withFileTypes: true })) {
    const from = join(src, entry.name);
    const to = join(dest, entry.name);
    if (entry.isDirectory()) copyDir(from, to);
    else copyFileSync(from, to);
  }
}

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
  // vocab（四六级词库 JSON）同样原样复制，按 document.baseURI 动态 fetch。
  publicDir: false,
  plugins: [{
    name: 'copy-vendor',
    closeBundle() {
      copyDir(vendorDir, distVendorDir);
      copyDir(vocabDir, distVocabDir);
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
