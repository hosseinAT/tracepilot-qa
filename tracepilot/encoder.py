"""Pinned ONNX encoder, multilingual tokenisation and attention-masked pooling."""

import hashlib
import os
import tempfile
import threading
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import onnxruntime as rt
from tokenizers import Tokenizer

from .privacy import safe

ROOT = Path(os.getenv("TRACE_ENCODER", "runtime/minilm"))
REV = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
BASE = (
    f"https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/resolve/{REV}/"
)
MODEL = "onnx/model_quint8_avx2.onnx"
FILES = {
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    MODEL: "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}


def valid(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def download(root=ROOT):
    for name, digest in FILES.items():
        dest = root / name
        if valid(dest, digest):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            target = Path(tmp) / "asset"
            with urlopen(BASE + name, timeout=120) as response, target.open("wb") as out:
                while data := response.read(1 << 20):
                    out.write(data)
                    if out.tell() > 150_000_000:
                        raise ValueError("Unexpected file size")
            if not valid(target, digest):
                raise ValueError("Model checksum failed")
            target.replace(dest)


class Encoder:
    def __init__(self, root=ROOT):
        if not all(valid(root / k, d) for k, d in FILES.items()):
            raise RuntimeError("Run python -m tracepilot fetch")
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.enable_truncation(128)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = rt.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = rt.InferenceSession(
            str(root / MODEL), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.gate = threading.BoundedSemaphore(2)

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            raise ValueError("No inputs")
        output = []
        for start in range(0, len(texts), 8):
            tokens = self.tokenizer.encode_batch([safe(s) for s in texts[start : start + 8]])
            ids = np.array([t.ids for t in tokens], dtype=np.int64)
            mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
            with self.gate:
                states = self.session.run(
                    None,
                    {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
                )[0]
            pooled = (states * mask[:, :, None]).sum(1) / mask.sum(1, keepdims=True)
            output.append(pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-10))
        return np.vstack(output).astype(np.float32)
