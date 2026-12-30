"""Small fixed development set. Score all expected cards per question."""

import json
import argparse
import base64
from .library import cards, preview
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
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--project-docs", action="store_true", help="只在内存加入本地技术原件，比较扩库后的混合检索"
    )
    args = parser.parse_args()
    extra = {}
    if args.project_docs:
        docs = {}
        for path in sorted((ROOT / "项目相关技术文档").glob("*.docx")):
            if path.name.startswith("~$"):
                continue
            doc = preview(
                dict(name=path.name, content=base64.b64encode(path.read_bytes()).decode())
            )
            print(path.name, len(doc["chunks"]))
            docs[doc["id"]] = doc
        if not docs:
            parser.error("未找到技术原件")
        extra = cards(docs)
    results = []
    for mode in ("hybrid",) if extra else ("bm25", "dense", "hybrid"):
        index = Index(mode, extra=extra)
        for dataset in ("retrieval", "holdout"):
            cases = load(ROOT / f"examples/{dataset}.json")
            r = dict(dataset=dataset, **benchmark(index, cases))
            results.append(r)
            print(json.dumps({k: v for k, v in r.items() if k != "details"}))
    path = ROOT / ("results/project-retrieval.json" if extra else "results/retrieval-report.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
