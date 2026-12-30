"""Read-only adapter for the Chinese web UI. Share the existing 18090 model."""

from functools import lru_cache
import http.client
import json
import re
from . import ROOT
from .evaluate import load
from .rag import answer, prepare, snapshot
from .search import Index


@lru_cache(maxsize=1)
def resources():
    return Index(), snapshot(load(ROOT / "examples/case2.input.json"))


@lru_cache(maxsize=1)
def document_names():
    manifest = (ROOT / "knowledge/README.md").read_text("utf-8")
    return dict(re.findall(r"^\|([A-D])\|([^|]+)\|", manifest, re.MULTILINE))


def generate(payload):
    conn = http.client.HTTPConnection("127.0.0.1", 18090, timeout=120)
    try:
        conn.request(
            "POST",
            "/completion",
            json.dumps(payload, ensure_ascii=False).encode(),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("模型服务暂不可用")
        data = json.load(response)
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("content"), str)
            or data.get("truncated")
        ):
            raise RuntimeError("模型返回不完整")
        return data["content"]
    finally:
        conn.close()


def present(result):
    # Never return unused retrieval candidates as if they supported the answer.
    cards = {hit["id"]: hit["text"] for hit in result["hits"]}
    cards["fixed"] = result["fixed"]
    citations = []
    for key in result["sources"]:
        text = cards[key]
        title, source, *_ = text.splitlines()
        source = source.removeprefix("来源：")
        documents = [
            code + "《" + name + "》"
            for code, name in document_names().items()
            if re.search(r"(?:^|；)" + code + r"(?=\s|\()", source)
        ]
        citations.append(
            dict(
                id=key,
                title=title.removeprefix("# "),
                source=source,
                documents=documents,
                file="examples/case2.input.json" if key == "sample" else f"knowledge/{key}.md",
                original=text,
            )
        )
    return dict(
        status=result["status"],
        answer=result["answer"],
        excerpts=result.get("excerpts", []),
        citations=citations,
        kb_sha256=result["kb_sha256"],
        kb_version=result["version"],
    )


def ask(question):
    index, sample = resources()
    return present(answer(prepare(index, question, sample), generate))
