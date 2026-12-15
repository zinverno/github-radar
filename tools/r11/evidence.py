"""Recompute the aggregate release from public ID-level decisions, without raw documents."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import save
from tools.r11.analysis import NAMES, stats
from tools.r11.publish import tag_ai

FIELDS = (
    "id a b stars language vector role status tools tagAI tags tasks source pairs similar".split()
)


def evaluate(rows):
    by_id = {x["id"]: x for x in rows}
    evaluated = set()
    queries = []
    # Restrict the comparison to queries with five observed neighbors under both methods.
    for k in [*NAMES, *NAMES]:
        if len(queries) == 30:
            break
        for r in rows:
            if k not in r["tasks"] or r["id"] in evaluated or len(r["similar"]) < 5:
                continue
            tags = set(r["tags"])
            if not tags:
                continue
            same = [
                (len(tags & set(z["tags"])) / len(tags | set(z["tags"])), z["id"])
                for z in rows
                if z["id"] != r["id"] and not tags.isdisjoint(z["tags"])
            ]
            if len(same) < 5:
                continue
            evaluated.add(r["id"])

            def check(i):
                y = by_id[i]
                return dict(
                    id=i,
                    task=k in y["tasks"],
                    no_shared_tags=tags.isdisjoint(y["tags"]),
                    cross_language=bool(
                        r["language"] and y["language"] and r["language"] != y["language"]
                    ),
                )

            ranked = sorted(same, key=lambda p: (-p[0], p[1]))
            queries.append(
                dict(
                    query=r["id"],
                    task=k,
                    text=[check(i) for i, _ in r["similar"][:5]],
                    tags=[check(i) for _, i in ranked[:5]],
                )
            )
            break

    def totals(mode):
        cases = [v for q in queries for v in q[mode]]
        return dict(
            n=len(cases),
            **{k: sum(v[k] for v in cases) for k in ("task", "no_shared_tags", "cross_language")},
        )

    supporting = [(r, k.split("/")) for r in rows for k in r["pairs"]]
    return dict(
        queries=queries,
        text=totals("text"),
        tags=totals("tags"),
        pairs=len(supporting),
        distinct_lines=sum(r["tasks"][a] != r["tasks"][b] for r, (a, b) in supporting),
    )


def verify(data):
    rows = data["records"]
    counts = data["summary"]
    if len({r["id"] for r in rows}) != len(rows) or len(rows) != counts["union"]:
        raise ValueError("duplicate or missing ID")
    for k in ("a", "b"):
        members = sorted((r for r in rows if r[k]), key=lambda r: r[k])
        if [r[k] for r in members] != list(range(1, counts[k] + 1)):
            raise ValueError("rank gap")
        if k == "a" and members != sorted(members, key=lambda r: (-r["stars"], r["id"])):
            raise ValueError("ranking changed")
        if json.loads(json.dumps(stats(members))) != counts["statistics"][k]:
            raise ValueError("changed aggregate")
    if sum(bool(r["a"] and r["b"]) for r in rows) != counts["both"]:
        raise ValueError("overlap")
    a = {r["id"] for r in rows if r["a"]}
    b = {r["id"] for r in rows if r["b"]}
    baseline = set(data["baseline"])
    if (
        len(baseline) != len(data["baseline"])
        or len(baseline & a) != counts["baseline"]
        or len(b - baseline) != counts["changed"]
    ):
        raise ValueError("changed control cohort")
    edges = set()
    for r in rows:
        if tag_ai(r["tags"]) != r["tagAI"]:
            raise ValueError("taxonomy drift")
        for i, score in r["similar"]:
            if i == r["id"] or (i not in a and i not in b) or not 0.14 <= score <= 0.985:
                raise ValueError("invalid edge")
            if r["a"] and i in b:
                edges.add(tuple(sorted((r["id"], i))))
    if len(edges) != counts["semanticAcross"]:
        raise ValueError("changed cross-cohort count")
    return evaluate(rows)


def pilot(root):
    """Freeze a review set without sending any documents to a provider."""
    rev = json.loads((root / "public/preview.json").read_bytes())["version"]
    data = json.loads((root / "public" / (rev + ".json")).read_bytes())
    examples = []
    with closing(
        sqlite3.connect((root / "store.db").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        for r in data["records"]:
            if r["status"] not in ("author", "synthetic", "insufficient"):
                continue
            i = r["id"]
            detail = data["details"][str(i)]
            doc = db.execute(
                "select data from document where id=? and source=? and sha=?",
                (i, r["source"], detail["commit"] or ""),
            ).fetchone()
            lines = json.loads(doc[0]).get("lines", [])
            examples.append(
                dict(
                    id=i,
                    source=r["source"],
                    status=r["status"],
                    language=detail["readmeLanguage"],
                    length=sum(len(s.encode()) for _, s in lines),
                    untagged=not r["tags"],
                    mixed=len(r["tasks"]) >= 3,
                )
            )
    examples.sort(key=lambda r: hashlib.sha256(f"R11-pilot/{r['id']}".encode()).digest())
    chosen = {}

    def take(reason, count, predicate):
        for r in examples:
            i = r["id"]
            if count == 0 or len(chosen) == 100:
                break
            if i not in chosen and predicate(r):
                chosen[i] = dict(**r, reason=reason)
                count -= 1

    take("code", 5, lambda r: r["status"] == "synthetic")
    take("abstention", 4, lambda r: r["status"] == "insufficient")
    examples = [r for r in examples if r["status"] == "author"]
    for language in ("ru", "zh", "ja", "ko", "es", "en", "fr", "de"):
        take("language", 4, lambda r: r["language"] == language)
    take("short", 12, lambda r: r["length"] <= 800)
    take("long", 12, lambda r: r["length"] >= 14000)
    take("no-topics", 12, lambda r: r["untagged"])
    take("mixed", 12, lambda r: r["mixed"])
    take("control", 100, lambda r: True)
    if len(chosen) != 100:
        raise ValueError("insufficient pilot coverage")
    return dict(revision=rev, provider_calls=0, cases=list(chosen.values()))


def export(root, target):
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    pointer = json.loads((root / "public/preview.json").read_bytes())["version"]
    projection = json.loads((root / "public" / f"{pointer}.json").read_bytes())
    selection = json.loads((root / "selection.json").read_bytes())
    data = dict(
        revision=pointer,
        summary=projection["summary"],
        baseline=selection["baseline"],
        records=[{k: x[k] for k in FIELDS} for x in projection["records"]],
    )
    for r in data["records"]:
        d = projection["details"][str(r["id"])]
        r.update({k: d[k] for k in ("observed", "created", "commit", "blob", "reason")})
        for pair in r["pairs"]:
            a, b = pair.split("/")
            if any(str(r["tasks"][t]) not in d["lines"] for t in (a, b)):
                raise ValueError("missing source witness")
    results = verify(data)
    save(target / "records.json", data)
    save(target / "evaluation.json", results)
    save(target / "summary.json", data["summary"])
    files = ("records.json", "evaluation.json", "summary.json")
    (target / "SHA256SUMS").write_text(
        "".join(
            hashlib.sha256((target / p).read_bytes()).hexdigest() + "  " + p + "\n" for p in files
        )
    )
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("package", type=Path)
    p.add_argument("--export", type=Path)
    p.add_argument("--pilot-from", type=Path)
    a = p.parse_args()
    if a.pilot_from:
        save(a.package, pilot(a.pilot_from))
        result = dict(prepared=100, provider_calls=0)
    elif a.export:
        result = export(a.export, a.package)
    else:
        for line in (a.package / "SHA256SUMS").read_text().splitlines():
            h, name = line.split()
            if hashlib.sha256((a.package / name).read_bytes()).hexdigest() != h:
                raise ValueError("checksum")
        source = json.loads((a.package / "records.json").read_bytes())
        result = verify(source)
        if source["summary"] != json.loads(
            (a.package / "summary.json").read_bytes()
        ) or result != json.loads((a.package / "evaluation.json").read_bytes()):
            raise ValueError("replay changed")
    print({k: v for k, v in result.items() if k != "queries"})
