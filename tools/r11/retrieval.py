"""Blind pooled relevance judgments on a fixed sample, including empty results."""

import json
import math
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import save
from tools.r11.analysis import neighbors, terms, vectors
from tools.r11.plan import binding, read_doc
from tools.r11.pricing import CONFIG
from tools.r11.publish import key
from tools.r11.registry import lookup

SEED = "R11.1/text-evaluation/1"


def prepare(root, original):
    import numpy as np

    manifest = json.loads((root / "pilot.json").read_bytes())
    probe = json.loads((root / "probe.json").read_bytes())
    cfg = dict(**CONFIG, dimensions=probe["dimensions"])
    ids = sorted(
        (r["id"] for r in manifest["cases"] if r["new"] in ("author", "synthetic")),
        key=lambda i: key([SEED, i]),
    )
    queries = ids[:30]
    docs = {i: read_doc(root, i) for i in ids}
    with closing(sqlite3.connect(root / "state/store.db")) as db:
        dense = np.array(
            [lookup(db, i, docs[i], "embedding", cfg)[0] for i in ids], dtype=np.float32
        )
    sparse = neighbors(
        vectors({i: dict(terms(d["lines"]).most_common(120)) for i, d in docs.items()})
    )
    rows = {r["id"]: r for r in json.loads((original / "union.json").read_bytes())}
    tags = {i: set(rows[i]["tags"]) for i in ids}
    pool = {}
    ratings = {}
    for j, i in enumerate(ids[:45]):
        scores = dense @ dense[j]
        ordered = sorted(
            (
                (other, round(float(scores[n]), 6))
                for n, other in enumerate(ids)
                if other != i and docs[i]["source"] != docs[other]["source"]
            ),
            key=lambda x: (-x[1], x[0]),
        )[:12]
        by_tags = sorted(
            (
                (k, len(t & tags[i]) / len(t | tags[i]))
                for k, t in tags.items()
                if k != i and t & tags[i]
            ),
            key=lambda x: (-x[1], x[0]),
        )[:5]
        results = dict(dense=ordered, sparse=sparse.get(i, [])[:5], tags=by_tags)
        union = {v for ranked in results.values() for v, _ in ranked[:5]}
        pool[i] = sorted(union, key=lambda k: key([SEED, i, k]))
        ratings[i] = results
    save(root / "blind.json", dict(seed=SEED, queries=queries, calibration=ids[30:45], pool=pool))
    save(
        root / "ranked.json",
        dict(
            binding=binding(),
            pilot=key(manifest),
            results=ratings,
            tags={i: sorted(tags[i]) for i in ids},
            languages={i: rows[i]["language"] for i in ids},
        ),
    )


def evaluate(root, scores, threshold, duplicate):
    panel = json.loads((root / "blind.json").read_bytes())
    ranks = json.loads((root / "ranked.json").read_bytes())
    if ranks["binding"] != binding() or scores["panel"] != key(panel):
        raise ValueError("unbound relevance judgments")

    def gain(labels):
        return sum((2**v - 1) / math.log2(j + 2) for j, v in enumerate(labels[:5]))

    report = {}
    for method in ("dense", "sparse", "tags"):
        rows = []
        for i in map(str, panel["queries"]):
            grades = dict(zip(panel["pool"][i], scores["grades"][i], strict=True))
            if any(type(x) is not int or x not in (0, 1, 2) for x in grades.values()):
                raise ValueError("unjudged pair")
            ideal = gain(sorted(grades.values(), reverse=True))
            ranked = ranks["results"][i][method][:5]
            chosen = [j for j, s in ranked if method != "dense" or threshold <= s < duplicate]
            hits = [grades[j] for j in chosen]
            rows.append(
                dict(
                    id=int(i),
                    hits=hits,
                    ids=chosen,
                    ndcg=gain(hits) / ideal if ideal else None,
                    abstained=not chosen,
                    noOverlap=sum(
                        not set(ranks["tags"][i]).intersection(ranks["tags"][str(j)])
                        for j in chosen
                    ),
                    crossLanguage=sum(
                        bool(
                            ranks["languages"][i]
                            and ranks["languages"][str(j)]
                            and ranks["languages"][i] != ranks["languages"][str(j)]
                        )
                        for j in chosen
                    ),
                )
            )
        defined = [r["ndcg"] for r in rows if r["ndcg"] is not None]
        if not defined:
            raise ValueError("no comparable queries")
        report[method] = dict(
            ndcg=sum(defined) / len(defined),
            comparable=len(defined),
            filled=sum(len(r["ids"]) for r in rows),
            same=sum(r["hits"].count(2) for r in rows),
            noMatch=len(rows) - len(defined),
            abstained=sum(r["abstained"] and r["ndcg"] is None for r in rows),
            noOverlap=sum(r["noOverlap"] for r in rows),
            crossLanguage=sum(r["crossLanguage"] for r in rows),
            rows=rows,
        )
    return report


if __name__ == "__main__":
    os.umask(0o077)
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
