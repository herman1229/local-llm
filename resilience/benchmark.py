"""Small fixed development set. Score all expected cards per question."""

import json
from . import ROOT
from .evaluate import load
from .search import Index


def benchmark(index, cases):
    details = []
    top1 = hit = reject = positive = 0
    for query, *expected in cases:
        r = index.search(query)
        ids = [h["id"] for h in r["hits"]]
        ok = set(expected) <= set(ids) if expected else not ids
        details.append(
            dict(
                query=query,
                expected=expected,
                ids=ids,
                ok=ok,
                cos=r["best_cos"],
                bm25=r["best_bm25"],
            )
        )
        if expected:
            positive += 1
            top1 += bool(ids and ids[0] in expected)
            hit += ok
        else:
            reject += ok
    return dict(
        mode=index.mode,
        kb=index.hash,
        positive=positive,
        top1=top1,
        all_at_3=hit,
        negative=len(cases) - positive,
        rejected=reject,
        details=details,
    )


if __name__ == "__main__":
    results = []
    for mode in ("bm25", "dense", "hybrid"):
        index = Index(mode)
        for dataset in ("retrieval", "holdout"):
            cases = load(ROOT / f"examples/{dataset}.json")
            r = dict(dataset=dataset, **benchmark(index, cases))
            results.append(r)
            print(json.dumps({k: v for k, v in r.items() if k != "details"}))
    path = ROOT / "results/retrieval-report.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
