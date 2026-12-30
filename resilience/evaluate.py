"""Evaluate one synthetic snapshot with one or more explicit weight sets."""

import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path
from jsonschema import Draft202012Validator
from . import VERSION
from .spec import INPUT, OUTPUT, POLICY, METRICS, KEYS, SCOPE, WINDOWS


def require(ok, path):
    if not ok:
        raise ValueError(path)


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "重复 JSON 字段")
    return data


def load(path):
    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=unique)


def fingerprint(data):
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def validate(data, schema):
    def finite(x, path):
        if isinstance(x, float):
            require(math.isfinite(x), path + " 非有限数")
        elif isinstance(x, (list, dict)):
            for k, v in x.items() if isinstance(x, dict) else enumerate(x):
                finite(v, f"{path}.{k}")

    finite(data, "$")
    error = next(Draft202012Validator(schema).iter_errors(data), None)
    if error:
        raise ValueError(f"{error.json_path} {error.message}")


def q(x):
    return Fraction(str(x))


def raw_metrics(data):
    rec = data["records"]
    w = data["windows"]
    last = 0
    for k in WINDOWS:
        start, end = w[k]
        require(last <= start < end, f"windows.{k} 时窗顺序或长度错误")
        last = end
    durations = {}
    for k in ["hidden", "decline", "disturbed"]:
        a, b = w["hidden" if k == "hidden" else "disturbed"]
        t = rec[k]
        require(a <= t["start_s"] < t["end_s"] <= b, f"records.{k} 起止时间错误或越界")
        durations[k] = q(t["end_s"]) - q(t["start_s"])
    route = rec["route"]
    active = route["active_s"]
    require(set(active) == set(route["nodes"]), "records.route.active_s 生效节点与路径不一致")
    a, b = w["rebuild"]
    require(
        a <= route["start_s"] <= min(active.values()) <= max(active.values()) <= b,
        "records.route 生效时间越界或早于重构",
    )
    mon, ev, y, s, c = [rec[k] for k in ("monitor", "events", "decline", "stable", "recovery")]
    require(mon["detected"] <= mon["transmissions"], "records.monitor 检测次数超限")
    require(c["switched"] <= c["communications"], "records.recovery 恢复次数超限")
    needed = q(ev["attacks"]) - q(ev["defended"]) - q(ev["recovered"])
    require(needed > 0, "records.events 需重构次数非正，Pc2 无法计算")
    require(ev["rebuilt"] <= needed, "records.events.rebuilt 重构成功超过需求")
    return dict(
        Te=durations["hidden"],
        Ce=min(5, sum(map(q, rec["methods"]["scores"].values()))) / q(5),
        re=q(rec["hidden"]["payload_bits"]) / durations["hidden"],
        Pe=q(mon["detected"]) / q(mon["transmissions"]),
        PD=q(ev["defended"]) / q(ev["attacks"]),
        eta_d=(q(y["before_bps"]) - q(y["end_bps"])) / durations["decline"],
        TD=durations["disturbed"],
        rho=q(s["restored_bps"]) / q(s["initial_bps"]),
        Pc1=q(c["switched"]) / q(c["communications"]),
        Tcon=q(max(active.values())) - q(route["start_s"]),
        Pc2=q(ev["rebuilt"]) / needed,
    )


def evaluate(data):
    validate(data, INPUT)
    require(
        POLICY["approved"] is False and POLICY["id"] == data["policy"], "仅支持未批准的试算策略"
    )
    raw = raw_metrics(data)
    scores = {}
    metrics = {}
    for k, m in METRICS.items():
        x = raw[k] / q(POLICY["upper"][k])
        limited = max(0, min(1, x))
        scores[k] = limited if m["direction"] == "max" else 1 - limited
        metrics[k] = dict(
            value=float(raw[k]),
            unit=m["unit"],
            formula=m["formula"],
            record=m["record"],
            windows=SCOPE[k],
            refs=data["records"][m["record"]]["refs"],
            normalized=float(scores[k]),
            clipped=x != limited,
            review="structural_only",
        )
    runs = []
    seen = set()
    for item in data["runs"]:
        name = item["id"]
        require(name not in seen, f"runs.id 重复 {name}")
        seen.add(name)
        weights = item["weights"]
        for g, vector in weights.items():
            require(sum(map(q, vector.values())) == 1, f"runs.{name}.weights.{g} 权重和必须为 1")
        groups = {g: sum(scores[k] * q(weights[g][k]) for k in keys) for g, keys in KEYS.items()}
        flat = {
            k: q(weights["top"][g]) * q(weights[g][k]) for g, keys in KEYS.items() for k in keys
        }
        contrib = {k: x * scores[k] for k, x in flat.items()}
        final = sum(q(weights["top"][g]) * v for g, v in groups.items())
        require(sum(flat.values()) == 1 and sum(contrib.values()) == final, "两级与展开计算不一致")

        def export(d):
            return {k: float(v) for k, v in d.items()}

        runs.append(
            dict(
                **item,
                group_scores=export(groups),
                global_weights=export(flat),
                contributions=export(contrib),
                R=float(final),
            )
        )
    out = {
        **data,
        "runs": runs,
        "algorithm": VERSION,
        "input_sha256": fingerprint(data),
        "dictionary_sha256": fingerprint(METRICS),
        "policy_sha256": fingerprint(POLICY),
        "approved": False,
        "assumptions": POLICY["assumptions"],
        "metrics": metrics,
    }
    validate(out, OUTPUT)
    return out


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("input", type=Path)
    p.add_argument("-o", "--output", type=Path)
    args = p.parse_args()
    try:
        require(
            not args.output or args.input.resolve() != args.output.resolve(),
            "输入输出不能是同一文件",
        )
        result = json.dumps(
            evaluate(load(args.input)), ensure_ascii=False, indent=2, allow_nan=False
        )
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(result + "\n", encoding="utf-8", newline="\n")
        else:
            print(result)
    except (ValueError, OverflowError, OSError) as e:
        print(json.dumps(dict(status="review", reason=str(e)), ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
