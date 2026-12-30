"use strict";

const byId = id => document.getElementById(id);
const chat = byId("chat");
const kb = byId("kb");
const historyList = byId("history");
const question = byId("question");
const send = byId("send");
const clearHistory = byId("clear");
const scrollArea = byId("scroll");
let pending = false;

function switchMode(knowledge) {
  byId("normal").setAttribute("aria-pressed", String(!knowledge));
  byId("knowledge").setAttribute("aria-pressed", String(knowledge));
  // Keep the original chat document mounted, including its drafts, settings and scroll state.
  chat.hidden = knowledge;
  kb.hidden = !knowledge;
  if (knowledge) question.focus({preventScroll:true});
}

byId("normal").onclick = () => switchMode(false);
byId("knowledge").onclick = () => switchMode(true);

function add(parent, tag, text, className) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text) el.textContent = text;
  parent.append(el);
  return el;
}

function update() {
  send.disabled = pending || !question.value.trim();
  clearHistory.disabled = pending || !historyList.childElementCount;
  byId("length").textContent = question.value.length + " / 240";
  byId("intro").hidden = historyList.childElementCount > 0;
}

function render(target, result) {
  target.replaceChildren();
  if (result.status !== "draft") {
    add(target, "p", result.status === "review" ? "回答未通过证据校验，请换个问法。" : result.answer);
    return;
  }
  const cards = result.citations;
  const excerpts = result.excerpts;
  if (cards.some(c => c.id === "sample" || c.id === "trial")) {
    add(target, "div", "模拟数据或试算假设，待确认", "warning");
  }
  const body = add(target, "div");
  const sources = add(target, "div", "", "sources");
  add(sources, "div", "引用原文 · " + cards.length, "label");
  const panels = cards.map((card, i) => {
    const panel = add(sources, "details");
    const summary = add(panel, "summary");
    add(summary, "span", String(i+1), "number");
    add(summary, "strong", card.title);
    add(summary, "span", card.id === "sample" ? "程序复算" : card.source, "origin");
    const original = add(panel, "div", "", "original");
    const selected = new Set(excerpts.filter(x => x.id === card.id).map(x => x.text));
    const quote = add(original, "pre");
    // Render exact card text. Never evaluate Markdown, user input or model output as HTML.
    card.original.split("\n").forEach((line, j) => {
      if (j) quote.append("\n");
      if (selected.has(line)) add(quote, "mark", line);
      else quote.append(line);
    });
    if (card.documents.length) add(original, "div", card.documents.join("　"), "file");
    add(original, "div", card.file + "  ·  知识库 v" + result.kb_version +
      "  ·  " + result.kb_sha256.slice(0, 10), "file");
    return panel;
  });
  for (const part of excerpts) {
    const index = cards.findIndex(c => c.id === part.id);
    const p = add(body, "p");
    add(p, "strong", cards[index].title + "　");
    p.append(part.text + " ");
    const link = add(p, "button", String(index+1), "number");
    link.setAttribute("aria-label", "查看引用 " + (index+1));
    link.onclick = () => {
      panels[index].open = true;
      panels[index].scrollIntoView({block:"nearest"});
      panels[index].querySelector("summary").focus({preventScroll:true});
    };
  }
}

async function ask(text) {
  if (pending || !text) return;
  pending = true;
  const turn = add(historyList, "article");
  add(turn, "div", text, "user");
  const reply = add(turn, "section", "", "reply");
  add(reply, "div", "正在检索知识库并核对原文…", "progress");
  if (text === question.value.trim()) question.value = "";
  update();
  scrollArea.scrollTop = scrollArea.scrollHeight;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 135000);
  try {
    const response = await fetch("/zh/ask", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({question:text}), signal:controller.signal
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "本地服务暂不可用。");
    render(reply, result);
  } catch (error) {
    reply.replaceChildren();
    const message = error.name === "AbortError" ? "本次等待超时，请稍后重试。" :
      error instanceof TypeError || error instanceof SyntaxError ?
        "无法连接本地服务，请检查中文版启动窗口。" : error.message;
    add(reply, "p", message, "error");
    const retry = add(reply, "button", "重新填写", "retry");
    retry.onclick = () => {
      if (question.value.trim() && !confirm("用这条问题替换当前草稿？")) return;
      question.value = text;
      update();
      question.focus();
    };
  } finally {
    clearTimeout(timeout);
    pending = false;
    update();
    if (!kb.hidden) turn.scrollIntoView({block:"start"});
  }
}

question.oninput = update;
question.onkeydown = event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    byId("ask").requestSubmit();
  }
};
byId("ask").onsubmit = event => {
  event.preventDefault();
  ask(question.value.trim());
};
document.querySelectorAll(".examples button").forEach(button => {
  button.onclick = () => ask(button.lastChild.textContent.trim());
});
clearHistory.onclick = () => {
  if (pending || !confirm("清空本页的知识库问答记录？普通对话不受影响。")) return;
  historyList.replaceChildren();
  update();
  question.focus();
};
update();
