"""Optional private CPU search. No downloads, provider clients or repository text at query time."""

import hashlib
import importlib
from functools import lru_cache
from pathlib import Path
from typing import Any

MODEL = "paraphrase-multilingual-MiniLM-L12-v2@e8f8c211/avx2"
FILES = {
    "mini.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
}


def checksum(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@lru_cache(maxsize=1)
def encoder(folder: Path) -> Any:
    for name, digest in FILES.items():
        if checksum(folder / name) != digest:
            raise ValueError("unverified local search model")
    runtime = importlib.import_module("onnxruntime")
    tokenizer = importlib.import_module("tokenizers").Tokenizer.from_file(
        str(folder / "tokenizer.json")
    )
    tokenizer.enable_truncation(max_length=128)
    tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
    opts = runtime.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    model = runtime.InferenceSession(
        str(folder / "mini.onnx"), opts, providers=["CPUExecutionProvider"]
    )
    np = importlib.import_module("numpy")

    def encode(texts: list[str]) -> Any:
        tokens = tokenizer.encode_batch(texts)
        ids = np.asarray([t.ids for t in tokens], dtype=np.int64)
        mask = np.asarray([t.attention_mask for t in tokens], dtype=np.int64)
        h = model.run(
            None, dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
        )[0]
        pooled = (h * mask[:, :, None]).sum(axis=1)
        norm = np.linalg.norm(pooled, axis=1, keepdims=True)
        if not (np.isfinite(norm) & (norm > 0)).all():
            raise ValueError("invalid local embeddings")
        return (pooled / norm).astype("<f4")

    return encode


@lru_cache(maxsize=1)
def matrix(folder: Path, digest: str, rows: int) -> Any:
    np = importlib.import_module("numpy")
    path = folder / (digest + ".f32")
    if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
        raise ValueError("invalid index")
    if path.stat().st_size != rows * 384 * 4 or checksum(path) != digest:
        raise ValueError("changed local index")
    return np.memmap(path, dtype="<f4", mode="r", shape=(rows, 384))


def scores(
    folder: Path, digest: str, ids: list[int], text: str, minimum: float = 0.30
) -> dict[int, float]:
    # Match the four in-memory passage queries. No second inference on a filter change.
    return _scores(folder, digest, tuple(ids), text, minimum).copy()


@lru_cache(maxsize=4)
def _scores(
    folder: Path, digest: str, ids: tuple[int, ...], text: str, minimum: float
) -> dict[int, float]:
    data = matrix(folder, digest, len(ids))
    q = encoder(folder)([text])[0]
    return {i: float(s) for i, s in zip(ids, data @ q, strict=True) if s >= minimum}
