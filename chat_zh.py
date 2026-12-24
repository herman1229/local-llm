"""只在回环地址提供中文显示，原版服务仍在 18090。"""

import http.client, http.server, gzip, time, json, subprocess, webbrowser, sys, threading
from chat_local import args, Path, url, http as opener


local = "http://127.0.0.1:18091"
dictionary = json.loads(Path("zh/strings.json").read_text("utf8"))


def translate(data):
    s = data.decode("utf8")
    if "help:`" in s:
        for a, b in dictionary["helps"].items():
            s = s.replace("help:`" + a + "`", "help:`" + b + "`")
    for a, b in dictionary["labels"].items():
        if a not in s:
            continue
        s = s.replace(">" + a + "<", ">" + b + "<")
        for key in ("label", "title", "placeholder", "tooltip", "ariaLabel"):
            s = s.replace(key + ":`" + a + "`", key + ":`" + b + "`")
        if a not in (
            "System",
            "Agent",
            "Chat",
            "General",
            "Default",
            "Auto",
            "Browser",
            "Computer",
            "Model",
            "Low",
            "Medium",
            "High",
            "Max",
            "Off",
            "Raw",
            "Light",
            "Dark",
            "Data",
            "Voice",
            "Messages",
            "Search",
            "Tools",
            "Display",
            "App",
        ):
            s = s.replace("`" + a + "`", "`" + b + "`")
    return s.encode("utf8")


class Local(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def forward(self):
        if (
            self.headers.get("Host") != "127.0.0.1:18091"
            or self.headers.get("Origin", local) != local
            or not self.path.startswith("/")
            or self.path.startswith("//")
        ):
            return self.send_error(403)
        conn = http.client.HTTPConnection("127.0.0.1", 18090, timeout=300)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= 64 * 1024 * 1024:
                return self.send_error(413)
            headers = {
                k: v
                for k, v in self.headers.items()
                if k.lower()
                in ("content-type", "accept", "authorization", "range", "last-event-id")
            }
            headers["Accept-Encoding"] = "gzip"
            conn.request(self.command, self.path, self.rfile.read(size) if size else None, headers)
            r = conn.getresponse()
            js = (
                self.path.startswith("/_app/")
                and ".js" in self.path
                and r.status == 200
                and self.command == "GET"
            )
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() in (
                    "content-type",
                    "cross-origin-opener-policy",
                    "cross-origin-embedder-policy",
                    "content-range",
                    "content-disposition",
                ) or (not js and k.lower() in ("content-encoding", "content-length")):
                    self.send_header(k, v)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if js:
                data = r.read()
                if r.getheader("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                self.wfile.write(translate(data))
            else:
                while chunk := r.read1(65536):
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        finally:
            conn.close()

    do_GET = do_HEAD = do_POST = do_DELETE = do_PUT = do_PATCH = forward


def running():
    try:
        with opener.open(url + "/health", timeout=1) as r:
            return json.load(r).get("status") == "ok"
    except OSError:
        return False


def main():
    proc = None
    log = None
    with http.server.ThreadingHTTPServer(("127.0.0.1", 18091), Local) as server:
        try:
            if not running():
                Path("work").mkdir(exist_ok=True)
                log = open("work/zh-server.log", "wb")
                proc = subprocess.Popen(args, stdout=log, stderr=log)
                for i in range(300):
                    if proc.poll() is not None:
                        raise RuntimeError("模型启动失败，详见 work/zh-server.log")
                    if running():
                        break
                    time.sleep(0.25)
                else:
                    raise TimeoutError("服务未就绪")
            with opener.open(url + "/props", timeout=4) as r:
                if "Qwen3.5-4B.gguf" not in str(json.load(r).get("model_path")):
                    raise RuntimeError("18090 端口有其他服务")
            print("中文聊天页面", local, flush=True)
            if "--check" in sys.argv:
                threading.Timer(240, server.shutdown).start()
                server.serve_forever()
            else:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                webbrowser.open(local)
                print(
                    "本窗口启动的模型会随窗口退出。"
                    if proc
                    else "已共用英文版的模型，请保持英文版服务运行。"
                )
                input("在这里按回车退出中文版。")
                server.shutdown()
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
                proc.wait()
            if log:
                log.close()


if __name__ == "__main__":
    main()
