"""Sparse offline stress, deterministic synthetic inputs. Never sends a request."""

import json
import math
import random
import resource
import statistics
import sys
import time
from heapq import nlargest
from pathlib import Path

from tools.r11.analysis import DIM, neighbors


def run(root):
    rng = random.Random(11)
    start = time.monotonic()
    cpu = time.process_time()
    vectors = {}
    for i in range(40540):
        v = {w: 1 / 6 for w in rng.sample(range(100000, DIM), 26)}
        v.update({10 * (i // 20) + k: 1 / 6 for k in range(10)})
        vectors[i] = v
    built = time.monotonic()
    nn = neighbors(vectors)
    elapsed = time.monotonic() - built
    build_cpu = time.process_time() - cpu
    times = []
    controls = []
    for i in rng.sample(range(len(vectors)), 30):
        before = time.monotonic()
        v = vectors[i]
        exact = nlargest(
            12,
            (
                (round(sum(s * v.get(w, 0) for w, s in u.items()), 5), -j)
                for j, u in vectors.items()
                if i != j
            ),
        )
        controls.append([[-j, s] for s, j in exact if 0.14 <= s < 0.985] == nn[i])
        times.append(1000 * (time.monotonic() - before))
    if not all(controls):
        raise ValueError("control mismatch")
    blob = root / "synthetic.json"
    blob.write_text(json.dumps(nn, separators=(",", ":")))
    result = dict(
        a=20270,
        b=20270,
        unique=40540,
        synthetic=True,
        dimension=DIM,
        nonzero=36,
        build_seconds=elapsed,
        cpu_seconds=build_cpu,
        vector_seconds=built - start,
        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        disk_graph_bytes=blob.stat().st_size,
        exact_controls=sum(controls),
        exact_p50_ms=statistics.median(times),
        exact_p95_ms=sorted(times)[28],
    )
    print(json.dumps(result, indent=2))
    if not math.isfinite(elapsed):
        raise ValueError()


if __name__ == "__main__":
    run(Path(sys.argv[1]))
