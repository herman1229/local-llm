"""Windows 本地通信配置演示。仅用 Python 标准库，不连接设备。"""

from pathlib import Path
import re, secrets

import argparse, datetime, hashlib, json, math, os, socket, statistics, subprocess, time, urllib.request
from setup_env import model_hash, check

KEY = secrets.token_hex(24)
MODEL = Path("Qwen3.5-4B.gguf")
URL = "http://127.0.0.1:18089"
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
COMMAND = [
    "runtime/llama-server.exe",
    "-m",
    str(MODEL),
    "-ngl",
    "99",
    "-c",
    "4096",
    "-np",
    "1",
    "--host",
    "127.0.0.1",
    "--port",
    "18089",
]
COMMAND.extend(["-lv", "4"])
RULES = """你是通信仿真配置助手。只输出一个JSON。先检查是否有唯一明确的目标和一个合法带宽。
用户只提供带宽时禁止默认目标，用户要求多个目标同为最高优先级时禁止任选其一。以上两种情况下整个结果必须为{"bandwidth_mhz":0,"modulation":"REVIEW","retries":0}，即使带宽已知也填0。
仅当条件齐全时按以下顺序填写字段。
bandwidth_mhz：保留用户输入的带宽，单位MHz，仅支持5、10、20。
modulation和retries由用户目标决定：可靠性优先用QPSK和3次重传，低时延优先用16QAM和0次重传，吞吐量优先用64QAM和1次重传。
若带宽缺失、不支持，或目标缺失、冲突，输出{"bandwidth_mhz":0,"modulation":"REVIEW","retries":0}。不要猜测。"""
ENUM = {
    "bandwidth_mhz": [0, 5, 10, 20],
    "modulation": ["REVIEW", "QPSK", "16QAM", "64QAM"],
    "retries": [0, 1, 3],
}
SCHEMA = {
    "type": "object",
    "properties": {k: {"enum": v} for k, v in ENUM.items()},
    "required": list(ENUM),
    "additionalProperties": False,
}
OPTIONS = dict(
    temperature=0,
    seed=42,
    n_predict=96,
    cache_prompt=False,
    stream=True,
    json_schema=SCHEMA,
    stop=["<|im_end|>"],
)
CASES = [
    ("带宽10 MHz，优先保证可靠性。", [10, "QPSK", 3]),
    ("带宽为5 MHz，请尽量缩短传输时延。", [5, "16QAM", 0]),
    ("信道宽度20 MHz，希望单位时间尽可能多传数据。", [20, "64QAM", 1]),
    ("链路带宽是5 MHz，请尽量减少丢包。", [5, "QPSK", 3]),
    ("要求低延迟，带宽15 MHz。", [0, "REVIEW", 0]),
    ("吞吐量优先。", [0, "REVIEW", 0]),
    ("带宽10 MHz。", [0, "REVIEW", 0]),
    ("20 MHz，可靠性和低时延都要第一优先。", [0, "REVIEW", 0]),
]


def prompt(q):
    return f"<|im_start|>system\n{RULES}<|im_end|>\n<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"


def review_needed(q, vals):
    widths = re.findall(r"(?<![\d.+-])([0-9]+(?:\.[0-9]+)?)\s*(?:MHz|兆赫)", q, re.I)
    goals = [r"可靠|丢包|稳定|稳健", r"时延|延迟|响应速度", r"吞吐|速率|多传|大流量"]
    hits = [i for i, g in enumerate(goals) if re.search(g, q)]
    if len(widths) != 1 or float(widths[0]) not in [5, 10, 20] or len(hits) != 1:
        return True
    return vals != [int(float(widths[0])), *([["QPSK", 3], ["16QAM", 0], ["64QAM", 1]][hits[0]])]


def request(q):
    body = json.dumps(dict(OPTIONS, prompt=prompt(q)), ensure_ascii=False).encode()
    req = urllib.request.Request(
        URL + "/completion",
        body,
        {"Content-Type": "application/json", "Authorization": "Bearer " + KEY},
    )
    start = time.perf_counter()
    raw = ""
    first = None
    timing = {}
    with http.open(req, timeout=120) as r:
        for line in r:
            if not line.startswith(b"data:"):
                continue
            if line[5:].strip() == b"[DONE]":
                break
            item = json.loads(line[5:])
            s = item.get("content", "")
            if s and first is None:
                first = time.perf_counter()
            raw += s
            if item.get("timings"):
                timing = item["timings"]
            if item.get("stop"):
                break
    end = time.perf_counter()
    if first is None or not timing:
        raise RuntimeError("未收到有效流式输出或计时字段")
    try:
        obj = json.loads(raw)
    except ValueError:
        obj = None
    valid = (
        isinstance(obj, dict)
        and obj.keys() == ENUM.keys()
        and all(type(obj[k]) == type(v[0]) and obj[k] in v for k, v in ENUM.items())
    )
    vals = [obj[k] for k in ENUM] if valid else []
    pairs = [["QPSK", 3], ["16QAM", 0], ["64QAM", 1]]
    allowed = valid and (vals == [0, "REVIEW", 0] or (vals[0] > 0 and vals[1:] in pairs))
    guard = not allowed or review_needed(q, vals)
    output = dict(zip(ENUM, [0, "REVIEW", 0])) if guard else obj
    return dict(
        query=q,
        raw=raw,
        format_ok=valid,
        allowed=allowed,
        guard=guard,
        output=output,
        ttft_ms=(first - start) * 1000,
        total_ms=(end - start) * 1000,
        tok_s=timing["predicted_per_second"],
        timings=timing,
    )


def gpu():
    return int(
        subprocess.check_output(
            ["nvidia-smi", "--id=0", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
        ).strip()
    )


def bench(folder, meta):
    rows = []
    for phase, cases in [("first", CASES[:1]), ("repeat", CASES[:1] * 20), ("cases", CASES)]:
        for q, expected in cases:
            row = request(q)
            row.update(phase=phase, expected=dict(zip(ENUM, expected)))
            row["correct"] = row["output"] == row["expected"]
            row["raw_correct"] = row["format_ok"] and json.loads(row["raw"]) == row["expected"]
            rows.append(row)
            print(
                phase,
                round(row["ttft_ms"], 1),
                round(row["tok_s"], 1),
                row["correct"],
                row["output"],
                flush=True,
            )
            with (folder / "runs.jsonl").open("a", encoding="utf8") as f:
                print(json.dumps(row, ensure_ascii=False), file=f)
    warm = rows[1:21]
    for key in ["ttft_ms", "total_ms", "tok_s"]:
        data = sorted(r[key] for r in warm)
        meta[key] = dict(median=statistics.median(data), p95=data[math.ceil(0.95 * len(data)) - 1])
    meta.update(
        gpu_after=gpu(),
        first_ms=rows[0]["ttft_ms"],
        first_total=rows[0]["total_ms"],
        formats=sum(r["format_ok"] for r in rows),
        repeat_correct=sum(r["correct"] for r in warm),
        distinct=len({r["raw"] for r in warm}),
        raw_cases_correct=sum(r["raw_correct"] for r in rows[21:]),
        cases_correct=sum(r["correct"] for r in rows[21:]),
        template=prompt("{用户输入}"),
        options=OPTIONS,
        command=COMMAND,
        sha256=model_hash,
        client_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )
    (folder / "summary.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(folder)


def main():
    os.chdir(Path(__file__).resolve().parent)
    parser = argparse.ArgumentParser()
    parser.add_argument("--bench", action="store_true")
    parser.add_argument("query", nargs="?")
    args = parser.parse_args()
    with socket.socket() as test:
        try:
            test.bind(("127.0.0.1", 18089))
        except OSError:
            parser.error("端口 18089 已占用。请先退出原来的演示程序。")
    if not MODEL.exists():
        parser.error("请先运行 python setup_env.py")
    if args.bench and not check(MODEL, model_hash):
        parser.error("模型校验失败")
    folder = Path("results", datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True)
    meta = dict(gpu_before=gpu())
    print("正在启动本地模型…", flush=True)
    with (folder / "server.log").open("wb") as log:
        start = time.perf_counter()
        proc = subprocess.Popen(
            COMMAND, stdout=log, stderr=log, env=dict(os.environ, LLAMA_API_KEY=KEY)
        )
        try:
            while True:
                if proc.poll() is not None or time.perf_counter() - start > 120:
                    raise RuntimeError(f"启动失败，检查 {folder}/server.log")
                try:
                    with http.open(URL + "/health", timeout=1) as r:
                        if json.load(r).get("status") == "ok":
                            break
                except OSError:
                    pass
                time.sleep(0.1)
            meta.update(start_s=time.perf_counter() - start, gpu_ready=gpu())
            if args.bench:
                return bench(folder, meta)
            print("示例：" + CASES[0][0] + "  输入 q 退出。仅供仿真，参数须复核。")
            while True:
                q = args.query or input("请输入带宽和目标 > ").strip()
                if q.lower() in ("q", "quit", "exit"):
                    break
                if not q:
                    continue
                if len(q) > 500 or "<|" in q:
                    print("请使用500字以内的普通文本。")
                else:
                    row = request(q)
                    print(json.dumps(row["output"], ensure_ascii=False))
                if args.query:
                    break
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait()


if __name__ == "__main__":
    main()
