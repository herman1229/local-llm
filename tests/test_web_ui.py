"""Optional end-to-end test with an isolated Chrome profile and the local GGUF."""

import os
import tempfile
from pathlib import Path
from resilience.web import resources
import unittest
from unittest.mock import patch

import chat_zh
from resilience import ROOT


@unittest.skipUnless(os.getenv("RUN_WEB") == "1", "设置 RUN_WEB=1 启用 Chrome + 本地模型")
class BrowserTest(unittest.TestCase):
    def test_switch_and_citations(self):
        from playwright.sync_api import sync_playwright, expect

        def browser_session(_):
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=os.getenv("WEB_BROWSER", "chrome"))
                try:
                    page = browser.new_page(viewport={"width": 1240, "height": 790})
                    page.set_default_timeout(15000)
                    failures = []
                    page.on("pageerror", lambda e: failures.append(str(e)))
                    out = ROOT / "results/web"
                    out.mkdir(parents=True, exist_ok=True)
                    page.goto(chat_zh.local)
                    frame = page.frame_locator("#chat")
                    editor = frame.locator("[contenteditable=true]").first
                    expect(editor).to_be_visible(timeout=20000)
                    editor.fill("只回复四个字：测试通过")
                    with page.expect_response(
                        lambda r: "/chat/completions" in r.url, timeout=30000
                    ) as response:
                        editor.press("Enter")
                    self.assertTrue(response.value.ok)
                    response.value.finished()
                    expect(frame.get_by_role("button", name="重新生成").first).to_be_visible()
                    expect(frame.locator("body")).to_contain_text("测试通过", timeout=20000)
                    editor.fill("这是普通对话草稿")
                    page.screenshot(path=out / "normal.png")
                    page.locator("#knowledge").click()
                    page.screenshot(path=out / "start.png")
                    with page.expect_response("**/zh/ask", timeout=45000) as answer:
                        page.locator(".examples button").first.click()
                        page.locator("#normal").click()
                        expect(editor).to_contain_text("这是普通对话草稿")
                    payload = answer.value.json()["result"]
                    self.assertTrue(payload["analysis"])
                    page.locator("#knowledge").click()
                    self.assertEqual(payload.get("status"), "draft", payload)
                    self.assertTrue({"Pc1", "Pc2"} <= {c["id"] for c in payload["citations"]})
                    page.set_viewport_size({"width": 1240, "height": 1000})
                    for i, c in enumerate(payload["citations"]):
                        page.get_by_role("button", name=f"查看引用 {i+1}").first.click()
                        panel = page.locator(".sources details").nth(i)
                        quote = panel.locator("pre")
                        expect(quote).to_be_visible()
                        self.assertEqual(
                            quote.text_content(), (ROOT / c["file"]).read_text("utf-8").strip()
                        )
                        self.assertTrue(panel.locator("mark").count())
                        if i == 0:
                            page.screenshot(path=out / "answer.png")
                    page.screenshot(path=out / "citations.png")
                    question = page.locator("#question")
                    question.fill("知识库草稿")
                    page.locator("#normal").click()
                    expect(editor).to_contain_text("这是普通对话草稿")
                    expect(frame.locator("body")).to_contain_text("测试通过")
                    page.locator("#knowledge").click()
                    expect(question).to_have_value("知识库草稿")
                    expect(page.locator(".sources details").first.locator("pre")).to_be_visible()
                    question.fill("案例六需要重复几次？")
                    question.press("Enter")
                    expect(page.locator("article").last).to_contain_text("3 次", timeout=30000)
                    question.fill("样例第三轮综合分是多少？")
                    question.press("Enter")
                    expect(page.locator("article").last).to_contain_text("0.6995", timeout=30000)
                    expect(page.locator("article").last).to_contain_text("待确认")
                    question.fill("网络通信费用多少")
                    page.locator("#send").click()
                    expect(page.locator("article").last).to_contain_text("资料不足")
                    expect(page.locator("article").last.locator(".sources details")).to_have_count(
                        0
                    )
                    page.set_viewport_size({"width": 390, "height": 820})
                    self.assertTrue(
                        page.evaluate(
                            "document.querySelector('#scroll').scrollWidth<=document.querySelector('#scroll').clientWidth"
                        )
                    )
                    page.screenshot(path=out / "mobile.png")
                    page.once("dialog", lambda d: d.accept())
                    page.locator("#clear").click()
                    expect(page.locator("article")).to_have_count(0)
                    page.screenshot(path=out / "mobile-start.png")
                    question.fill("<img src=x onerror=alert(1)>")
                    page.route(
                        "**/zh/ask", lambda r: r.fulfill(status=503, json={"error": "演示服务暂停"})
                    )
                    page.locator("#send").click()
                    expect(page.locator(".error")).to_have_text("演示服务暂停")
                    expect(page.locator(".user img")).to_have_count(0)
                    page.locator(".retry").click()
                    expect(question).to_have_value("<img src=x onerror=alert(1)>")
                    page.locator("#normal").click()
                    expect(editor).to_contain_text("这是普通对话草稿")
                    page.unroute("**/zh/ask")
                    page.set_viewport_size({"width": 1300, "height": 900})
                    page.locator("#knowledge").click()

                    def submit(text):
                        question.fill(text)
                        with page.expect_response("**/zh/ask", timeout=45000) as resp:
                            question.press("Enter")
                        data = resp.value.json()
                        self.assertIn("result", data)
                        return data["result"]

                    submit("Pc1 和 Pc2 的分母有什么区别？")
                    page.reload()
                    expect(page.locator(".sources")).to_have_count(1)
                    follow = submit("后者的分母是什么？")
                    self.assertEqual(follow["trace"]["parent"], 1)
                    self.assertIn("Pc2", follow["trace"]["query"])
                    self.assertIn("需重构", follow["answer"])
                    page.locator(".audit summary").last.click()
                    page.screenshot(path=out / "follow-up.png")
                    page.locator("#manage").click()
                    expect(page.locator("#stats")).to_contain_text("23 条")
                    page.locator("#upload").set_input_files(
                        dict(
                            name="观察记录.md",
                            mimeType="text/markdown",
                            buffer="紫杉项目的验收会议安排在松涛厅，负责人为林老师。".encode(),
                        )
                    )
                    expect(page.locator("#preview")).to_contain_text("尚未入库")
                    page.screenshot(path=out / "preview.png")
                    page.get_by_text("确认入库", exact=True).click()
                    expect(page.locator("#feedback")).to_contain_text("已加入", timeout=30000)
                    page.screenshot(path=out / "library.png")
                    page.locator("#knowledge").click()
                    page.locator("#new").click()
                    imported = submit("紫杉项目的验收会议在哪里？")
                    self.assertIn("松涛厅", imported["answer"])
                    self.assertTrue(imported["analysis"])
                    self.assertTrue(any(c["file"] == "观察记录.md" for c in imported["citations"]))
                    page.locator("#manage").click()
                    page.once("dialog", lambda d: d.accept())
                    page.locator(".remove").click()
                    expect(page.locator("#feedback")).to_contain_text("已移除", timeout=30000)
                    page.locator("#knowledge").click()
                    page.reload()
                    expect(page.locator(".recent")).to_have_count(2)
                    page.locator(".sources summary").first.click()
                    expect(page.locator("pre").first).to_contain_text("松涛厅")
                    after = submit("紫杉项目的验收会议在哪里？")
                    self.assertNotIn("松涛厅", after["answer"])
                    page.locator(".recent .open").last.click()
                    expect(page.locator("article")).to_have_count(2)
                    self.assertFalse(failures, failures)
                except Exception:
                    page.screenshot(path=out / "failure.png")
                    print(failures)
                    raise
                finally:
                    browser.close()

        with (
            tempfile.TemporaryDirectory() as folder,
            patch("resilience.library.DB", Path(folder) / "test.db"),
            patch("webbrowser.open"),
            patch("builtins.input", browser_session),
        ):
            resources.cache_clear()
            try:
                with patch.object(chat_zh, "local", chat_zh.local):
                    chat_zh.main(port=0)
            finally:
                resources.cache_clear()
