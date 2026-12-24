"""在 Windows 复现本次部署。需要 Python 3.11+ 和系统自带的 curl.exe。"""

from pathlib import Path
import hashlib, os, subprocess, zipfile

repo = "https://github.com/ggml-org/llama.cpp/releases/download/b13655/"
packages = {
    "llama-b13655-bin-win-cuda-13.5-x64.zip": "ac5959dd3d9bb6b7b614b1aafc0c032e2781cf781ae7485285c215bb1982e9c7",
    "cudart-llama-bin-win-cuda-13.5-x64.zip": "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba",
}
model_hash = "a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50"


def check(path, digest):
    if not path.exists():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def fetch(path, url, digest):
    if not check(path, digest):
        tmp = path.with_suffix(path.suffix + ".download")
        subprocess.run(
            ["curl.exe", "-fL", "--retry", "4", "-C", "-", "-o", str(tmp), url], check=True
        )
        if not check(tmp, digest):
            raise ValueError(f"{tmp} 校验失败，请移走该临时文件后重试")
        tmp.replace(path)
    print("SHA256 OK", path)


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    Path("work").mkdir(exist_ok=True)
    for name, digest in packages.items():
        path = Path("work", name)
        fetch(path, repo + name, digest)
        with zipfile.ZipFile(path) as z:
            z.extractall("runtime")
    fetch(
        Path("Qwen3.5-4B.gguf"),
        "https://registry.ollama.ai/v2/library/qwen3.5/blobs/sha256:" + model_hash,
        model_hash,
    )
    subprocess.run(["runtime/llama-server.exe", "--version"], check=True)
