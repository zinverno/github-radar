"""Build the read-only projection outside the web process and switch by digest."""

import argparse
import hashlib
import json
import os
import tomllib
from collections import Counter
from pathlib import Path

from tools.r11.acquire import now, save
from tools.r11.analysis import (
    DIM,
    MODEL,
    NAMES,
    VECTOR,
    analyze,
    content,
    neighbors,
    pairs,
    stats,
    terms,
    vectors,
)
from tools.r11.cohorts import compose, connect, edition, observe

TAXONOMY = json.loads(Path("web/src/wrapped/taxonomy.json").read_bytes())


def tag_ai(tags):
    return bool(
        {TAXONOMY["aliases"].get(t, t) for t in tags} & set(TAXONOMY["categories"]["AI"].split())
    )


def key(data):
    h = hashlib.sha256()
    for part in json.JSONEncoder(sort_keys=True, separators=(",", ":")).iterencode(data):
        h.update(part.encode())
    return h.hexdigest()


def withdrawals(target, db):
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = target / "revoked.json"
    # A restored database must never roll back a later takedown.
    denied = set(json.loads(path.read_bytes())) if path.exists() else set()
    denied.update(i for (i,) in db.execute("select id from project where hidden=1"))
    save(path, sorted(denied))
    return denied


def publish(root, db, selection, rows, docs, config, preview=False):
    target = Path(root) / "public"
    if not withdrawals(target, db).isdisjoint(rows):
        raise ValueError("revoked identity")
    a, b = ({i: n for n, i in enumerate(selection[k], 1)} for k in ("a", "b"))
    if len(rows) != len(set(a) | set(b)) or set(rows) != set(a) | set(b):
        raise ValueError("invalid union")
    meta = selection["summary"]
    if not preview and (meta["gaps"] or len(a) != config["size"] or len(b) != config["size"]):
        raise ValueError("incomplete coverage")
    records = {}
    texts = {}
    details = {}
    created = now()
    with db:
        observe(db, rows.values())
        for i, row in rows.items():
            if (
                row.get("hidden")
                or db.execute("select hidden from project where id=?", (i,)).fetchone()[0]
            ):
                raise ValueError("hidden identity")
            d = docs.get(i, dict(status="pending"))
            if isinstance(d, Path):
                d = json.loads(d.read_bytes())
            if d["status"] == "unavailable":
                raise ValueError("unavailable source")
            lines = content(d.get("lines", []))
            source = key([d.get("cleaner"), d["status"], lines])
            db.execute(
                "insert or ignore into document values(?,?,?,?)",
                (i, source, d.get("commit", ""), json.dumps(d, ensure_ascii=False)),
            )
            cache = key([MODEL, source])
            cached = db.execute(
                "select data from artifact where id=? and operation='analysis' and cache_key=?",
                (i, cache),
            ).fetchone()
            result = json.loads(cached[0]) if cached else analyze(lines)
            if lines:
                if not cached:
                    db.execute(
                        "insert into artifact values(?,?,?,?,?,?,?)",
                        (i, "analysis", cache, MODEL, 0, json.dumps(result), created),
                    )
                texts[i] = dict(terms(lines).most_common(120))
            tasks = result["tasks"]
            tags = row["tags"]
            entry = dict(
                id=i,
                name=row["name"],
                stars=row["stars"],
                language=row["language"],
                a=a.get(i),
                b=b.get(i),
                status=d["status"],
                role=result["role"],
                tools=result["tools"],
                tasks=tasks,
                tagAI=tag_ai(tags),
                tags=tags,
                source=source,
                area=next(iter(tasks), "unclassified"),
                intro=result["intro"][1] if result["intro"] else None,
            )
            records[i] = entry
            if d["status"] == "synthetic":
                entry["intro"] = None
            nums = set(tasks.values()) | set(result["evidence"].values())
            if result["intro"]:
                nums.add(result["intro"][0])
            details[i] = dict(
                commit=d.get("commit"),
                path=d.get("path"),
                blob=d.get("blob"),
                readmeLanguage=d.get("language"),
                observed=row["observed"],
                created=row["created"],
                evidence=result["evidence"],
                product=result["product"],
                tech=result["tech"],
                lines={str(n): s for n, s in lines if n in nums} if d["status"] == "author" else {},
                reason=selection["reasons"].get(i) if i in b else None,
            )
        vs = vectors(texts)
        del texts
        for i, v in vs.items():
            db.execute(
                "insert or ignore into artifact values(?,?,?,?,?,?,?)",
                (
                    i,
                    "vector",
                    key([VECTOR, records[i]["source"], v]),
                    VECTOR,
                    DIM,
                    json.dumps(v),
                    created,
                ),
            )
        nn = neighbors(vs)
        labels = {}
        for i in sorted(vs, key=lambda x: (-len(nn[x]), x)):
            if i in labels:
                continue
            labels[i] = i
            for j, score in nn[i]:
                if score >= 0.18:
                    labels.setdefault(j, i)
        for i, r in records.items():
            r["cluster"] = labels.get(i)
            r["vector"] = i in vs
            r["pairs"] = pairs(r["tasks"]) if r["status"] == "author" else []
            r["similar"] = nn.get(i, [])
            if r["area"] == "unclassified" and r["similar"]:
                r["nearArea"] = next(
                    (
                        records[j]["area"]
                        for j, _ in r["similar"]
                        if records[j]["area"] != "unclassified"
                    ),
                    None,
                )
        summary = {
            **meta,
            "analysis": MODEL,
            "index": VECTOR,
            "rules": config["rules"],
            "preview": preview,
            "statistics": {k: stats([records[i] for i in ids]) for k, ids in [("a", a), ("b", b)]},
            "semanticAcross": len(
                {tuple(sorted((i, j))) for i in a for j, _ in nn.get(i, []) if j in b}
            ),
        }
        version = key([summary, records, details, NAMES, "layout-1"])
        edition(db, version, config["rules"], selection)
    titles = NAMES | {"unclassified": ["Без подтверждённой задачи", "Unclassified"]}
    pages = {}
    for group in ("a", "b", "both", "all"):
        chosen = [
            x
            for x in records.values()
            if group == "all" or (x["a"] and x["b"] if group == "both" else x[group])
        ]
        counts = Counter(k for x in chosen for k in (list(x["tasks"]) or ["unclassified"]))
        joint = Counter(pair for x in chosen for pair in x["pairs"])
        # Fixed slots keep positions stable across changing membership.
        positions = {
            t: [110 + 220 * (j % 5) + 26 * ((j // 5) % 2), 65 + 122 * (j // 5)]
            for j, t in enumerate(titles)
        }
        pages[group] = dict(
            areas=counts.most_common(), pairs=joint.most_common(24), positions=positions
        )
    projection = dict(
        version=version,
        summary=summary,
        titles=titles,
        pages=pages,
        records=list(records.values()),
        details=details,
    )
    save(target / (version + ".json"), projection)
    # The preview pointer is never read by the normal production mount.
    save(target / ("preview.json" if preview else "active.json"), dict(version=version))
    return version


def assemble(root, config, preview=False, previous=(), dbpath=None):
    root = Path(root)
    docs = {}
    blocked = root / "hidden.json"
    hidden = set(json.loads(blocked.read_bytes())) if blocked.exists() else set()
    for folder in ("docs", "leftdocs", "docs2", "more"):
        for p in (root / folder).glob("[0-9]*.json"):
            d = json.loads(p.read_bytes())
            docs[d["id"]] = p
            if d["status"] == "unavailable":
                hidden.add(d["id"])

    db = connect(dbpath or root / "store.db")
    with db:
        for folder in ("core/fresh.json", "b/reserve.json", "a/top.json"):
            snapshot = json.loads((root / folder).read_bytes())
            observe(db, snapshot if isinstance(snapshot, list) else snapshot["rows"])
        db.executemany(
            "insert into project values(?,1) on conflict(id) do update set hidden=1",
            [(i,) for i in hidden],
        )
    try:
        hidden = withdrawals(Path(dbpath).parent / "public" if dbpath else root / "public", db)
        save(blocked, sorted(hidden))
        selection, rows = compose(root, config["size"], previous, config["rotation"])
        ver = publish(root, db, selection, rows, docs, config, preview)
    finally:
        db.close()
    print(ver, selection["summary"])
    return ver


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root")
    cli.add_argument("--preview", action="store_true")
    args = cli.parse_args()
    assemble(args.root, tomllib.loads(Path("config/r11.toml").read_text()), args.preview)
