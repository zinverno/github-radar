"""Replay both R08 selections and account for every attempted GitHub call offline."""

import csv
import hashlib
from collections import Counter
from math import ceil
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name, stage):
    with (HERE / f"{name}.csv").open(encoding="utf-8", newline="") as src:
        return [r for r in csv.DictReader(src) if int(r["stage"]) == stage]


def verify(stage, slots, seen, cap):
    added = {r["github_id"]: r for r in read("catalog", stage)}
    assert len(added) == sum(slots)
    candidates = read("candidates", stage)
    searches = read("queries", stage)
    assert len(searches) == 20 and len(candidates) == sum(int(q["returned"]) for q in searches)
    selected = set()
    for i, q in enumerate(searches):
        band = i % 4
        quota = ceil(slots[band] / (5 - i // 4))
        rows = [r for r in candidates if int(r["query_no"]) == i + 1]
        assert len(rows) == int(q["returned"]) <= 100
        assert int(q["excluded"]) == 0
        order = [hashlib.sha256(("Radar-R08-v1/" + r["github_id"]).encode()).digest() for r in rows]
        assert order == sorted(order)
        for r in rows:
            gid = r["github_id"]
            reason = "duplicate" if gid in seen else "selected" if quota else "quota"
            assert reason == r["decision"]
            if reason == "selected":
                assert q["query"].split()[0] == "topic:" + added[gid]["discovered_by"]
                assert sum(int(added[gid]["stars"]) >= v for v in (100, 1000, 10000)) == band
                selected.add(gid)
                seen.add(gid)
                slots[band] -= 1
                quota -= 1
        counts = Counter(r["decision"] for r in rows)
        assert all(counts[k] == int(q[k]) for k in ("selected", "duplicate", "quota"))
    assert not any(slots) and selected == added.keys() and len(seen) == stage
    attempts = read("requests", stage)
    assert len(attempts) <= cap and all(r["status"] == "200" for r in attempts)
    assert [int(r["attempt"]) for r in attempts] == list(range(1, len(attempts) + 1))
    assert Counter(r["endpoint"] for r in attempts) == {
        "/user": 1,
        "/rate_limit": 2,
        "/search/repositories": 20,
        "/repos/{owner}/{repo}": len(added),
    }
    print(f"{stage} repositories, {len(attempts)}/{cap} HTTP attempts")
    return len(attempts)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to keep validation enabled")
    original = {r["github_id"] for r in read("catalog", 87)}
    assert len(original) == 87
    total = verify(250, [47, 55, 49, 12], original, 233)
    total += verify(500, [72, 83, 76, 19], original, 320)
    assert total == 459 <= 553
