"""独立复核固定样例。只用标准库，不导入项目、策略文件或模型。"""

import json
from decimal import Decimal as D
from pathlib import Path
import sys


def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"), parse_float=D, parse_int=D)


def match(label, got, want):
    if got != want:
        raise ValueError(f"{label} 不一致，文件值 {got}，复核值 {want}")


def verify(output):
    data = read(Path(__file__).with_name("case2.input.json"))
    for field, value in data.items():
        if field != "runs":
            match(field, output[field], value)
    match("approved", output["approved"], False)
    r = data["records"]

    def dt(record):
        return r[record]["end_s"] - r[record]["start_s"]

    m, e, s, c, y, path = (
        r[k] for k in ["monitor", "events", "stable", "recovery", "decline", "route"]
    )
    keys = ["Te", "Ce", "re", "Pe", "PD", "eta_d", "TD", "rho", "Pc1", "Tcon", "Pc2"]
    raw = [
        dt("hidden"),
        D(".2") * min(5, sum(r["methods"]["scores"].values())),
        r["hidden"]["payload_bits"] / dt("hidden"),
        m["detected"] / m["transmissions"],
        e["defended"] / e["attacks"],
        (y["before_bps"] - y["end_bps"]) / dt("decline"),
        dt("disturbed"),
        s["restored_bps"] / s["initial_bps"],
        c["switched"] / c["communications"],
        max(path["active_s"].values()) - path["start_s"],
        e["rebuilt"] / (e["attacks"] - e["defended"] - e["recovered"]),
    ]
    caps = [2, 1, 25000, 1, 1, 100000, 2, 1, 1, 10, 1]
    scaled = {}
    match("指标集合", set(output["metrics"]), set(keys))
    for k, x, cap in zip(keys, raw, caps, strict=True):
        z = max(D(0), min(D(1), x / cap))
        scaled[k] = 1 - z if k in ("Te", "Pe", "eta_d", "TD", "Tcon") else z
        match(k, output["metrics"][k]["value"], x)
        match(k, output["metrics"][k]["normalized"], scaled[k])
    for expected, run, golden in zip(
        data["runs"], output["runs"], [".7025", ".723", ".6995"], strict=True
    ):
        for k, v in expected.items():
            match(k, run[k], v)
        total = D(0)
        w = expected["weights"]
        for group in "EDC":
            subtotal = D(0)
            for k, inner in w[group].items():
                weight = inner * w["top"][group]
                contribution = scaled[k] * weight
                match(k, run["global_weights"][k], weight)
                match(k, run["contributions"][k], contribution)
                subtotal += scaled[k] * inner
                total += contribution
            match(group, run["group_scores"][group], subtotal)
        match(run["id"], run["R"], total)
        match("手算", total, D(golden))
        print(run["id"], f"{total:.4f}", "OK")


if __name__ == "__main__":
    verify(
        read(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("case2.output.json"))
    )
