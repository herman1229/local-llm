"use strict";

// The upstream worker ignores query strings. Enter via /assistant, then retire
// only the two known registrations before requesting the embedded native UI.
async function retireLegacyCache() {
  if ("serviceWorker" in navigator) {
    for (const reg of await navigator.serviceWorker.getRegistrations()) {
      const worker = reg.active || reg.waiting || reg.installing;
      if (worker && ["/service-worker.js", "/sw.js"].includes(new URL(worker.scriptURL).pathname)) {
        await reg.unregister();
      }
    }
  }
  if ("caches" in window) {
    const names = await caches.keys();
    await Promise.all(names.filter(name => name.startsWith("llama-ui-")).map(name => caches.delete(name)));
  }
}
retireLegacyCache().catch(error => console.warn("页面缓存检查失败", error)).finally(() => {
  document.getElementById("chat").src = "/?native=1";
});
