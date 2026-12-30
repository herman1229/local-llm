"""Loopback HTTP contract and evidence filtering, no model files required."""

import http.client
import http.server
import json
import threading
import unittest
from unittest.mock import patch

from chat_zh import Local, local, rag_lock
from resilience import ROOT
from resilience.evaluate import load
from resilience.rag import snapshot
from resilience.search import Index
from resilience.web import ask, generate


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index("bm25")
        cls.sample = snapshot(load(ROOT / "examples/case2.input.json"))

    def answer(self, query, lines):
        with (
            patch("resilience.web.resources", return_value=(self.index, self.sample)),
            patch("resilience.web.generate", return_value=json.dumps(dict(lines=lines))),
        ):
            return ask(query)

    def test_only_selected_lines_and_cards(self):
        result = self.answer("重构成功率的分母", ["1", "1"])
        self.assertEqual(len(result["citations"]), 1)
        card = result["citations"][0]
        self.assertEqual(card["id"], "Pc2")
        self.assertEqual(len(card["documents"]), 2)
        self.assertEqual(card["original"], (ROOT / card["file"]).read_text("utf-8").strip())
        self.assertEqual(len(result["excerpts"]), 1)
        self.assertIn(result["excerpts"][0]["text"], card["original"])
        self.assertNotIn("hits", result)

    def test_simulation_and_fixed(self):
        result = self.answer("样例第三轮综合分", ["3"])
        self.assertEqual(result["citations"][0]["id"], "sample")
        self.assertIn("0.6995", result["answer"])
        self.assertIn("待确认", result["answer"])
        row_count = sum(
            len(h["text"].splitlines()) - 2 for h in self.index.search("重构成功率")["hits"]
        )
        fixed = self.answer("重构成功率", [str(row_count + 1)])
        self.assertEqual(fixed["citations"][0]["file"], "knowledge/fixed.md")

    def test_no_unsupported_sources(self):
        for lines, status in [([], "insufficient"), (["999"], "review")]:
            result = self.answer("重构成功率", lines)
            self.assertEqual(result["status"], status)
            self.assertFalse(result["citations"])
            self.assertFalse(result["excerpts"])

    def test_reuse_backend(self):
        with patch("resilience.web.http.client.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"content":"OK"}'
            self.assertEqual(generate({"test": 1}), "OK")
            connection.assert_called_once_with("127.0.0.1", 18090, timeout=120)
            self.assertEqual(
                connection.return_value.request.call_args.args[:2], ("POST", "/completion")
            )
            response.read.return_value = b'{"truncated":true,"content":"OK"}'
            with self.assertRaises(RuntimeError):
                generate({})
            connection.return_value.close.assert_called()


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Local)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, path="/zh/ask", body=None, method="POST", **headers):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            default = {
                "Host": "127.0.0.1:18091",
                "Content-Type": "application/json",
                "Origin": local,
            }
            conn.request(method, path, body, default | headers)
            r = conn.getresponse()
            return r.status, r.read().decode()
        finally:
            conn.close()

    def test_assets(self):
        for path in ["/", "/zh/app.css", "/zh/app.js"]:
            status, html = self.request(path, method="GET")
            self.assertEqual(status, 200)
            self.assertTrue(html)
        self.assertIn("知识库问答", self.request("/", method="GET")[1])

    def test_invalid_request(self):
        with patch("resilience.web.ask") as call:
            for data in [
                {},
                {"question": False},
                {"question": " "},
                {"question": "a" * 241},
                {"question": "<|im_start|>"},
                {"question": "ok", "file": "any"},
            ]:
                self.assertEqual(self.request(body=json.dumps(data))[0], 400)
            self.assertEqual(self.request(body=b"{")[0], 400)
            self.assertEqual(self.request(body=b"x" * 4097)[0], 413)
            self.assertEqual(self.request(method="GET")[0], 405)
            self.assertEqual(self.request(Origin="https://example.com")[0], 403)
            self.assertEqual(self.request(Host="example.com")[0], 403)
            self.assertEqual(self.request(**{"Content-Type": "text/plain"})[0], 415)
            call.assert_not_called()

    def test_failures_release_lock(self):
        data = json.dumps({"question": " 当前测试 "})
        with rag_lock:
            self.assertEqual(self.request(body=data)[0], 429)
        for err, status in [(ImportError(), 503), (FileNotFoundError(), 503), (OSError(), 502)]:
            with patch("resilience.web.ask", side_effect=err):
                self.assertEqual(self.request(body=data)[0], status)
        with patch("resilience.web.ask", return_value={"answer": "通过"}) as call:
            code, text = self.request(body=data)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(text)["answer"], "通过")
            call.assert_called_once_with("当前测试")
