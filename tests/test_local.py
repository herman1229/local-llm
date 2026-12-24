"""无需 GPU 或权重，使用模拟流式响应测试程序校验逻辑。"""

import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import demo
import setup_env


class ConfigurationTests(unittest.TestCase):
    def infer(self, query, raw):
        event = dict(content=raw, timings={"predicted_per_second": 30}, stop=True)
        stream = io.BytesIO(("data: " + json.dumps(event) + "\n").encode())
        with patch.object(demo.http, "open", return_value=stream):
            return demo.request(query)

    def test_all_eight_examples(self):
        self.assertEqual(len(demo.CASES), 8)
        for query, values in demo.CASES:
            with self.subTest(query=query):
                expected = dict(zip(demo.ENUM, values))
                row = self.infer(query, json.dumps(expected))
                self.assertEqual(row["output"], expected)
                self.assertEqual(row["guard"], values[1] == "REVIEW")

    def test_missing_or_conflicting_goal(self):
        for query, width in [("带宽10 MHz。", 10), ("20 MHz，可靠性和低时延都优先。", 20)]:
            for mode, n in [("QPSK", 3), ("REVIEW", 0)]:
                raw = dict(bandwidth_mhz=width, modulation=mode, retries=n)
                row = self.infer(query, json.dumps(raw))
                self.assertEqual(
                    row["output"], dict(bandwidth_mhz=0, modulation="REVIEW", retries=0)
                )

    def test_bad_format_or_wrong_configuration(self):
        for raw in [
            "not json",
            "{}",
            '{"bandwidth_mhz":10,"modulation":"QPSK","retries":true}',
            '{"bandwidth_mhz":10,"modulation":"16QAM","retries":0}',
            '{"bandwidth_mhz":5,"modulation":"QPSK","retries":3}',
        ]:
            with self.subTest(raw=raw):
                self.assertTrue(self.infer("10 MHz 可靠性优先", raw)["guard"])

    def test_cache_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "sample")
            digest = hashlib.sha256(b"sample").hexdigest()
            self.assertFalse(setup_env.check(path, digest))
            path.write_bytes(b"sample")
            with patch("setup_env.subprocess.run") as run:
                setup_env.fetch(path, "https://example.invalid", digest)
                run.assert_not_called()
            path.write_bytes(b"changed")
            self.assertFalse(setup_env.check(path, digest))

    def test_translation_preserves_setting_value(self):
        from chat_zh import translate

        original = b"label:`Temperature`,value:`temperature`"
        translated = translate(original).decode()
        self.assertIn("温度", translated)
        self.assertIn("value:`temperature`", translated)
