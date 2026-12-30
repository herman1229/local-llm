"""Build the public Draft 2020-12 contracts and one Markdown card per metric."""

import json
from . import ROOT

BASE = ROOT / "contracts"
METRICS = json.loads((BASE / "metrics.json").read_text("utf-8"))
POLICY = json.loads((BASE / "trial-v1.json").read_text("utf-8"))
GROUPS = {"E": "隐蔽性", "D": "抗扰性", "C": "自愈性"}
KEYS = {g: [k for k, m in METRICS.items() if m["group"] == g] for g in GROUPS}
WINDOWS = {
    "hidden": "隐蔽模式段",
    "disturbed": "受扰段",
    "recovery": "恢复段",
    "rebuild": "退出重构段",
}
SCOPE = dict(
    Te=["hidden"],
    Ce=["hidden"],
    re=["hidden"],
    Pe=["hidden"],
    PD=["disturbed"],
    eta_d=["disturbed"],
    TD=["disturbed"],
    rho=["recovery"],
    Pc1=["recovery"],
    Tcon=["rebuild"],
    Pc2=["disturbed", "recovery", "rebuild"],
)


def obj(**fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def array(items, **opts):
    return dict(type="array", items=items, minItems=1, **opts)


def const(x):
    return {"const": x}


text = dict(type="string", pattern=r"\S", maxLength=300)
number = dict(type="number")
positive = dict(type="number", exclusiveMinimum=0)
value = dict(type="number", minimum=0)
count = dict(type="integer", minimum=0)
total = dict(type="integer", minimum=1)
ratio = dict(type="number", minimum=0, maximum=1)
names = array(text, uniqueItems=True)
timing = dict(start_s=value, end_s=value)
fields = {
    "hidden": dict(**timing, payload_bits=count),
    "methods": dict(scores=dict(type="object", propertyNames=text, additionalProperties=ratio)),
    "monitor": dict(detected=count, transmissions=total),
    "events": dict(attacks=total, defended=count, recovered=count, rebuilt=count),
    "decline": dict(**timing, before_bps=value, end_bps=value),
    "disturbed": timing,
    "stable": dict(initial_bps=positive, restored_bps=value),
    "recovery": dict(communications=total, switched=count),
    "route": dict(
        start_s=value,
        nodes=names,
        active_s=dict(
            type="object", minProperties=1, propertyNames=text, additionalProperties=value
        ),
    ),
}
weights = obj(**{g: obj(**{k: ratio for k in keys}) for g, keys in {**KEYS, "top": GROUPS}.items()})
run = dict(id=text, request=text, review=const("simulation_only"), weights=weights)
header = dict(
    schema_version=const("1.0"),
    case_id=text,
    data_kind=const("synthetic"),
    policy=const("trial-v1"),
    flow=text,
    clock=text,
    trajectory=text,
    windows=obj(**{w: dict(type="array", items=value, minItems=2, maxItems=2) for w in WINDOWS}),
)
records = obj(**{k: obj(refs=names, **v) for k, v in fields.items()})


def schema(title, **fields):
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": title,
        **obj(**fields),
    }


INPUT = schema("韧性评估输入 v1 · 模拟", **header, records=records, runs=array(obj(**run)))
digest = dict(type="string", pattern="^[0-9a-f]{64}$")
OUTPUT = schema(
    "韧性评估输出 v1 · 模拟",
    **header,
    records=records,
    algorithm=text,
    input_sha256=digest,
    policy_sha256=digest,
    dictionary_sha256=digest,
    assumptions=names,
    approved=const(False),
    metrics=obj(
        **{
            k: obj(
                value=number,
                unit=const(m["unit"]),
                formula=const(m["formula"]),
                record=const(m["record"]),
                windows=const(SCOPE[k]),
                refs=names,
                normalized=ratio,
                clipped=dict(type="boolean"),
                review=const("structural_only"),
            )
            for k, m in METRICS.items()
        }
    ),
    runs=array(
        obj(
            **run,
            group_scores=obj(**{g: ratio for g in GROUPS}),
            global_weights=obj(**{k: ratio for k in METRICS}),
            contributions=obj(**{k: ratio for k in METRICS}),
            R=ratio,
        )
    ),
)


def artifacts():
    for label, spec in [("input", INPUT), ("output", OUTPUT)]:
        yield BASE / f"{label}.schema.json", json.dumps(spec, ensure_ascii=False, indent=2)
    rows = [
        "# 11 项指标数据字典 · v1",
        "",
        "点击指标查看定义卡。字段相对 records 下对应记录，所有记录另含 refs 源编号。1 表示无量纲，↑ 越大越好，↓ 越小越好。详见[输入口径和手算](../docs/evaluation.md)及[待确认表](../docs/assumptions.md)。",
        "",
        "|代码|指标|组|方向|单位|窗口|输入记录|计算式|",
        "|---|---|---|---|---|---|---|---|",
    ]
    for k, m in METRICS.items():
        g = GROUPS[m["group"]]
        d = "↑" if m["direction"] == "max" else "↓"
        win = "、".join(WINDOWS[w] for w in SCOPE[k])
        r = m["record"]
        title = m["name"]
        rows.append(
            f'|{k}|[{title}](../knowledge/{k}.md)|{g}|{d}|{m["unit"]}|{win}|{r}|{m["formula"]}|'
        )
        label = k if k == m["symbol"] else f"{m['symbol']} / {k}"
        card = f"""# {title}（{label}）
来源：{m['source']}
{g}，{win}，单位 {m['unit']}，{'越大越好' if d=='↑' else '越小越好'}。
输入 records.{r}，字段 {', '.join(fields[r])}。
计算式为 {m['formula']}。
{m['note']}"""
        yield ROOT / f"knowledge/{k}.md", card
    yield BASE / "README.md", "\n".join(rows)
    caps = POLICY["upper"]
    if (
        set(caps) != set(METRICS)
        or caps["Te"] != caps["TD"]
        or any(caps[k] != 1 for k in ("Ce", "Pe", "PD", "rho", "Pc1", "Pc2"))
    ):
        raise ValueError("上下界结构已变化，请重新审核试算卡片")
    yield ROOT / "knowledge/trial.md", f"""# 【待确认】试算参数与零分母处理
来源：项目假设 H01–H07，非正式技术指标
未批准的 {POLICY['id']} 暂以 0 为下界。Te 和 TD 上界 {caps['Te']} s，re 上界 {caps['re']} bit/s，ηd 上界 {caps['eta_d']} bit/s²，Tcon 上界 {caps['Tcon']} s，其他为 1。
原值除以上界后截断至 [0,1]，越小越好的指标再用 1 减。保留原始值。分母为零、缺项或不合法时整批暂停复核。
上述归一化阈值是模拟假设。手段评分、稳定判据、异常策略和反馈权重均待确认。"""


if __name__ == "__main__":
    for path, content in artifacts():
        path.parent.mkdir(exist_ok=True)
        path.write_text(content + "\n", encoding="utf-8", newline="\n")
