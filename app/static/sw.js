// LAN File Server — Service Worker
// 策略：静态资源网络优先（局域网内服务器几乎总在线，改完代码能立刻生效），
//       仅在同源接口/文件流之外做缓存，断网时回落到缓存。
const CACHE_NAME = 'fileserver-v0.3.0';
const ASSETS = [
    '/',
    '/static/vendor/fontawesome-6.0.0-beta3/css/all.min.css',
    '/static/vendor/highlight-11.9.0/highlight.min.js',
    '/static/vendor/highlight-11.9.0/github-dark.min.css',
    '/static/vendor/marked-12.0.0/marked.min.js',
];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => cache.addAll(ASSETS))
            .catch(() => null)  // 预缓存失败不影响安装
    );
    self.skipWaiting();
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((keys) => Promise.all(
            keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
        ))
    );
    self.clients.claim();
});

self.addEventListener('fetch', (event) => {
    if (event.request.method !== 'GET') return;

    const url = new URL(event.request.url);
    // 只处理同源请求；目录接口与文件直链不做缓存，避免拿到过期列表/占满空间
    if (url.origin !== self.location.origin) return;
    if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/files/')) return;

    event.respondWith(
        fetch(event.request).then((response) => {
            if (response && response.status === 200) {
                const clone = response.clone();
                caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone)).catch(() => null);
            }
            return response;
        }).catch(() =>
            caches.match(event.request).then((cached) => cached || caches.match('/'))
        )
    );
});
