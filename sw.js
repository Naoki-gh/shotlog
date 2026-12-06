// アプリ本体はキャッシュ優先、航空写真タイルは見たものを保存（電波が弱いコースでも再表示できるように）
const APP = 'shotlog-app-v3', TILES = 'shotlog-tiles-v1', MAX_TILES = 3000;
const SHELL = ['./', 'index.html', 'manifest.webmanifest', 'icon.svg', 'icon-192.png',
  'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css', 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'];
self.addEventListener('install', e => { e.waitUntil(caches.open(APP).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== APP && k !== TILES).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET') return;
  if (u.hostname === 'cyberjapandata.gsi.go.jp' || u.hostname === 'server.arcgisonline.com') {
    e.respondWith(caches.open(TILES).then(async c => {
      const hit = await c.match(e.request);
      if (hit) return hit;
      try {
        const res = await fetch(e.request);
        if (res.ok || res.type === 'opaque') { c.put(e.request, res.clone()); trim(c); }
        return res;
      } catch (err) { return hit || Response.error(); }
    }));
    return;
  }
  // アプリ本体：ネット優先（更新を反映）→ 失敗時キャッシュ
  e.respondWith(fetch(e.request).then(res => {
    if (res.ok && (u.origin === location.origin || u.hostname === 'unpkg.com')) caches.open(APP).then(c => c.put(e.request, res.clone()));
    return res;
  }).catch(() => caches.match(e.request).then(r => r || caches.match('index.html'))));
});
let trimming = false;
async function trim(c) {
  if (trimming) return; trimming = true;
  const keys = await c.keys();
  for (let i = 0; i < keys.length - MAX_TILES; i++) await c.delete(keys[i]);
  trimming = false;
}
