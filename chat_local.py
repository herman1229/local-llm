"""启动 llama.cpp 内置的本机聊天网页，退出时停止服务。"""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

os.chdir(Path(__file__).resolve().parent)
url = "http://127.0.0.1:18090"
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
args = [
    "runtime/llama-server.exe",
    "-m",
    "Qwen3.5-4B.gguf",
    "-ngl",
    "99",
    "-c",
    "4096",
    "-np",
    "1",
    "--host",
    "127.0.0.1",
    "--port",
    "18090",
    "--offline",
    "--ui",
    "--cors-origins",
    url,
    "--reasoning",
    "off",
]


def main():
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 18090))
        except OSError:
            sys.exit("18090 端口已占用，请检查已打开的聊天窗口。")
    print("正在加载本机模型，请稍候…", flush=True)
    Path("work").mkdir(exist_ok=True)
    with open("work/chat-server.log", "wb") as log:
        proc = subprocess.Popen(args, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + 120
            while True:
                if proc.poll() is not None or time.monotonic() > deadline:
                    sys.exit("服务启动失败，请查看 work/chat-server.log。")
                try:
                    with http.open(url + "/health", timeout=1) as reply:
                        if json.load(reply).get("status") == "ok":
                            break
                except OSError:
                    pass
                time.sleep(0.2)
            if "--test" in sys.argv:
                with http.open(
                    urllib.request.Request(
                        url + "/",
                        headers={"Accept": "text/html", "Accept-Encoding": "gzip, deflate, br"},
                    )
                ) as r:
                    print(r.status, r.headers.get("Content-Type"), len(r.read()))
                messages = []
                for q in [
                    "请用一句话向新生解释什么是韧性通信。",
                    "举一个日常生活中的例子，一句话即可。",
                ]:
                    messages.append(dict(role="user", content=q))
                    data = json.dumps(
                        dict(
                            model="Qwen3.5-4B.gguf",
                            messages=messages,
                            max_tokens=160,
                            temperature=0,
                        )
                    ).encode()
                    req = urllib.request.Request(
                        url + "/v1/chat/completions",
                        data,
                        {"Content-Type": "application/json", "Origin": url},
                    )
                    with http.open(req, timeout=60) as r:
                        answer = json.load(r)["choices"][0]["message"]["content"]
                        assert answer
                        print(answer)
                        messages.append(dict(role="assistant", content=answer))
                return
            print("本机聊天地址", url, flush=True)
            webbrowser.open(url)
            input("聊天期间请保留本窗口。演示结束，在这里按回车停止服务并释放显存。")
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait()


if __name__ == "__main__":
    main()
