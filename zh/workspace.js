"use strict";

const uid = () => crypto.randomUUID().replaceAll("-", "");
const owner = localStorage.getItem("rag.owner") || uid();
localStorage.setItem("rag.owner", owner);
let active = localStorage.getItem("rag.active") || uid();
let count = 0, initialized = false, loading = false;
let entries = [], selectedId = "", draftUpload = null, processing = false;

async function api(action, data = {}) {
  const response = await fetch("/zh/workspace", {
    method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify({action,owner,...data})
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "操作未完成");
  return result;
}

function notify(id, text = "") {
  byId(id).hidden = !text;
  byId(id).textContent = text;
}
function showError(e) { notify("notice", e.message || "会话加载失败，请刷新。"); }

function selectChat(id) {
  active = id;
  localStorage.setItem("rag.active", id);
  byId("sessions").classList.remove("shown");
  for (const row of byId("recents").children) row.classList.toggle("current", row.dataset.id === id);
}

async function loadTurns(id) {
  const {items} = await api("history",{chat:id});
  selectChat(id);
  historyList.replaceChildren();
  count = items.length;
  question.value = "";
  for (const turn of items) {
    const article = add(historyList,"article");
    add(article,"div",turn.question,"user");
    render(add(article,"section","","reply"),turn.result);
  }
  update();
  scrollArea.scrollTop = scrollArea.scrollHeight;
}

async function guarded(task) {
  if (pending || loading) return;
  loading = true;
  notify("notice");
  update();
  try { await task(); }
  catch (error) { showError(error); }
  finally { loading = false; update(); }
}

async function refreshList() {
  const {items} = await api("chats");
  const pane = byId("recents");
  pane.replaceChildren();
  if (!items.length) add(pane,"p","还没有历史会话","label");
  for (const item of items) {
    const row = add(pane,"div","","recent");
    row.dataset.id = item.id;
    row.classList.toggle("current",item.id === active);
    const open = add(row,"button","","open");
    add(open,"span",item.title);
    add(open,"time",new Date(item.updated).toLocaleString("zh-CN",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"}));
    open.title = item.title;
    open.onclick = () => guarded(() => loadTurns(item.id));
    const edit = add(row,"button","✎","edit");
    edit.setAttribute("aria-label","重命名 " + item.title);
    edit.onclick = () => guarded(async () => {
      const title=prompt("会话名称",item.title);
      if (!title?.trim()) return;
      await api("rename",{chat:item.id,title});
      await refreshList();
    });
  }
}
async function restore() {
  await guarded(async () => {
    await refreshList();
    await loadTurns(active);
    initialized=true;
  });
}
function fresh() {
  selectChat(uid());
  historyList.replaceChildren();
  question.value="";
  count=0;
  update();
  question.focus();
}
byId("new").onclick = byId("another").onclick = () => guarded(fresh);
byId("toggle").onclick = () => byId("sessions").classList.toggle("shown");
clearHistory.onclick = () => guarded(async () => {
  if (!confirm("永久删除本会话和所有引用快照？其他会话和知识库不受影响。")) return;
  await api("delete",{chat:active});
  fresh();
  await refreshList();
});

const preview = byId("preview");
function drawList() {
  const q=byId("filter").value.trim().toLowerCase();
  const list=byId("catalog");
  list.replaceChildren();
  const matches=entries.filter(c=>c.text.toLowerCase().includes(q));
  for (const [group,label] of [["uploaded","上传资料"],["fixed","固定规则"],["base","内置知识"]]) {
    const rows=matches.filter(c=>(c.id.startsWith("user_")?"uploaded":c.id==="fixed"?"fixed":"base")===group);
    if (!rows.length) continue;
    add(list,"div",label+" · "+rows.length,"rail-title");
    for (const item of rows) {
      const b=add(list,"button","","item");
      b.classList.toggle("current",item.id===selectedId);
      add(b,"span",item.title);
      add(b,"small",item.source);
      b.onclick=()=>{
        if (processing || (draftUpload && !confirm("放弃本次上传预览？"))) return;
        draftUpload=null;
        showEntry(item);
      };
    }
  }
  if (!matches.length) add(list,"p","未找到匹配内容","label");
}
function showEntry(item) {
  selectedId=item.id;
  drawList();
  preview.replaceChildren();
  const uploaded=item.id.startsWith("user_");
  add(preview,"div",uploaded?"本机上传 · 已入库":"内置内容 · 只读","label");
  add(preview,"h2",item.title);
  add(preview,"p",item.source,"label");
  add(preview,"pre",item.text,"card-text");
  if (uploaded) {
    const id=item.id.split("_")[1];
    add(preview,"p","文件 SHA-256　"+id,"file");
    const remove=add(preview,"button","移除整份资料","remove");
    remove.onclick=async()=>{
      if (processing || !confirm("移除这份文件的所有片段？历史回答仍保留当时引用的快照。")) return;
      await manage(async()=>{
        await api("remove",{id});
        await catalog();
        notify("feedback","资料已移除，之后的检索使用更新后的知识库。");
      });
    };
  }
  preview.scrollTop=0;
}
byId("filter").oninput=drawList;
async function catalog() {
  const data=await api("catalog");
  entries=data.items;
  const uploads=new Set(entries.filter(c=>c.id.startsWith("user_")).map(c=>c.id.split("_")[1]));
  byId("stats").textContent=entries.length+" 条内容　·　上传 "+uploads.size+" 份文件　·　版本指纹 "+data.hash.slice(0,10);
  showEntry(entries.find(c=>c.id===selectedId)||entries[0]);
}
async function manage(fn) {
  if (processing) return;
  processing=true;
  byId("choose").disabled=true;
  notify("feedback","正在处理，请稍候…");
  try { await fn(); }
  catch(error) { notify("feedback",error.message || "知识库操作失败"); }
  finally { processing=false; byId("choose").disabled=false; }
}
function loadCatalog() {
  return manage(async()=>{ await catalog(); notify("feedback"); });
}
function readFile(file) {
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(reader.result.split(",")[1]);
    reader.onerror=()=>reject(new Error("无法读取文件"));
    reader.readAsDataURL(file);
  });
}
byId("choose").onclick=()=>byId("upload").click();
byId("upload").onchange=async event=>{
  const file=event.target.files[0];
  event.target.value="";
  if (!file) return;
  await manage(async()=>{
    if (file.size > 5*1024*1024) throw new Error("单文件不能超过 5 MB。");
    const data={name:file.name,content:await readFile(file)};
    const doc=await api("preview",data);
    draftUpload={...data,preview_id:doc.preview_id};
    notify("feedback");
    preview.replaceChildren();
    add(preview,"div","上传预览 · 尚未入库","warning");
    add(preview,"h2",doc.name);
    add(preview,"p",doc.size.toLocaleString()+" 字节 · "+doc.chunks.length+" 个检索片段","label");
    add(preview,"p","请检查公式、表格、分页和文字提取是否准确，仅将可信内容加入知识库。图片和扫描件不会自动识别。","hint");
    const actions=add(preview,"div","","buttons");
    const apply=add(actions,"button","确认入库","primary");
    const cancel=add(actions,"button","取消预览","cancel");
    cancel.onclick=()=>{ if (!processing) {draftUpload=null;loadCatalog();} };
    apply.onclick=()=>manage(async()=>{
      notify("feedback","正在校验文件并构建向量索引…");
      await api("import",draftUpload);
      draftUpload=null;
      selectedId="user_"+doc.id+"_1";
      byId("filter").value="";
      await catalog();
      notify("feedback","已加入知识库，可以切换到知识库问答进行检索。");
    });
    doc.chunks.forEach((part,i)=>{
      add(preview,"div","片段 "+(i+1)+" / "+doc.chunks.length+"　"+part.page,"label");
      add(preview,"pre",part.text,"card-text");
    });
    preview.scrollTop=0;
    preview.scrollIntoView({block:"nearest"});
  });
};
switchMode(localStorage.getItem("rag.mode")==="knowledge",localStorage.getItem("rag.mode")==="manage");
update();
