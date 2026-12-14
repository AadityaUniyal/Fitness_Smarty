// The previous version of this app registered a service worker at /sw.js. This replacement removes
// itself, so browsers that visited the old app stop serving its cached files. Nothing registers it now.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) => {
  event.waitUntil(
    self.registration
      .unregister()
      .then(() => self.clients.matchAll({ type: 'window' }))
      .then((clients) => clients.forEach((client) => client.navigate(client.url))),
  );
});
