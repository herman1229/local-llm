"""Local, user-confirmed document imports and immutable evidence snapshots."""

import base64
from contextlib import closing, contextmanager
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import time
import zipfile

from . import ROOT
from .evaluate import fingerprint

DB = ROOT / "local_data/knowledge.sqlite3"
MAX_BYTES = 5 * 1024 * 1024
MAX_PARTS = 400


class RequestError(Exception):
    """Message safe for the local browser."""


@contextmanager
def database():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(
            """
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS chats (
            owner TEXT, id TEXT, title TEXT, updated INTEGER, PRIMARY KEY(owner,id));
        CREATE TABLE IF NOT EXISTS turns (
            owner TEXT, chat TEXT, num INTEGER, data TEXT NOT NULL, PRIMARY KEY(owner,chat,num));
        """
        )
        with db:
            yield db


def token(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{32}", value):
        raise RequestError("会话编号无效，请刷新页面。")
    return value


def history(db, owner, chat, limit=None):
    sql = "SELECT data FROM turns WHERE owner=? AND chat=? ORDER BY num DESC LIMIT ?"
    return list(reversed([json.loads(r[0]) for r in db.execute(sql, (owner, chat, limit or -1))]))


def chats(db, body):
    owner = token(body.get("owner"))
    action = body["action"]
    if action == "chats":
        rows = db.execute(
            "SELECT id,title,updated FROM chats WHERE owner=? ORDER BY updated DESC", (owner,)
        )
        return dict(items=[dict(row) for row in rows])
    chat = token(body.get("chat"))
    if action == "history":
        return dict(items=history(db, owner, chat))
    if action == "delete":
        db.execute("DELETE FROM turns WHERE owner=? AND chat=?", (owner, chat))
        db.execute("DELETE FROM chats WHERE owner=? AND id=?", (owner, chat))
    elif action == "rename":
        title = body.get("title")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 60:
            raise RequestError("会话名需为 1 至 60 字。")
        db.execute("UPDATE chats SET title=? WHERE owner=? AND id=?", (title.strip(), owner, chat))
    else:
        raise RequestError("未知操作。")
    return dict(ok=True)


def converse(db, body, respond):
    owner, chat = token(body.get("owner")), token(body.get("chat"))
    recent = history(db, owner, chat, 4)
    count = recent[-1]["num"] if recent else 0
    if type(body.get("after")) is not int or body["after"] != count:
        raise RequestError("会话已变化，请刷新并核对最新记录。")
    question = body["question"].strip()
    result = respond(question, recent)
    now = time.time_ns() // 1_000_000
    turn = dict(num=count + 1, question=question, result=result, time=now)
    db.execute(
        """INSERT INTO chats VALUES(?,?,?,?) ON CONFLICT(owner,id)
                DO UPDATE SET updated=excluded.updated""",
        (owner, chat, question[:32], now),
    )
    db.execute(
        "INSERT INTO turns VALUES(?,?,?,?)",
        (owner, chat, count + 1, json.dumps(turn, ensure_ascii=False)),
    )
    return turn


def read_docx(raw):
    from defusedxml.ElementTree import fromstring

    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > 12 * 1024 * 1024:
            raise RequestError("Word 正文过大，请拆分。")
        root = fromstring(z.read(info))
    word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    return "\n".join(
        "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
        for p in root.iter(word + "p")
    )


def extract(raw, ext):
    if ext in {".md", ".txt"}:
        return [("", raw.decode("utf-8-sig"))]
    if ext == ".docx":
        return [("", read_docx(raw))]
    if ext == ".pdf":
        from pypdf import PdfReader

        pdf = PdfReader(io.BytesIO(raw))
        if pdf.is_encrypted or len(pdf.pages) > 80:
            raise RequestError("请使用未加密、最多 80 页的文字 PDF。")
        return [(f"第 {i} 页", page.extract_text() or "") for i, page in enumerate(pdf.pages, 1)]
    raise RequestError("仅支持 UTF-8 的 MD、TXT、DOCX 和文字 PDF。")


def split(text):
    # Keep paragraphs together where possible. Preserve a stable, previewable boundary.
    buf = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        for start in range(0, len(line), 220):
            part = line[start : start + 220]
            if buf and (
                len(buf) + len(part) >= 260 or buf.count("\n") >= 6 or line.startswith("#")
            ):
                yield buf
                buf = ""
            buf = (buf + "\n" + part).strip()
    if buf:
        yield buf


def preview(body):
    name = body.get("name")
    if (
        not isinstance(name, str)
        or not 1 <= len(name) <= 96
        or name != name.strip()
        or re.search(r'[\\/:*?"<>|\x00-\x1f]', name)
    ):
        raise RequestError("文件名无效，请使用简短的文件名。")
    try:
        raw = base64.b64decode(body.get("content", ""), validate=True)
        if not 0 < len(raw) <= MAX_BYTES:
            raise RequestError("文件为空或大于 5 MB。")
        pages = extract(raw, Path(name).suffix.lower())
    except (ImportError, RequestError):
        raise
    except Exception as error:
        raise RequestError("无法解析文件，请核对格式、编码和文件完整性。") from error
    chunks = []
    for page, text in pages:
        if "<|" in text or "\x00" in text:
            raise RequestError("正文含模型控制符或二进制数据，请清理后再上传。")
        for piece in split(text):
            chunks.append(dict(page=page, text=piece))
            if len(chunks) > MAX_PARTS:
                raise RequestError("分段过多，请精简文件或拆分。")
    if not chunks:
        raise RequestError("未提取到文字。扫描件请先做文字识别。")
    doc = dict(id=hashlib.sha256(raw).hexdigest(), name=name, chunks=chunks, size=len(raw))
    doc["preview_id"] = fingerprint(doc)
    return doc


def uploads(db):
    return {r[0]: json.loads(r[1]) for r in db.execute("SELECT id,data FROM documents ORDER BY id")}


def cards(docs):
    result = {}
    for digest, doc in docs.items():
        for i, piece in enumerate(doc["chunks"], 1):
            number = f"片段 {i}/{len(doc['chunks'])}"
            key = f"user_{digest}_{i}"
            source = " · ".join(filter(None, ["上传资料", piece["page"], number]))
            result[key] = f"# {doc['name']}\n来源：{source}\n{piece['text']}"
    return result


def modify(db, body, validate):
    docs = uploads(db)
    if body["action"] == "import":
        doc = preview(body)
        if body.get("preview_id") != doc["preview_id"]:
            raise RequestError("文件内容已变化，请重新预览并确认。")
        if doc["id"] in docs:
            raise RequestError("相同文件已经入库。")
        if any(d["name"].casefold() == doc["name"].casefold() for d in docs.values()):
            raise RequestError("已有同名文件，请先更名或移除旧版本。")
        docs[doc["id"]] = doc
        if sum(len(d["chunks"]) for d in docs.values()) > MAX_PARTS:
            raise RequestError("超出 400 个上传片段的本机容量，请先整理资料。")
        db.execute(
            "INSERT INTO documents VALUES(?,?,?)",
            (doc["id"], doc["name"], json.dumps(doc, ensure_ascii=False)),
        )
    else:
        key = body.get("id")
        if not isinstance(key, str) or key not in docs:
            raise RequestError("仅能移除已上传的资料。")
        db.execute("DELETE FROM documents WHERE id=?", (key,))
    # The transaction rolls back if any chunk fails vectorization.
    validate(cards(uploads(db)))
    return dict(ok=True)
