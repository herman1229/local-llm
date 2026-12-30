import base64
import io
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import zipfile
from resilience import library, ROOT
from resilience.dialogue import resolve, synthesize
from resilience.web import process, resources
from resilience.search import Index
from resilience.library import RequestError


def upload(data, name="test.md"):
    return dict(name=name, content=base64.b64encode(data).decode())


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        temp = patch.object(library, "DB", Path(folder.name) / "test.sqlite3")
        temp.start()
        self.addCleanup(temp.stop)
        resources.cache_clear()
        self.addCleanup(resources.cache_clear)
        self.id = dict(owner="0" * 32, chat="1" * 32)

    def test_history_isolation_and_reopen(self):
        body = dict(self.id, question="Pc1 的分母", after=0)
        with patch(
            "resilience.web.ask",
            return_value={"status": "draft", "citations": [{"original": "旧文本"}]},
        ):
            saved = process(body)
            with self.assertRaises(RequestError):
                process(body)
            process(dict(body, after=1, question="那分子呢"))

        def op(action, **kw):
            return process(dict(self.id, action=action, **kw))

        self.assertEqual(op("history")["items"][0], saved)
        self.assertEqual(len(op("history")["items"]), 2)
        self.assertFalse(process(dict(self.id, action="chats") | {"owner": "9" * 32})["items"])
        self.assertFalse(process(dict(self.id, action="history") | {"chat": "9" * 32})["items"])
        op("rename", title="测试会话")
        self.assertEqual(op("chats")["items"][0]["title"], "测试会话")
        op("delete")
        self.assertFalse(op("history")["items"])
        self.assertFalse(op("chats")["items"])

    def test_docx_text_and_table(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as file:
            file.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>正文</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>表格</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:document>',
            )
        doc = library.preview(upload(buf.getvalue(), "a.docx"))
        self.assertEqual(doc["chunks"][0]["text"], "正文\n表格")

    def test_pdf_page(self):
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

        pdf = PdfWriter()
        page = pdf.add_blank_page(420, 420)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 50 100 Td (resilience) Tj ET")
        page[NameObject("/Contents")] = stream
        buf = io.BytesIO()
        pdf.write(buf)
        doc = library.preview(upload(buf.getvalue(), "a.pdf"))
        self.assertEqual(doc["chunks"], [dict(page="第 1 页", text="resilience")])

    def test_reject_bad_files(self):
        for name, data in [
            ("../a.md", b"ok"),
            ("a.exe", b"ok"),
            ("a.pdf", b""),
            ("a.txt", b"\xff"),
            ("a.md", b"<|im_start|>"),
            ("a.docx", b"bad"),
            ("a.txt", b" "),
        ]:
            with self.subTest(name=name), self.assertRaises(RequestError):
                library.preview(upload(data, name))

    def test_staged_commit_hash_duplicates_and_rollback(self):
        body = upload(("资料\n" * 40).encode(), "a.txt")
        pre = process(dict(body, action="preview"))
        self.assertGreater(len(pre["chunks"]), 1)
        old = process(dict(action="catalog"))
        self.assertEqual(len(old["items"]), 23)
        apply = dict(body, action="import", preview_id=pre["preview_id"])
        with self.assertRaises(RequestError):
            process(dict(apply, preview_id="x"))
        with (
            patch("resilience.web.encoder", side_effect=RuntimeError("broken index")),
            self.assertRaises(RuntimeError),
        ):
            process(apply)
        self.assertEqual(process(dict(action="catalog")), old)
        with patch("resilience.web.encoder"), patch("resilience.web.Index"):
            process(apply)
        changed = process(dict(action="catalog"))
        self.assertNotEqual(changed["hash"], old["hash"])
        with self.assertRaises(RequestError):
            process(apply)
        with self.assertRaises(RequestError):
            process(dict(action="remove", id="fixed"))
        with patch("resilience.web.encoder"), patch("resilience.web.Index"):
            process(dict(action="remove", id=pre["id"]))
        self.assertEqual(process(dict(action="catalog")), old)


class ConversationTests(unittest.TestCase):
    def test_multi_turn_recent_pair_and_switch(self):
        h = []

        def ask(q):
            tr = resolve(q, h[-4:])
            h.append(
                dict(
                    num=len(h) + 1,
                    question=q,
                    result=dict(trace=tr, status="clarify" if "clarify" in tr else "draft"),
                )
            )
            return tr

        self.assertEqual(ask("Pc2 和 Pc1 的分母？")["topics"], ["Pc2", "Pc1"])
        self.assertEqual(ask("后者的分母？")["topics"], ["Pc1"])
        self.assertEqual(ask("那它的分子呢")["topics"], ["Pc1"])
        self.assertEqual(ask("前者呢？")["topics"], ["Pc2"])
        self.assertIsNone(ask("案例六需要重复几次？")["parent"])
        self.assertEqual(ask("那计时从哪里开始")["topics"], ["案例六"])
        self.assertIn("clarify", ask("后者呢？"))
        self.assertIsNone(ask("网络通信费用多少")["parent"])

    def test_clarify_and_ellipsis(self):
        h = [
            dict(
                num=1,
                question="Pc1 和 Pc2",
                result=dict(status="draft", trace=dict(topics=["Pc1", "Pc2"])),
            )
        ]
        tr = resolve("它的分母是什么？", h)
        self.assertIn("clarify", tr)
        h.append(dict(num=2, question="它的分母是什么？", result=dict(status="clarify", trace=tr)))
        self.assertIn("分母", resolve("Pc2", h)["query"])
        h[-1] = dict(
            num=2,
            question="Pc1 的分母是什么",
            result=dict(status="draft", trace=dict(topics=["Pc1"])),
        )
        self.assertIn("分母", resolve("那 Pc2 呢？", h)["query"])
        self.assertIsNone(resolve("PD 的定义是什么", h)["parent"])

    def test_synthesis_rejects_bad_references_and_numbers(self):
        data = dict(
            sources=["Pc2"],
            hits=[dict(id="Pc2", text="# Pc2")],
            excerpts=[dict(id="Pc2", text="分母为需重构事件总数")],
        )

        def run(raw):
            return synthesize("分母", dict(parent=None, query="Pc2 分母"), data, [], lambda _: raw)

        for raw in [
            '{"analysis":"阈值为 0.95","refs":["1"]}',
            '{"analysis":"Pc1","refs":["1"]}',
            '{"analysis":"正确","refs":["2"]}',
            "not json",
        ]:
            self.assertIsNone(run(raw))
        self.assertTrue(run('{"analysis":"Pc2 按事件计数","refs":["1"]}'))
