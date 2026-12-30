"""只在回环地址提供中文显示，原版服务仍在 18090。"""

import http.client, http.server, gzip, time, json, subprocess, webbrowser, sys, threading
from urllib.parse import urlsplit
import socket
import hashlib
import sqlite3
from resilience.library import RequestError
from chat_local import args, Path, url, http as opener


local = "http://127.0.0.1:18091"
dictionary = json.loads(Path("zh/strings.json").read_text("utf8"))
assets = {
    "/": ("zh/index.html", "text/html"),
    "/assistant": ("zh/index.html", "text/html"),
    "/service-worker.js": ("zh/retire-worker.js", "text/javascript"),
    "/sw.js": ("zh/retire-worker.js", "text/javascript"),
    "/zh/start.js": ("zh/start.js", "text/javascript"),
    "/zh/app.js": ("zh/app.js", "text/javascript"),
    "/zh/app.css": ("zh/app.css", "text/css"),
    "/zh/workspace.js": ("zh/workspace.js", "text/javascript"),
    "/zh/workspace.css": ("zh/workspace.css", "text/css"),
}
rag_lock = threading.Lock()


def page_bytes():
    html = Path("zh/index.html").read_text("utf-8")
    for path, (file, _) in assets.items():
        if path.startswith("/zh/"):
            version = hashlib.sha256(Path(file).read_bytes()).hexdigest()[:12]
            html = html.replace(f'"{path}"', f'"{path}?v={version}"')
    return html.encode()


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

    def reply(self, status, data, mime="application/json"):
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def knowledge(self, size):
        if self.command != "POST":
            return self.reply(405, dict(error="仅支持 POST"))
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, dict(error="需要 JSON 请求"))
        workspace = self.path == "/zh/workspace"
        if size > (8 * 1024 * 1024 if workspace else 4096):
            return self.reply(413, dict(error="请求过长"))
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(body, dict):
                raise ValueError()
            if workspace:
                if body.get("action") not in (
                    "preview",
                    "import",
                    "remove",
                    "catalog",
                    "chats",
                    "history",
                    "rename",
                    "delete",
                ):
                    raise ValueError()
                json.dumps(body, ensure_ascii=False).encode()
            else:
                question = body["question"].strip()
                if (
                    set(body) not in ({"question"}, {"question", "owner", "chat", "after"})
                    or not 1 <= len(question) <= 240
                    or "<|" in question
                ):
                    raise ValueError()
                question.encode("utf-8")
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return self.reply(400, dict(error="请提交 1 至 240 字的问题，不含模型控制标记。"))
        if not rag_lock.acquire(
            timeout=150 if workspace and body["action"] in ("chats", "history", "catalog") else 0
        ):
            return self.reply(429, dict(error="知识库正在处理另一条请求，请稍后重试。"))
        try:
            from resilience.web import process

            data = process(body)
        except RequestError as e:
            return self.reply(400, dict(error=str(e)))
        except sqlite3.Error:
            return self.reply(503, dict(error="本地数据库不可用，请检查目录权限及磁盘空间。"))
        except ImportError:
            return self.reply(
                503, dict(error="缺少知识库依赖。请按 docs/rag.md 安装后重启中文版。")
            )
        except (ValueError, FileNotFoundError):
            return self.reply(
                503, dict(error="请检查知识卡、样例和向量模型，按 docs/rag.md 校验后重启。")
            )
        except (OSError, http.client.HTTPException, RuntimeError):
            return self.reply(502, dict(error="本地模型暂时无法回答，请检查 18090 服务后重试。"))
        finally:
            rag_lock.release()
        return self.reply(200, data)

    def forward(self):
        if (
            self.headers.get("Host") != urlsplit(local).netloc
            or self.headers.get("Origin", local) != local
            or not self.path.startswith("/")
            or self.path.startswith("//")
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self.send_error(400)
        if not 0 <= size <= 64 * 1024 * 1024:
            return self.send_error(413)
        path = urlsplit(self.path).path
        if path in ("/zh/ask", "/zh/workspace"):
            return self.knowledge(size)
        native = path == "/" and (
            self.path == "/?native=1" or self.headers.get("Sec-Fetch-Dest") == "iframe"
        )
        if path in assets and self.command in ("GET", "HEAD") and not native:
            filename, mime = assets[path]
            return self.reply(
                200, page_bytes() if mime == "text/html" else Path(filename).read_bytes(), mime
            )
        conn = http.client.HTTPConnection("127.0.0.1", 18090, timeout=300)
        started = False
        try:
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
            started = True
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
        except (OSError, http.client.HTTPException):
            if not started:
                self.send_error(502, "Local model offline")
        finally:
            conn.close()

    do_GET = do_HEAD = do_POST = do_DELETE = do_PUT = do_PATCH = forward


def running():
    try:
        with opener.open(url + "/health", timeout=1) as r:
            return json.load(r).get("status") == "ok"
    except OSError:
        return False


class WebServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def main(port=18091):
    global local
    proc = None
    log = None
    with WebServer(("127.0.0.1", port), Local) as server:
        local = f"http://127.0.0.1:{server.server_port}"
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
            launch = f"{local}/assistant?launch={time.time_ns()}"
            print("中文聊天页面", launch, flush=True)
            if "--check" in sys.argv:
                threading.Timer(240, server.shutdown).start()
                server.serve_forever()
            else:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                webbrowser.open(launch)
                print(
                    "本窗口启动的模型会随窗口退出。"
                    if proc
                    else "已共用英文版的模型，请保持英文版服务运行。"
                )
                try:
                    input("在这里按回车退出中文版。")
                finally:
                    server.shutdown()
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
                proc.wait()
            if log:
                log.close()


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        if getattr(exc, "winerror", None) in (10048, 10013):
            sys.exit("无法绑定本机端口 18091。请先在已运行的中文版窗口按回车退出，然后重新启动。")
        raise
