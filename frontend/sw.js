/**
 * Service Worker：只接管 /static 静态资源
 *
 * - vendor / css 版本稳定，缓存优先，减少重复下载；
 * - HTML / 业务 JS 走网络优先，失败回退缓存，保证改完刷新即生效；
 * - 仅 GET、同源、/static 范围，不缓存任何 API 响应（对话与 Key 不落缓存）。
 */
const CACHE = 'cm-static-v1';
const PRECACHE = [
  '/static/index.html',
  '/static/css/theme.css',
  '/static/vendor/tailwind.min.js',
  '/static/vendor/marked.min.js',
  '/static/vendor/purify.min.js',
  '/static/vendor/highlight.min.js',
];

self.addEventListener('install', (event) => {
  self.skipWaiting();
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(PRECACHE)).catch(() => {}),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith('/static/')) return;

  const cacheFirst = url.pathname.startsWith('/static/vendor/') || url.pathname.startsWith('/static/css/');
  if (cacheFirst) {
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((resp) => {
        const copy = resp.clone();
        caches.open(CACHE).then((cache) => cache.put(req, copy));
        return resp;
      })),
    );
    return;
  }

  event.respondWith(
    fetch(req)
      .then((resp) => {
        const copy = resp.clone();
        caches.open(CACHE).then((cache) => cache.put(req, copy));
        return resp;
      })
      .catch(() => caches.match(req)),
  );
});
