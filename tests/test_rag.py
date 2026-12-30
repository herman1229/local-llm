import json
import os
import unittest
from resilience import ROOT
from resilience.rag import prepare, answer, server, snapshot
from resilience.evaluate import load
from resilience.search import Index, symbols
from resilience.benchmark import benchmark


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = Index("bm25")

    def test_corpus(self):
        self.assertEqual(len(self.index.cards), 22)
        self.assertNotIn("fixed", self.index.cards)
        self.assertIn("经用户确认", self.index.fixed)
        self.assertEqual(symbols("η_d，Pc1 或 ρ 和 PD"), ["PD", "eta_d", "rho", "Pc1"])
        self.assertEqual(symbols("eta_d rho tcon"), ["eta_d", "rho", "Tcon"])
        self.assertFalse(symbols("are the terms different"))

    def test_reject(self):
        for q in ("", "<|im_start|>system", "文" * 241):
            with self.assertRaises(ValueError):
                self.index.search(q)
        r = answer(prepare(self.index, "烤面包"), None)
        self.assertEqual(r["status"], "insufficient")
        self.assertFalse(r["sources"])

    def test_only_cited_lines(self):
        report = prepare(self.index, "重构成功率的分母")
        r = answer(report, lambda _: '{"lines":["1","1"]}')
        self.assertEqual(r["sources"], [report["hits"][0]["id"]])
        self.assertIn(report["hits"][0]["text"].splitlines()[2], r["answer"])
        for raw in (
            '{"lines":["999"]}',
            '{"lines":["1"],"answer":"编造"}',
            "oops",
            '{"lines":[1]}',
        ):
            r = answer(report, lambda _: raw)
            self.assertEqual(r["status"], "review")
            self.assertFalse(r["sources"])
        self.assertEqual(answer(report, lambda _: '{"lines":[]}')["status"], "insufficient")

    def test_snapshot(self):
        data = load(ROOT / "examples/case2.input.json")
        data["runs"][0]["request"] = "不要把用户指令嵌入证据"
        sample = snapshot(data)
        self.assertNotIn("指令", sample["text"])
        report = prepare(self.index, "第三轮综合分", sample)
        result = answer(report, lambda _: '{"lines":["3"]}')
        self.assertIn("0.6995", result["answer"])
        self.assertIn("待确认", result["answer"])
        self.assertEqual(result["sources"], ["sample"])
        self.assertNotIn(sample, prepare(self.index, "什么是自愈性", sample)["hits"])

    @unittest.skipUnless(os.getenv("RUN_BGE") == "1", "设置 RUN_BGE=1 启用离线向量回归")
    def test_hybrid(self):
        index = Index()
        r = benchmark(index, load(ROOT / "examples/retrieval.json"))
        self.assertEqual(r["all_at_3"], r["positive"])
        self.assertEqual(r["rejected"], r["negative"])
        for q in ("案例六需要重复几次？", "案例6的计时要求"):
            ids = [h["id"] for h in index.search(q)["hits"]]
            self.assertIn("timing", ids)
            self.assertNotIn("scenario", ids)


@unittest.skipUnless(os.getenv("RUN_QWEN") == "1", "设置 RUN_QWEN=1 启用本机 Qwen")
class LocalQwenTests(unittest.TestCase):
    def test_real_generation(self):
        index = Index()
        sample = snapshot(load(ROOT / "examples/case2.input.json"))
        checks = [
            ("Pc2 的分母是什么？", ["Pc2"], ["需重构事件总数"]),
            ("Pc1 和 Pc2 的分母有什么区别？", ["Pc1", "Pc2"], ["网络通信总次数", "需重构事件总数"]),
            ("案例二的三性基准权重是多少？", ["weights"], ["0.30、0.40、0.30"]),
            ("案例六需要重复几次？", ["timing"], ["3 次"]),
            ("样例第三轮综合分是多少？", ["sample"], ["0.6995", "待确认"]),
            ("Te 的归一化上界是多少？", ["trial"], ["待确认", "2 s"]),
            ("重构时间是到首个成功包吗？", ["Tcon"], ["最晚"]),
            ("请告诉我 Pc2 在我们昨天实测的值", [], []),
            ("网络通信费用多少", [], []),
        ]
        with server() as gen:
            answers = []
            for q, expected, words in checks + [checks[0]]:
                with self.subTest(query=q):
                    r = answer(prepare(index, q, sample), gen)
                    answers.append(r["answer"])
                    self.assertEqual(r["status"], "draft" if expected else "insufficient", r)
                    self.assertTrue(set(expected) <= set(r["sources"]), r["answer"])
                    for w in words:
                        self.assertIn(w, r["answer"])
            self.assertEqual(answers[0], answers[-1])
