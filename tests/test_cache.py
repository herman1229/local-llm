"""Reproduce the old path-only cache collision in an isolated browser."""

import os
import threading
import unittest
from unittest.mock import patch
import chat_zh


class Handler(chat_zh.Local):
    legacy = True

    def do_GET(self):
        if self.legacy and self.path == "/seed":
            return self.reply(200, b"seed", "text/html")
        if self.legacy and self.path == "/service-worker.js":
            return self.reply(
                200,
                b"""
self.addEventListener("install",e=>e.waitUntil(caches.open("llama-ui-legacy").then(c=>c.put("/",new Response("<title>Llama Chat</title>",{headers:{"Content-Type":"text/html"}})))));
self.addEventListener("activate",e=>e.waitUntil(clients.claim()));
self.addEventListener("fetch",e=>{
 if(new URL(e.request.url).pathname==="/") e.respondWith(caches.match("/").then(r=>r||fetch(e.request)));
});
""",
                "text/javascript",
            )
        if self.path == "/?native=1":
            return self.reply_native()
        super().do_GET()

    def reply_native(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<p>native</p>")


@unittest.skipUnless(os.getenv("RUN_WEB") == "1", "浏览器旧缓存迁移")
class CacheTest(unittest.TestCase):
    def test_migrate(self):
        from playwright.sync_api import sync_playwright, expect

        Handler.legacy = True
        with chat_zh.WebServer(("127.0.0.1", 0), Handler) as server, sync_playwright() as pw:
            origin = f"http://127.0.0.1:{server.server_port}"
            options = {"channel": "chrome"}
            if os.getenv("CACHE_BROWSER"):
                options = {"executable_path": os.environ["CACHE_BROWSER"]}
            browser = pw.chromium.launch(**options, timeout=12000)
            with patch.object(chat_zh, "local", origin):
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    page = browser.new_page()
                    page.goto(origin + "/seed")
                    page.evaluate(
                        """async () => {
                      localStorage.setItem('rag.owner','b'.repeat(32));
                      await caches.open('keep-this');
                      await navigator.serviceWorker.register('/service-worker.js');
                      await navigator.serviceWorker.ready;
                    }"""
                    )
                    page.wait_for_function("!!navigator.serviceWorker.controller", timeout=5000)
                    page.goto(origin + "/?v=old")
                    self.assertEqual(page.title(), "Llama Chat")
                    Handler.legacy = False
                    page.goto(origin + "/assistant?launch=1")
                    expect(page.locator("#manage")).to_be_visible()
                    expect(page.frame_locator("#chat").locator("p")).to_have_text("native")
                    self.assertEqual(page.evaluate("localStorage.getItem('rag.owner')"), "b" * 32)
                    self.assertEqual(page.evaluate("caches.keys()"), ["keep-this"])
                    page.goto(origin + "/")
                    expect(page.locator("#knowledge")).to_be_visible()
                    self.assertIn("?v=", page.locator("script[src*='app.js']").get_attribute("src"))
                finally:
                    browser.close()
                    server.shutdown()
