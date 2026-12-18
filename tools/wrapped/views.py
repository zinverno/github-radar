"""Offline projections of the frozen R10 ranking, with no collection or re-ranking."""

import csv
import hashlib
import json
import sys
from collections import Counter
from itertools import accumulate
from pathlib import Path
from statistics import median

WEB = Path(__file__).resolve().parents[2] / "web/src/wrapped"
ENDS = (10, 100, 1000, 2027)
# These frozen positions retain their statistical weight, with identity withdrawn.
WITHHELD_RANKS = {252, 412, 585, 855, 1223, 1385, 1601}


def checked(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected R10 input {path.name}")
    return data.decode()


def write(name, data):
    (WEB / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")


def frequencies(rows, key):
    return Counter(
        t for r in rows for t in (set(r[key].split()) if key in ("raw", "normalized") else [r[key]])
    )


def compare(rows, ref, key):
    counts, base = frequencies(rows, key), frequencies(ref, key)

    def place(table, term):
        return 1 + sum(n > table[term] for n in table.values()) if term in table else None

    return [
        dict(
            name=name,
            n=counts[name],
            base=base[name],
            rank=place(counts, name),
            before=place(base, name),
        )
        for name in sorted(counts, key=lambda x: (-counts[x], x))[:5]
    ]


def merged_example(rows):
    raw = frequencies(rows, "raw")
    merged = frequencies(rows, "normalized")
    # Largest net gain after collapsing aliases within each project.
    gain = merged - raw
    if not gain:
        return None
    name = min(gain, key=lambda x: (-gain[x], x))
    return dict(name=name, raw=raw[name], normalized=merged[name])


def project(rows, study):
    n = len(rows)
    stars = sorted(int(r["stars"]) for r in rows)
    sums = [0, *accumulate(stars)]
    total = sum(stars)
    groups = []
    for bands in (False, True):
        start = 1
        for end in ENDS:
            subset = [r for r in rows if start <= int(r["rank"]) <= end]
            ref = rows if len(subset) != n else [r for r in rows if int(r["rank"]) <= 100]
            counts = Counter(r["ai"] for r in subset)
            groups.append(
                dict(
                    start=start,
                    end=end,
                    n=len(subset),
                    refN=len(ref),
                    ai=counts["AI"],
                    other=counts["other"],
                    ambiguous=counts["ambiguous"],
                    unknown=counts["unknown"],
                    untagged=sum(not r["raw"].strip() for r in subset if r["ai"] == "unknown"),
                    stars=sum(int(r["stars"]) for r in subset),
                    merged=merged_example(subset),
                    **{k: compare(subset, ref, k) for k in ("raw", "normalized", "language")},
                )
            )
            if bands:
                start = end + 1
    tags = [set(r["raw"].split()) for r in rows]
    pairs = []
    for p in study["pairs"]:
        a, b = p["a"], p["b"]
        na, nb = sum(a in t for t in tags), sum(b in t for t in tags)
        joint = sum({a, b} <= t for t in tags)
        pairs.append(
            dict(
                a=a,
                b=b,
                na=na,
                nb=nb,
                joint=joint,
                lift=joint * n / (na * nb) if na and nb else None,
            )
        )

    def top(name):
        c = frequencies(rows, name)
        return [dict(name=k, n=c[k]) for k in sorted(c, key=lambda x: (-c[x], x))[:6]]

    return dict(
        n=n,
        total=total,
        median=median(stars),
        groups=groups,
        pairs=pairs,
        languages=top("language"),
        licenses=top("license"),
        osi=sum(int(r["osi"]) for r in rows),
        missing=frequencies(rows, "language")["Unknown"],
        created=[sum(int(r["created"][5:7]) == m for r in rows) for m in range(1, 13)],
        leaders=[
            dict(
                name=r["name"],
                id=int(r["github_id"]),
                local=int(r["radar_id"] or 0),
                rank=int(r["rank"]),
                stars=int(r["stars"]),
            )
            for r in rows
            if int(r["rank"]) <= 10
        ],
        gini=sum((2 * i - n - 1) * v for i, v in enumerate(stars, 1)) / (n * total),
        hhi=sum(v * v for v in stars) / total**2,
        curve=[
            dict(x=i / n, y=sums[i] / total)
            for i in sorted(set(range(0, n, 20)) | set(range(n - 19, n + 1)))
        ],
    )


def main(root):
    raw = checked(
        root / "data/ranking-2026.csv",
        "5b554c7aa348bbf36272267595b2306685ff831fa05ace4d3fdd3ad0857ac120",
    )
    taxonomy = json.loads(
        checked(
            root / "taxonomy.json",
            "80fb89b03868719bde317d6dcbcce7185c4008b04b7e5f7096906e043ed26689",
        )
    )
    rows = list(csv.DictReader(raw.splitlines()))
    records = json.loads((WEB / "records.json").read_text())
    study = json.loads((WEB / "study.json").read_text())
    ids = [int(r["github_id"]) for r in rows]
    assert len(set(ids)) == len(rows) == 2027
    for i, (r, item) in enumerate(zip(rows, records, strict=True), 1):
        assert int(r["rank"]) == item["rank"] == i and int(r["stars"]) == item["stars"]
        assert all(r[k] == item[k] for k in ("ai", "language", "license"))
        assert item["name"] == ("" if i in WITHHELD_RANKS else r["name"])
        assert r["raw"] == item["tags"] and r["created"][:10] == item["created"]
        assert int(r["osi"]) == item["osi"]
        assert set(r["normalized"].split()) == {
            taxonomy["aliases"].get(t, t) for t in r["raw"].split()
        }
    all_rows = project(rows, study)
    assert all_rows["total"] == study["depths"][-1]["total"]
    write(
        "comparison.json",
        dict(all=all_rows, filtered=project([r for r in rows if r["ai"] != "AI"], study)),
    )
    write("taxonomy.json", taxonomy)
    write("ids.json", [None if i in WITHHELD_RANKS else v for i, v in enumerate(ids, 1)])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
