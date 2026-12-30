"""Browser RAG and local library. Share the existing 18090 model."""

from functools import lru_cache
import http.client
import json
import re
from . import ROOT
from .evaluate import load
from .rag import snapshot
from .dialogue import respond
from .search import Index, Encoder
from . import library


@lru_cache(maxsize=1)
def encoder():
    return Encoder()


@lru_cache(maxsize=1)
def resources():
    with library.database() as db:
        extra = library.cards(library.uploads(db))
    return Index(extra=extra, encoder=encoder()), snapshot(load(ROOT / "examples/case2.input.json"))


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
                file=(
                    "examples/case2.input.json"
                    if key == "sample"
                    else (title[2:] if key.startswith("user_") else f"knowledge/{key}.md")
                ),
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


def ask(question, recent=()):
    index, sample = resources()
    return respond(index, sample, question, recent, generate, present)


def process(body):
    if "action" not in body and "chat" not in body:
        return ask(body["question"].strip())
    action = body.get("action", "ask")
    if action == "preview":
        return library.preview(body)
    with library.database() as db:
        if action == "ask":
            return library.converse(db, body, ask)
        if action in ("import", "remove"):
            result = library.modify(db, body, lambda extra: Index(extra=extra, encoder=encoder()))
            resources.cache_clear()
            return result
        if action == "catalog":
            docs = library.uploads(db)
            index = Index("bm25", extra=library.cards(docs))
            items = [
                dict(
                    id=key,
                    title=card.splitlines()[0][2:],
                    text=card,
                    source=card.splitlines()[1][3:],
                )
                for key, card in {"fixed": index.fixed, **index.cards}.items()
            ]
            return dict(items=items, hash=index.hash)
        return library.chats(db, body)
