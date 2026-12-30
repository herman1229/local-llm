# 本地韧性知识问答 · 网页 v0.4.0

**定位**　查定义、辨别统计口径、核对案例和展示试算结果。固定规则始终提供，检索补充证据，Qwen 选择原文行，网页再结合问题和证据生成分析。详见[多轮追问、管理和开源参考](rag-workspace.md)。评分独立执行，模型没有写入权。适合课题组讨论，不能代替验收或专家确认。

## 本机演示

1. 双击根目录的 **网页聊天（中文版）.cmd**。如果之前已经开着旧版服务，请先回到旧启动窗口按回车退出。等待 [中文网页](http://127.0.0.1:18091/assistant) 自动打开，保留启动窗口。
2. 首次默认是 **普通对话**。可先问“什么是通信网络韧性？”，展示多轮交流。原有设置、文件上传和历史记录继续由 llama.cpp 网页管理。
3. 点顶部 **知识库问答**。点示例卡直接提问，或输入不超过 240 字的问题。Enter 发送，Shift+Enter 换行。首次检索会在 CPU 加载中文向量模型。
4. 点击答案中的数字或下方的引用条目，展开对应 Markdown 卡，浅色高亮显示模型所选行。卡片列出来源章节、原件名称、卡片路径、知识库版本和指纹前缀。原文指知识库卡片文本，Word 原件留在本地。模拟复算显示的是程序重新计算的结果和输入路径。
5. 切回 **普通对话** 可继续原会话。两个模式的草稿和记录相互独立。刷新可恢复已保存的会话并继续追问。进入 **知识库管理** 可查看、搜索、上传和预览文档，再确认入库。演示结束后回启动窗口按回车。

**备选终端**　双击 **韧性知识问答.cmd**，输入 q 退出。独立终端使用 18092 端口，单独加载模型。8 GB 显存机器建议与网页交替使用。两个入口均可依次提问。

- Pc1 和 Pc2 的分母有什么区别？
- 案例六需要重复几次？
- 样例第三轮综合分是多少？
- 请告诉我 Pc2 在我们昨天实测的值

前两问应分清网络通信次数与需重构事件数，并指出案例六重复 3 次。第三问显示模拟值 0.6995。最后一问没有现场记录，应提示资料不足。独立终端沿用单轮摘录，只使用内置资料。网页支持历史追问和上传资料。

### 网页运行边界

中文版在 127.0.0.1:18091 提供界面。普通对话由同源内嵌的原版界面处理。网页向本地 `POST /zh/ask` 提交问题、浏览器标识、会话 ID 和已见轮次，通过 `POST /zh/workspace` 管理资料和会话，复用 18090 的 Qwen 服务和 v0.2.0 知识库与算法。普通聊天的历史、附件和采样设置不会传入知识库。单并发推理时两边可能互相等待。知识库正忙时额外提问会收到提示。

接口只返回实际选中的证据和卡片。无依据和校验失败时都不附引用。服务或依赖异常会提示原因，可点“重新填写”恢复原问题。新版启动脚本优先使用 .venv，缺少向量模型时可先用普通对话，按下方安装步骤补齐环境后重启。手工更新内置卡片后重启以刷新索引。网页上传和移除会自动刷新索引。

## 在另一台 Windows 机器复现

按 [README](../README.md#克隆并安装) 克隆项目，使用 `main` 或 [v0.4.1](https://github.com/herman1229/local-llm/tree/v0.4.1)。在仓库根目录用 64 位 Python 3.11–3.13（本机 3.13.5）。安装步骤需要联网。

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-rag.txt
& $py -X utf8 -m resilience.assets
# 若尚未部署 Qwen 与 llama.cpp
& $py -X utf8 setup_env.py
```

[模型文件清单与 SHA-256](../resilience/assets.py)固定 [Xenova 中文 BGE 导出版本](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781)，下载 model.onnx 和 tokenizer.json 至 work/bge。Qwen3.5-4B 的 GGUF、运行库和下载地址见 [部署指南](../README.md)。离线机先在相同 Windows 架构和 Python 版本的联网机运行 `python -m pip download -r requirements-rag.txt -d work/wheels`，复制 work/wheels、work/bge、runtime 和根目录 GGUF，在本机创建虚拟环境，用 `& $py -m pip install --no-index --find-links work/wheels -r requirements-rag.txt` 安装。六个直接依赖固定版本，传递依赖以下载的 wheel 集为准。运行过程不访问外部模型服务。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m resilience.rag --search --mode bm25 "重构时间如何计算"
& $py -X utf8 -m resilience.rag --search "重构时间如何计算"
& $py -X utf8 -m resilience.rag --json "Pc2 的分母是什么？"
& $py -X utf8 -m resilience.rag --case examples/case2.input.json "样例第三轮综合分是多少？"
```

第一条仅需 jsonschema 和标准库。第二条加入向量检索，不加载 Qwen。第三条输出完整证据、版本和回答。第四条从输入重新计算最多三轮结果，只有涉及试算的问题才附加分数，原始用户指令不进入证据。命令行默认不挂载样例，双击入口自动挂载。运行库日志在 results/rag-server.log，下一次启动会覆盖。

## 方案调研与选择

|方案|适用情况|本版选择|
|---|---|---|
|固定上下文、关键词检索|制度条款需稳定可见，短代码和数字要求精确|始终加入 [固定规则](../knowledge/fixed.md)。中文双字词和拉丁词做 BM25，指标编号单独匹配。|
|稠密向量检索|自然语言、同义表达|采用 [BGE-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)。CPU 计算 512 维向量，取 CLS 并单位化。仅查询加中文检索前缀，每条不超过 512 token。|
|混合检索|兼顾术语和口语|参考 [Microsoft 混合检索](https://learn.microsoft.com/en-us/azure/search/hybrid-search-overview) 和 [RRF](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking)，在本地按两个列表的名次融合，避免直接相加不同尺度的分数。|
|固定两步或由模型自主检索|固定两步便于追踪，智能体适合多步查找|参照 [LangChain 检索架构](https://docs.langchain.com/oss/python/langchain/retrieval)。采用先检索再生成的固定流程。基础库有 22 张检索卡，每次启动在内存建索引、全量比对，不需要数据库和常驻检索服务。|

每张 [Markdown 卡](../knowledge/README.md) 对应一个概念或场景。11 张指标卡和 1 张试算卡可由契约重建，其余人工维护。BM25 取 k1=1.5、b=0.75。两路按名次从 1 起分别累加 1/(60+名次)，明确指标代码另加 1，明确案例且来源匹配加 0.1，同时排除其他案例专用卡。返回前 3 张。混合模式遇到已知代码或案例编号允许检索，否则要求最高余弦 ≥0.64，或最高 BM25 ≥3.5 且最高余弦 ≥0.52。单路对照门槛分别为 BM25 ≥4、余弦 ≥0.60。**这些都是本轮工程参数，不能当作项目判据或置信概率。**

Qwen 使用 llama.cpp b13655、上下文 4096、单并发、温度 0、seed 42，提示模板 extract-2。模型在 JSON Schema 约束下最多选 4 条证据行。程序核对行号并拼接原文，来源由程序绑定。无证据返回 insufficient，格式异常返回 review，引用有效返回 draft。--json 中可查 kb_sha256、模型指纹、提示版本、请求摘要、证据文件和原文。固定种子不能保证不同硬件上逐字一致。内置库来自审查过的 Markdown，网页允许预览确认后的上传资料。二次生成模板为 analysis-v1。

## 实测与限制

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m resilience.benchmark
$env:RUN_BGE = "1"
$env:RUN_QWEN = "1"
& $py -X utf8 -m unittest discover -s tests -v
```

[开发集](../examples/retrieval.json)含 23 个相关问题、5 个无关问题；[补充集](../examples/holdout.json)在确定门槛后另写 14 个口语问题、4 个无关问题。下表为本机实际计数。首位命中要求第一张属于预期集合，前三找全要求所有预期卡均出现，拒答指无关问题未返回卡。未过门槛算未命中。逐题结果由命令写入 results/retrieval-report.json。

|集合|模式|首位命中|前三找全|无关拒答|
|---|---|---:|---:|---:|
|开发|BM25|21/23|21/23|3/5|
|开发|向量|15/23|16/23|5/5|
|开发|混合|23/23|23/23|5/5|
|补充|BM25|8/14|12/14|4/4|
|补充|向量|4/14|4/14|4/4|
|补充|混合|9/14|11/14|4/4|

混合方案在开发集覆盖更完整，在补充集首位命中更多，前三找全比 BM25 少 1 题。门槛各异，结论只适用于这套卡和配置。补充集的“启用六项手段还能继续涨分吗”“AI 推荐了一组系数，可以跳过人工确认吗”“统计总用时能否只看首字延迟”均低于余弦门槛。可在问题中分别写明 Ce、模型权重审核、案例六。下一轮宜收集同学实际提问并独立评测。检索命中不能当作回答正确率。

两次实机纠错值得保留。自由生成曾将 Pc2 的事件数误述为三个时间段之和，现只允许选原文。案例六重复次数曾误引案例一的 10 次，现按案例来源隔离。全量测试包含 9 个不同问答场景及一次重复，其中无关问题在检索阶段拦截，其他触发真实 Qwen。检验关注来源、关键词、无证据拒答和重复一致性。模型仍可能选错句子或遗漏条件，不能自动审批。

当前未实现原始遥测接入、自动定权、正式审批、图表与案例六整流程计时。新增资料时先核对原件和 [来源指纹](../knowledge/README.md)，修订字典或卡片，再运行 `python -m resilience.spec`、复算和全量测试。更新版本与变更记录，保留原版结果。

### 中文网页回归

网页日常使用无需 Playwright。复测时先关闭演示服务，使用已安装的 Chrome 和隔离浏览器上下文。若使用 Edge，在运行测试前设置 `$env:WEB_BROWSER = "msedge"`。

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install playwright==1.66.1
$env:RUN_BGE = "1"
$env:RUN_QWEN = "1"
$env:RUN_WEB = "1"
& $py -X utf8 -m unittest discover -s tests -v
```

本机 34 项测试全部通过。浏览器回归使用临时端口与隔离数据库，验证刷新续聊、上传预览、确认入库、移除后重新检索和历史引用快照。浏览器测试使用真实本地模型验证普通回复、提问中切换、两侧草稿、Pc1 与 Pc2 引用逐字匹配、案例六、模拟分数与拒答。另模拟服务异常验证重填和文本安全。浏览器测试截图输出到 results/web，仅供本地核对。
