// Service Worker: يخلّي البرنامج يتثبت كتطبيق، يشتغل بدون نت، وتظهر الإشعارات
const CACHE = 'church-app-v3';
const CORE = ['./deacons2.html', './manifest2.webmanifest', './icon2-192.png', './icon2-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => Promise.allSettled(CORE.map(u => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (/firebaseio\.com|firebasedatabase\.app/.test(url.hostname)) return;   // بيانات السيرفر دايماً مباشرة
  if (req.mode === 'navigate') {                                              // الصفحة: النسخة الأحدث أولاً، والمحفوظة لو مفيش نت
    e.respondWith(fetch(req).then(r => { const cp = r.clone(); caches.open(CACHE).then(c => c.put('./deacons2.html', cp)); return r; })
      .catch(() => caches.match('./deacons2.html')));
    return;
  }
  e.respondWith(caches.match(req).then(hit => hit || fetch(req).then(r => {   // الخطوط والأيقونات: من المحفوظ أولاً
    if (r && (r.ok || r.type === 'opaque')) { const cp = r.clone(); caches.open(CACHE).then(c => c.put(req, cp)); }
    return r;
  }).catch(() => hit)));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(cs => cs.length ? cs[0].focus() : self.clients.openWindow('./deacons2.html')));
});

// إشعار جاي من السيرفر (Web Push) حتى لو البرنامج مقفول
self.addEventListener('push', e => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { title: 'ني أنجلوس', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'ني أنجلوس', {
    body: d.body || '', icon: 'icon2-192.png', badge: 'icon2-192.png', dir: 'rtl', lang: 'ar',
    tag: d.tag || ('n-' + Date.now()), vibrate: [200, 100, 200]
  }));
});
