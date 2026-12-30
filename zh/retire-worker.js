// Replace llama.cpp's cache-first worker on this origin only. No fetch handler.
self.addEventListener("install", event => event.waitUntil(self.skipWaiting()));
self.addEventListener("activate", event => event.waitUntil((async () => {
  await self.clients.claim();
  await self.registration.unregister();
  const names = await caches.keys();
  await Promise.all(names.filter(name => name.startsWith("llama-ui-")).map(name => caches.delete(name)));
})()));
