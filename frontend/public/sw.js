// Smarty service worker: makes the app shell open without a network.
//   navigations      network first with a 4 s timeout, falling back to the cached index.html (the SPA
//                    handles the route); a slow network no longer leaves the page blank
//   /assets/*        cache first: Vite names these by content hash, so a cached copy is never stale
//   other same-origin  stale-while-revalidate (icon, manifest)
// API calls go to another origin and are never touched here: the app caches reads itself and queues
// writes in an IndexedDB outbox. Bump VERSION to drop every old cache on the next activation.
const VERSION = 'smarty-v5';
const SHELL = ['/', '/index.html', '/manifest.webmanifest', '/favicon.svg'];
const MAX_ASSETS = 60;
const NAV_TIMEOUT_MS = 4000;

// Precache the shell *and* the hashed bundles index.html points at, so the very first visit is enough to
// open the app offline (the page has already fetched those files before the worker was installed).
async function precache() {
  const cache = await caches.open(VERSION);
  await cache.addAll(SHELL);
  const html = await (await cache.match('/index.html')).text();
  const assets = [...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)].map((m) => m[1]);
  await cache.addAll([...new Set(assets)]);
}

self.addEventListener('install', (event) => {
  event.waitUntil(precache().then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function trimAssets(cache) {
  const keys = (await cache.keys()).filter((req) => new URL(req.url).pathname.startsWith('/assets/'));
  // Cache keys come back in insertion order, so the oldest builds' files go first.
  await Promise.all(keys.slice(0, Math.max(0, keys.length - MAX_ASSETS)).map((req) => cache.delete(req)));
}

async function networkFirstPage(request) {
  const cache = await caches.open(VERSION);
  const network = fetch(request).then((response) => {
    if (response.ok) void cache.put('/index.html', response.clone());
    return response;
  });
  const cached = await cache.match('/index.html');
  if (!cached) return network.catch(() => Response.error());
  // Race the network against a timer: on a weak connection, serve the cached shell after NAV_TIMEOUT_MS
  // (the fetch keeps going in the background and refreshes the cache for next time).
  let timer;
  const slow = new Promise((resolve) => {
    timer = setTimeout(() => resolve(cached), NAV_TIMEOUT_MS);
  });
  try {
    return await Promise.race([network, slow]);
  } catch {
    return cached;
  } finally {
    clearTimeout(timer);
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(VERSION);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok) {
    await cache.put(request, response.clone());
    await trimAssets(cache);
  }
  return response;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(VERSION);
  const hit = await cache.match(request);
  const fresh = fetch(request)
    .then((response) => {
      if (response.ok) void cache.put(request, response.clone());
      return response;
    })
    .catch(() => hit ?? Response.error());
  return hit ?? fresh;
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === 'navigate') event.respondWith(networkFirstPage(request));
  else if (url.pathname.startsWith('/assets/')) event.respondWith(cacheFirst(request));
  else event.respondWith(staleWhileRevalidate(request));
});

// Push reminders (backend app/services/reminders.py). The payload is {title, body, url, tag}; a tag replaces an
// older reminder of the same kind instead of stacking them.
self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : '' };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || 'Smarty', {
      body: data.body || '',
      tag: data.tag || 'smarty',
      icon: '/favicon.svg',
      badge: '/favicon.svg',
      data: { url: data.url || '/' },
    }),
  );
});

// Open (or focus) Smarty at the reminder's page. Only same-origin paths are followed.
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const path = String(event.notification.data?.url || '/');
  const url = new URL(path.startsWith('/') ? path : '/', self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((wins) => {
      const open = wins.find((w) => new URL(w.url).origin === self.location.origin);
      if (open) return open.focus().then((w) => w.navigate(url));
      return self.clients.openWindow(url);
    }),
  );
});
