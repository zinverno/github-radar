"""CPU-only multilingual passage retrieval. Model and immutable index are local files."""

import importlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from github_radar.local_search import checksum

VERSION = "static-similarity-mrl-multilingual-v1@b68f4122/256/sections-1"
WIDTH = 256
TOKENIZER = "11aaf894a4ccf3d95e8830e27c0f8152791fbbff2b988e29a265580b86edd216"
WEIGHTS = "8245ab78ee71dded845a82d2270fcb9e785b29dad0e1619f69d5390c47d9ba00"


@lru_cache(maxsize=1)
def model(folder: Path) -> tuple[Any, Any]:
    np = importlib.import_module("numpy")
    tok, path = folder / "static.json", folder / "static.safetensors"
    if checksum(tok) != TOKENIZER or checksum(path) != WEIGHTS:
        raise ValueError("unverified passage model")
    tokenizer = importlib.import_module("tokenizers").Tokenizer.from_file(str(tok))
    # The pinned safetensors file has one f32 embedding table after its 96-byte header.
    table = np.memmap(path, dtype="<f4", mode="r", offset=96, shape=(105879, 1024))
    return tokenizer, table[:, :WIDTH]


def unit(tokens: list[int], table: Any) -> Any:
    np = importlib.import_module("numpy")
    value = table[tokens].sum(axis=0)
    length = np.linalg.norm(value)
    if not np.isfinite(length) or length <= 0:
        raise ValueError("invalid passage")
    return value / length


@lru_cache(maxsize=1)
def load(folder: Path, digest: str) -> Any:
    np = importlib.import_module("numpy")
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("invalid passage digest")
    path = folder / (digest + ".parts")
    if checksum(path) != digest:
        raise ValueError("changed passage index")
    return np.memmap(path, mode="r", dtype=[("id", "<i8"), ("line", "<i4"), ("v", "i1", (WIDTH,))])


def rank(folder: Path, digest: str, ids: list[int], text: str) -> dict[int, tuple[float, int]]:
    # A filter change reuses the scores. Keep this small, in memory and revision-bound.
    return _rank(folder, digest, tuple(ids), text).copy()


@lru_cache(maxsize=4)
def _rank(
    folder: Path, digest: str, ids: tuple[int, ...], text: str
) -> dict[int, tuple[float, int]]:
    np = importlib.import_module("numpy")
    tokenizer, table = model(folder)
    tokens = tokenizer.encode(text, add_special_tokens=False).ids
    if not tokens:
        return {}
    queries = [unit(tokens, table)]
    # Reward a single passage covering several concepts, without requiring word matches.
    terms = list(dict.fromkeys(re.findall(r"\w{4,}", text)))[:8]
    if len(terms) > 1:
        for word in terms:
            sub = tokenizer.encode(word, add_special_tokens=False).ids
            if sub:
                queries.append(unit(sub, table))
    query = np.stack(queries).T
    rows = load(folder, digest)
    starts = np.r_[0, np.flatnonzero(np.diff(rows["id"])) + 1]
    if not np.array_equal(rows["id"][starts], ids):
        raise ValueError("wrong passage membership")
    similarities = np.empty(len(rows), dtype=np.float32)
    for start in range(0, len(rows), 4096):
        block = rows["v"][start : start + 4096].astype(np.float32)
        values = (block @ query) / np.linalg.norm(block, axis=1)[:, None]
        score = values[:, 0]
        if len(queries) > 2:
            score = 0.5 * score + 0.3 * values[:, 1:].min(axis=1) + 0.2 * values[:, 1:].mean(axis=1)
        similarities[start : start + len(block)] = score
    if not np.isfinite(similarities).all():
        raise ValueError("bad passage vectors")
    # Max pooling limits each repository to one hit, even for repeated README sections.
    best = np.maximum.reduceat(similarities, starts)
    result = {}
    for i, a, end, s in zip(ids, starts, [*starts[1:], len(rows)], best, strict=True):
        j = a + np.argmax(similarities[a:end])
        result[i] = float(s), int(rows["line"][j])
    return result
