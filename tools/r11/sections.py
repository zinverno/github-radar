"""Offline long-text control on the frozen review subset. No paid inference."""

import json
import math
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from heapq import nlargest
from pathlib import Path

from tools.r11.analysis import VECTOR, content, terms, vectors
from tools.r11.publish import read_projection


def sections(lines, cap=3500):
    """Use a conservative UTF-8 byte budget and break near short section headings."""
    chunk = []
    used = 0
    for n, line in lines:
        size = len(line.encode()) + 1
        if size > cap:
            raise ValueError("line exceeds budget")
        heading = len(line) < 60 and not line.endswith((".", "。")) and len(line.split()) <= 6
        if chunk and (used + size > cap or (used > cap // 2 and heading)):
            yield chunk
            used = 0
            chunk = []
        chunk.append([n, line])
        used += size
    if chunk:
        yield chunk


def aggregate(lines, reference):
    chunks = list(sections(lines))
    parts = {j: dict(terms(c).most_common(120)) for j, c in enumerate(chunks)}
    total = Counter()
    for j, vector in vectors(parts, reference).items():
        weight = sum(len(s.encode()) for _, s in chunks[j])
        for token, v in vector.items():
            total[token] += v * weight
    norm = math.hypot(*total.values())
    return {t: v / norm for t, v in total.items()} if norm else {}


def compare(root, manifest):
    rev = manifest["revision"]
    data, _ = read_projection(root)
    if data["version"] != rev or data["summary"]["index"] != VECTOR:
        raise ValueError("different index")
    sample = {x["id"]: x for x in manifest["cases"] if x["reason"] == "long"}
    rows = {r["id"]: r for r in data["records"]}
    df = Counter()
    docs = {}
    counts = {}
    with closing(
        sqlite3.connect((root / "store.db").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        for i, r in rows.items():
            if r["status"] not in ("author", "synthetic"):
                continue
            doc = db.execute(
                "select data from document where id=? and source=? and sha=?",
                (i, r["source"], data["details"][str(i)]["commit"] or ""),
            ).fetchone()
            lines = content(json.loads(doc[0])["lines"])
            if lines:
                counts[i] = dict(terms(lines).most_common(120))
                df.update(counts[i].keys())
            if i in sample:
                if sample[i]["source"] != r["source"]:
                    raise ValueError("changed source")
                docs[i] = lines
    reference = (df, len(counts))
    vec = vectors(counts, reference)

    def ranking(i, query):
        scores = []
        for j, v in vec.items():
            if j != i:
                s = sum(x * query.get(w, 0) for w, x in v.items())
                if 0.14 <= s < 0.985:
                    scores.append((round(s, 5), -j))
        return [-j for _, j in nlargest(5, scores)]

    cases = []
    for i, lines in docs.items():
        first = ranking(i, vec[i])
        if first != [j for j, _ in rows[i]["similar"][:5]]:
            raise ValueError("baseline neighbors changed")
        second = ranking(i, aggregate(lines, reference))
        cases.append(dict(id=i, whole=first, sections=second, shared=len(set(first) & set(second))))
    if len(cases) != len(sample) or not cases:
        raise ValueError("incomplete sample")
    return dict(
        revision=rev,
        index=VECTOR,
        cases=cases,
        **{k: sum(len(case[k]) for case in cases) for k in ("whole", "sections")},
        shared=sum(c["shared"] for c in cases),
    )


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_bytes()))))
