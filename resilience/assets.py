"""Explicit online provisioning. Retrieval itself never downloads assets."""

from setup_env import check, fetch
from . import ROOT

REVISION = "75c43b069aac4d136ba6bc1122f995fedcfd2781"
BASE = ROOT / "work/bge"
FILES = {
    "onnx/model.onnx": "69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a",
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
}


def verify():
    for name, digest in FILES.items():
        if not check(BASE / name.split("/")[-1], digest):
            raise ValueError(f"{name} 缺失或校验失败，请运行 python -m resilience.assets")


if __name__ == "__main__":
    BASE.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        fetch(
            BASE / name.split("/")[-1],
            f"https://huggingface.co/Xenova/bge-small-zh-v1.5/resolve/{REVISION}/{name}",
            digest,
        )
    verify()
