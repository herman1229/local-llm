import unittest
import hashlib
from examples.recheck import read, verify
from copy import deepcopy
from jsonschema import Draft202012Validator
from resilience import ROOT
from resilience.spec import INPUT, OUTPUT, artifacts, METRICS
from resilience.evaluate import evaluate, load, unique, validate


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.data = load(ROOT / "examples/case2.input.json")

    def test_contracts(self):
        for spec in (INPUT, OUTPUT):
            Draft202012Validator.check_schema(spec)
        for path, content in artifacts():
            self.assertEqual(path.read_text("utf-8"), content + "\n", str(path))

    def test_independent_replay(self):
        result = read(ROOT / "examples/case2.output.json")
        verify(result)
        result["runs"][0]["contributions"]["Pe"] = 0
        with self.assertRaises(ValueError):
            verify(result)

    def test_source_manifest_if_present(self):
        manifest = (ROOT / "knowledge/README.md").read_text("utf-8")
        folder = ROOT / "项目相关技术文档"
        if folder.exists():
            for line in manifest.splitlines():
                if line.startswith(("|A|", "|B|", "|C|", "|D|")):
                    _, key, name, digest, _ = line.split("|")
                    actual = hashlib.sha256((folder / (name + ".docx")).read_bytes()).hexdigest()
                    self.assertEqual(actual.upper(), digest, f"原件 {key} 有变更，需复核引用")

    def test_golden(self):
        before = deepcopy(self.data)
        out = evaluate(self.data)
        self.assertEqual(before, self.data)
        self.assertEqual(out, load(ROOT / "examples/case2.output.json"))
        self.assertEqual(
            [m["value"] for m in out["metrics"].values()],
            [0.4, 0.8, 20000, 0.2, 0.8, 40000, 0.6, 0.9, 0.1, 2, 0.5],
        )
        self.assertEqual(
            [m["normalized"] for m in out["metrics"].values()],
            [0.8, 0.8, 0.8, 0.8, 0.8, 0.6, 0.7, 0.9, 0.1, 0.8, 0.5],
        )
        for run, groups, r in zip(
            out["runs"],
            [(0.8, 0.71, 0.595), (0.8, 0.74, 0.595), (0.8, 0.74, 0.635)],
            [0.7025, 0.723, 0.6995],
            strict=True,
        ):
            self.assertEqual(tuple(run["group_scores"].values()), groups)
            self.assertEqual(run["R"], r)
            self.assertAlmostEqual(sum(run["global_weights"].values()), 1)
            self.assertAlmostEqual(sum(run["contributions"].values()), r)
        self.assertEqual(out["runs"][0]["contributions"]["PD"], 0.128)
        self.assertFalse(out["approved"])

    def test_bad_data(self):
        for record, field, bad in [
            ("hidden", "start_s", 10.4),
            ("disturbed", "end_s", 31),
            ("hidden", "refs", []),
            ("hidden", "payload_bits", -1),
            ("monitor", "detected", 21),
            ("monitor", "transmissions", 0),
            ("events", "attacks", 0),
            ("events", "defended", 18),
            ("events", "rebuilt", 3),
            ("decline", "end_s", 20),
            ("stable", "initial_bps", 0),
            ("methods", "scores", {"x": 1.1}),
            ("recovery", "communications", 0),
            ("recovery", "switched", 21),
            ("route", "nodes", ["n2"]),
            ("route", "start_s", 42),
            ("route", "start_s", float("nan")),
            ("monitor", "extra", 1),
        ]:
            with self.subTest(record=record, field=field), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                data["records"][record][field] = bad
                evaluate(data)

    def test_reject_unreviewed_or_missing(self):
        for path, v in [
            (("runs", 0, "weights", "E", "Te"), -0.1),
            (("runs", 0, "weights", "top", "D"), 0.39),
            (("runs", 0, "weights", "C"), {}),
            (("runs", 0, "review"), "approved"),
            (("runs", 0, "id"), "focus"),
            (("windows", "hidden"), [5, 21]),
            (("records", "hidden", "end_s"), True),
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                d = deepcopy(self.data)
                target = d
                for k in path[:-1]:
                    target = target[k]
                target[path[-1]] = v
                evaluate(d)
        with self.assertRaises(ValueError):
            unique([("id", 1), ("id", 2)])
        for k in METRICS:
            out = evaluate(self.data)
            del out["metrics"][k]
            with self.assertRaises(ValueError):
                validate(out, OUTPUT)

    def test_clipping(self):
        records = self.data["records"]
        records["stable"]["restored_bps"] = 1100000
        records["decline"]["end_bps"] = 1200000
        records["methods"]["scores"] = {str(k): 1 for k in range(6)}
        metrics = evaluate(self.data)["metrics"]
        for k, v in [("rho", 1.1), ("eta_d", -20000)]:
            self.assertEqual(metrics[k]["value"], v)
            self.assertEqual(metrics[k]["normalized"], 1)
            self.assertTrue(metrics[k]["clipped"])
        self.assertEqual(metrics["Ce"]["value"], 1)
