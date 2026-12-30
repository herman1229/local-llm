# 韧性通信本地大模型实验

在 Windows 上使用 llama.cpp 和 Qwen3.5-4B 完成本地知识问答、通信配置和网页聊天。韧性评估程序独立计算 11 项指标和三性得分。当前使用合成数据，不连接设备。

**v0.4.1 本地研究版**　[中文网页演示](docs/rag.md#本机演示) · [多轮追问、资料管理和开源参考](docs/rag-workspace.md) · [11 项指标](contracts/README.md) · [JSON 与手算步骤](docs/evaluation.md) · [待师兄确认的假设](docs/assumptions.md) · [知识库](knowledge/README.md) · [RAG 安装、调研与实测](docs/rag.md)

已部署的电脑可双击 **网页聊天（中文版）.cmd**，切换到 **知识库问答**，点选“Pc1 和 Pc2 的分母有什么区别？”，再点回答中的数字查看高亮原文。刷新后追问“后者的分母是什么？”。进入 **知识库管理** 可搜索内容并预览上传资料。只想核对示例时运行 `python -X utf8 examples/recheck.py`，不需要下载模型或安装第三方库。

**首次使用**　[克隆并安装](#克隆并安装) · [运行示例](#运行示例) · [权重与离线部署](#权重与离线部署) · [实验复现](#实验复现) · [更新日志](CHANGELOG.md)

如旧标签页仅显示 Llama Chat，请打开[新版入口](http://127.0.0.1:18091/assistant)。启动器会更新页面资源，保留浏览器站点数据和历史会话。

## 当前功能

| 入口 | 用途 | 本机端口 |
| --- | --- | --- |
| 韧性知识问答.cmd | 检索本地知识、引用原文、读取程序复算的模拟分数 | 18092 |
| python -m resilience.evaluate | 校验评估输入、逐项计算和多轮赋权，见[样例输入](examples/case2.input.json)与[结果](examples/case2.output.json) | 无 |
| 通信配置.cmd | 单轮输入、JSON Schema 约束、带宽与目标校验、异常转人工复核 | 18089 |
| 网页聊天（中文版）.cmd | 普通对话与知识库问答共用模型，支持历史续聊、证据分析、原文引用和资料管理 | 18091 和 18090 |
| 网页聊天.cmd | llama.cpp 自带的 Llama Chat 原版页面 | 18090 |
| demo.py 和 memory_test.py | 采集首字延迟、生成速度、重复一致性、用例结果和显存使用量 | 18089 |

普通对话不经过通信配置校验。浏览器可将 TXT 和带文字层的 PDF 转成文本。普通聊天没有加载视觉组件。知识库管理可单独提取 DOCX 正文和表格文字。扫描件请先做文字识别。普通对话上传的附件不会进入知识库。中文入口使用独立的浏览器存储，部分菜单仍为英文。

## 克隆并安装

准备 Windows x64、Git、64 位 Python 3.11–3.13、系统自带的 curl.exe 和可用的 NVIDIA 显卡驱动。本项目固定使用 CUDA 13.5 版运行库。基础演示只用 Python 标准库。建议预留 6 GB 磁盘空间。评估和 RAG 的附加依赖见[安装步骤](docs/rag.md)。

下方命令默认克隆 `main`。可在 [GitHub Tags](https://github.com/herman1229/local-llm/tags) 查看历史版本。若要复现中文版缓存修复版本，进入仓库后执行 `git switch --detach v0.4.1`。模型权重和本机会话数据库不随仓库分发。

实测环境为 Windows 11、Python 3.13.5、RTX 5060 Laptop 8 GB、驱动 616.56、16 GiB 内存。其他显卡和驱动组合需要实测。脚本默认监测第 0 张 NVIDIA 显卡。

在 PowerShell 中打开准备存放项目的目录，依次执行以下命令。

```powershell
git clone https://github.com/herman1229/local-llm.git
cd local-llm
python --version
curl.exe --version
nvidia-smi
python -X utf8 setup_env.py
```

首次下载约 3.32 GB。看到三次 `SHA256 OK` 和引擎版本信息后即可启动。再次安装会校验并复用本地文件，重新解压运行库，操作前请退出已启动的演示。下载中断可重新执行安装命令。

如果要严格复现首版，在克隆并进入目录后、安装前运行 `git switch --detach v0.1.0`。回到开发主线用 `git switch main`。

## 运行示例

**方式一：通信配置。** 双击“通信配置.cmd”，或运行以下命令进行一次推理。

```powershell
python -X utf8 demo.py "带宽10 MHz，优先保证可靠性。"
```

预期的校验后配置如下。

```json
{"bandwidth_mhz": 10, "modulation": "QPSK", "retries": 3}
```

省略引号和输入内容即可进入交互模式。每次独立处理一条需求，输入 `q` 退出。

| 演示目标 | 调制方式 | 重传次数 |
| --- | --- | --- |
| 可靠性优先 | QPSK | 3 |
| 低时延优先 | 16QAM | 0 |
| 吞吐量优先 | 64QAM | 1 |

带宽须明确为 5、10 或 20 MHz，且只有一个目标类别。参数缺失、目标冲突或模型输出与规则不符时，程序返回 `{"bandwidth_mhz":0,"modulation":"REVIEW","retries":0}`。零值仅用于标记复核，不能下发。关键词校验可能误解否定句、主次关系和未覆盖的表达。

**方式二：浏览器聊天。** 双击“网页聊天（中文版）.cmd”，或运行以下命令。

```powershell
.\.venv\Scripts\python.exe -X utf8 chat_zh.py
```

等待浏览器自动打开 [中文页面](http://127.0.0.1:18091/assistant)。也可单独运行 `python -X utf8 chat_local.py` 打开[原版页面](http://127.0.0.1:18090/)。保留启动窗口，使用结束后回到对应窗口按回车。中文版若复用了原版服务，需在原版窗口退出才能释放显存。

网页仅绑定回环地址。安装完成后本地文本推理可离线使用。联网搜索和外部工具另计。终端演示和网页服务会分别加载模型，在 8 GB 显卡上建议交替使用。

## 权重与离线部署

仓库仅保存代码和配置。下载版本与完整 SHA-256 摘要固定在 [setup_env.py](setup_env.py)。可使用上述自动安装，或在联网电脑下载下表三个文件，再按相对路径复制到离线电脑的克隆目录。

| 文件 | 下载来源 | 本地位置 |
| --- | --- | --- |
| Qwen3.5-4B 文本权重，Q4_K_M | [Ollama 权重直链](https://registry.ollama.ai/v2/library/qwen3.5/blobs/sha256:a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50) | `Qwen3.5-4B.gguf` |
| llama.cpp b13655 | [Windows x64 主程序](https://github.com/ggml-org/llama.cpp/releases/download/b13655/llama-b13655-bin-win-cuda-13.5-x64.zip) | `work/llama-b13655-bin-win-cuda-13.5-x64.zip` |
| 配套 CUDA 运行库 | [Windows x64 运行库](https://github.com/ggml-org/llama.cpp/releases/download/b13655/cudart-llama-bin-win-cuda-13.5-x64.zip) | `work/cudart-llama-bin-win-cuda-13.5-x64.zip` |

手动下载时创建 `work` 文件夹，保留两个 ZIP 原名，将权重重命名为表中名称。然后执行相同的 `python -X utf8 setup_env.py`，三个文件校验通过后无需联网，脚本会将两个 ZIP 解压到 `runtime/`。

模型来自 [qwen3.5:4b](https://ollama.com/library/qwen3.5:4b) 的文本层，仅此 GGUF 文件为 2,648,593,216 字节。它已量化，无需再次转换。核对文件可执行以下命令。

```powershell
Get-FileHash .\Qwen3.5-4B.gguf -Algorithm SHA256
```

预期摘要为 `a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50`。第三方权重和运行库分别遵循[模型卡](https://huggingface.co/Qwen/Qwen3.5-4B)与[引擎项目](https://github.com/ggml-org/llama.cpp)中的许可条款。

## 实验复现

先关闭演示窗口，减少其他 GPU 负载。以下命令分别运行，每项都会自行启动并停止推理服务。

```powershell
python -X utf8 demo.py --bench
python -X utf8 memory_test.py
```

- 推理测试采用 4096 Token 上下文、单并发、温度 0、种子 42、最多生成 96 Token。首次请求 1 次，重复 20 次，规则用例 8 条。每次独立处理提示词。
- `results/<时间戳>/summary.json` 记录参数、模型摘要和统计结果。`raw_cases_correct` 为模型原始正确数，`cases_correct` 为程序校验后正确数。用 `runs.jsonl` 逐条核对原文、预期和最终输出。用 `server.log` 检查 GPU 加载层数。
- 显存测试另跑 29 次请求，每约 100 ms 采样。查看 `memory/<时间戳>/gpu.csv` 与 `memory.json`。推理增量用请求期间整卡已用显存中位数减去启动前基线，采样最大值可能漏掉瞬时峰值。
- 首版参考环境下，热态首个非空文本块延迟中位数 109 ms，解码速度中位数 92.3 Token/s，另测显存增量约 2.83 GiB。原始配置 6/8 条正确，程序校验后 8/8。用例参与了调试，结果不代表新任务准确率。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 找不到 python 或 nvidia-smi | 检查 Python 的 PATH 和显卡驱动，重新打开终端 |
| 下载失败或校验失败 | 检查网络与可用磁盘，移走提示中对应的损坏 .download 文件，再重试或使用离线部署 |
| 端口占用、显存不足或无法启动 | 退出重复的演示窗口。终端版查看 results 下最新 server.log，网页查看 work/chat-server.log 或 work/zh-server.log |
| 中文设置部分失效 | 中文入口依赖固定版本的前端文本。升级引擎时同步检查 zh/strings.json，必要时先使用原版入口 |

## 开发与版本管理

安装 requirements-rag.txt 后，默认测试可离线执行，跳过 BGE、Qwen 和浏览器集成测试。[全量测试](docs/rag.md#中文网页回归)需先在本机部署两种模型与浏览器测试依赖。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

主分支为 `main`。在新分支上开发并通过 Pull Request 合并。提交按 `feat:`、`fix:`、`docs:`、`test:` 等用途划分。发布版本使用 `vMAJOR.MINOR.PATCH` 附注标签，合并前更新 [CHANGELOG.md](CHANGELOG.md) 的未发布部分。

```powershell
git switch main
git pull --ff-only
git switch -c feat/example
```

不要提交权重、运行库、本机日志、真实用户输入或密钥。复现实验时请记录 `git rev-parse HEAD`、模型 SHA-256、显卡及驱动版本。更新项目后如下载清单有变，重新运行安装脚本。
