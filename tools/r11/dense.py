"""Offline bounded-memory exact cosine. Hash-bound matrix stays inside the worker."""

import argparse
import hashlib
import json
import os
import resource
import tempfile
import time
from pathlib import Path

from tools.r11.acquire import save
from tools.r11.publish import key


def matrix(root, dimension, entries):
    import numpy as np

    if not 0 < dimension <= 32768:
        raise ValueError("invalid width")
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    ids = []
    seen = set()
    h = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=root) as f:
        for i, v in entries:
            if type(i) is not int or i in seen:
                raise ValueError("invalid vector ID")
            seen.add(i)
            x = np.asarray(v, dtype="<f4")
            if x.shape != (dimension,) or not np.isfinite(x).all():
                raise ValueError("nonfinite or mismatched vector")
            norm = float(np.linalg.norm(x))
            if not 0 < norm < float("inf"):
                raise ValueError("invalid vector norm")
            encoded = (x / norm).tobytes()
            f.write(encoded)
            ids.append(i)
            h.update(encoded)
        f.flush()
        os.fsync(f.fileno())
        ref = dict(ids=ids, dimension=dimension, sha256=h.hexdigest())
        label = key(ref)
        dest = root / (label + ".f32")
        if not dest.exists():
            os.link(f.name, dest)
        with dest.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != ref["sha256"]:
                raise ValueError("index checksum mismatch")
        save(root / (label + ".json"), ref)
    return (
        ids,
        np.memmap(dest, dtype="<f4", mode="r", shape=(len(ids), dimension)) if ids else None,
        label,
    )


def nearest(ids, x, threshold, duplicate, k=12, block=160):
    import numpy as np

    if not 0 <= threshold < duplicate <= 1 or block <= 0:
        raise ValueError("invalid thresholds")
    result = {}
    for start in range(0, len(ids), block):
        part = x[start : start + block] @ x.T
        for offset, scores in enumerate(part):
            i = ids[start + offset]
            scores[start + offset] = -1
            keep = np.flatnonzero((scores >= threshold) & (scores < duplicate))
            if len(keep) > k:
                values = scores[keep]
                boundary = np.partition(values, -k)[-k]
                keep = keep[values >= boundary]
            order = sorted(keep, key=lambda j: (-scores[j], ids[j]))[:k]
            result[i] = [[ids[j], round(float(scores[j]), 6)] for j in order]
    return result


def benchmark(root, n, dimension):
    import numpy as np

    t = time.perf_counter()
    rng = np.random.default_rng(20261215)
    ids, x, label = matrix(
        root,
        dimension,
        ((i, rng.standard_normal(dimension, dtype=np.float32)) for i in range(1, n + 1)),
    )
    built = time.perf_counter()
    matches = nearest(ids, x, 0, 1)
    finished = time.perf_counter()
    timings = []
    recall = []
    for j in rng.choice(n, min(40, n), replace=False):
        start = time.perf_counter()
        scores = x @ x[j]
        scores[j] = -1
        exact = set(np.argsort(-scores)[:5] + 1)
        timings.append(1000 * (time.perf_counter() - start))
        recall.append(len(exact.intersection(i for i, s in matches[ids[j]][:5])) / 5)
    metrics = dict(
        synthetic=True,
        n=n,
        dimension=dimension,
        index=label,
        bytes=x.nbytes,
        matrixSeconds=built - t,
        neighborsSeconds=finished - built,
        recallAt5=float(np.mean(recall)),
        queryMs=np.percentile(timings, [50, 95]).tolist(),
        cpuSeconds=time.process_time(),
        rssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    print(json.dumps(metrics), flush=True)
    save(root / "metrics.json", metrics)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("dimension", type=int)
    cli.add_argument("--size", type=int, default=40540)
    args = cli.parse_args()
    benchmark(args.root, args.size, args.dimension)
