"""Portable R11.1 aggregate verifier. Run inside the extracted review archive."""

import hashlib
import json
import math
from collections import Counter
from pathlib import Path


def summarize(rows):
    results = {}
    for group in ("a", "b", "all"):
        cohort = [r for r in rows if group == "all" or r[group]]
        old = [r for r in cohort if r["status"] == "author"]
        new = [r for r in cohort if r["new"] == "author"]
        by_id = {}
        for r in old:
            by_id.setdefault(r["role"], Counter())[r["result"]] += 1
        results[group] = dict(
            n=len(cohort),
            prior=Counter(r["role"] for r in old),
            current=Counter(r["result"] for r in new),
            transitions=by_id,
            sources=Counter(r["new"] for r in cohort),
            synthetic=Counter(r["result"] for r in cohort if r["new"] == "synthetic"),
            vectors=sum(r["vector"] for r in cohort),
            statuses=Counter(r["result"] for r in cohort),
            paired=Counter(r["role"] + "->" + r["result"] for r in old if r["analysis"] == "ok"),
        )
    return results


def verify(root):
    for line in (root / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split("  ", 1)
        p = root / name
        if (
            not p.resolve().is_relative_to(root.resolve())
            or hashlib.sha256(p.read_bytes()).hexdigest() != sha
        ):
            raise ValueError("archive mismatch")

    def read(name):
        return json.loads((root / (name + ".json")).read_bytes())

    rows = read("catalog")
    a, b = ({r["id"] for r in rows if r[k]} for k in ("a", "b"))
    if (len(a), len(b), len(a & b), len(a | b), len(rows)) != (3000, 3000, 213, 5787, 5787):
        raise ValueError("frozen population changed")
    if summarize(rows) != read("statistics"):
        raise ValueError("aggregate mismatch")
    projection = read("projection")
    counts = projection["summary"]
    public = [r for r in rows if r["result"] != "withdrawn"]
    for k in ("a", "b", "all"):
        sample = [r for r in public if k == "all" or r[k]]
        totals = counts["statistics"][k]
        if (
            totals["n"] != len(sample)
            or totals["vectors"] != sum(r["vector"] for r in sample)
            or totals["sources"] != Counter(r["new"] for r in sample)
        ):
            raise ValueError("public coverage mismatch")
    gate = read("quality")
    cases = {r["id"]: r["role"] for r in gate["heldout"]["decisions"]}
    panel = read("assessment")
    count = Counter((k["role"], cases[k["id"]]) for k in panel if k["role"] != "unknown")
    if len(cases) != len(panel) or len(cases) < 60:
        raise ValueError("control sample mismatch")
    for truth, expected in gate["role"]["matrix"].items():
        if any(count[truth, answer] != v for answer, v in expected.items()):
            raise ValueError("control mismatch")
    correct = sum(v for (y, x), v in count.items() if y == x)
    if not math.isclose(correct / count.total(), gate["role"]["accuracy"]):
        raise ValueError("accuracy mismatch")
    cost = sum(x["paid"] + x["held"] for x in read("accounting")["groups"].values())
    if (
        gate["passed"] != all(gate["checks"].values())
        or gate["costUpper"] != cost
        or cost > 50000000
        or counts["binding"] != gate["binding"]
        or counts["dimensions"] != gate["dimensions"]
        or projection["version"] != read("api")["version"]
    ):
        raise ValueError("admission mismatch")
    for row in read("retrieval").values():
        scores = [r["ndcg"] for r in row["rows"] if r["ndcg"] is not None]
        if (
            len({r["id"] for r in row["rows"]}) < 30
            or not math.isclose(sum(scores) / len(scores), row["ndcg"])
            or sum(r["hits"].count(2) for r in row["rows"]) != row["same"]
        ):
            raise ValueError("retrieval mismatch")
    ranking = read("ranks")
    for field in ("firstRanks", "secondRanks"):
        batch = ranking[field]
        if (
            len(batch) < 3000
            or batch[2999][1] != ranking["firstCut"]
            or sorted(batch, key=lambda r: (-r[1], r[0])) != batch
            or len({i for i, _ in batch}) != len(batch)
        ):
            raise ValueError("rank mismatch")
    if {r[0] for r in ranking["firstRanks"][:3000]} != {
        r[0] for r in ranking["secondRanks"][:3000]
    }:
        raise ValueError("rank drift")
    first, second = read("timers")
    if (
        first["end"] >= second["start"]
        or first["revision"] != second["previous"]
        or first["revision"] == second["revision"]
        or any(x["paid"] or x["active"] for x in (first, second))
    ):
        raise ValueError("timer mismatch")
    print("Verified", len(rows), "IDs.", len(cases), "controls. Admission", gate["passed"])


if __name__ == "__main__":
    verify(Path(__file__).parent)
