// Guarda lo que se va usando para no volver a bajarlo. El código se pide siempre a la red; los datos del barrio, solo la primera vez.
// Cada versión tiene su caja: al salir una nueva se tira la vieja, para no mezclar datos de una con código de otra
const CAJA = 'latina-sur-' + (new URL(self.location).searchParams.get('v') || '0');
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(l => Promise.all(l.filter(k => k.startsWith('latina-sur-') && k !== CAJA).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url); if (e.request.method !== 'GET' || u.origin !== location.origin || e.request.headers.has('range')) return;
  const dato = /\/(datos|fuentes|lib)\//.test(u.pathname);
  const guarda = r => { if (r.ok && r.status === 200) { const c = r.clone(); caches.open(CAJA).then(k => k.put(e.request, c)).catch(() => {}); } return r; };
  e.respondWith(dato ? caches.match(e.request).then(r => r || fetch(e.request).then(guarda)) : fetch(e.request).then(guarda).catch(() => caches.match(e.request).then(r => r || Response.error())));
});
