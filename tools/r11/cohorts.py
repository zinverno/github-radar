"""One identity per GitHub ID. Keep dated, independently ordered memberships."""

import argparse
import csv
import io
import json
import os
import sqlite3
import zipfile
from collections import Counter
from pathlib import Path

from tools.r11.acquire import DOMAINS, digest, now, save

HASHES = (
    "fb25b8d10e3c0b0c1ea191be836f508e06f365bc7c79c548c05df816c5b3b49a",
    "07400d37298975997369179bb31235511ad58138268fa01e5d00505bc8d70a34",
    "a95399eaa5605e1e17056dd5999ae28d4205d5989948ceeb3b9bee12d772aaaa",
)


def historical(paths):
    for p, h in zip(paths, HASHES, strict=True):
        if digest(Path(p).read_bytes()) != h:
            raise ValueError("archive mismatch")
        with zipfile.ZipFile(p) as z:
            prefix = next(k for k in z.namelist() if k.endswith("SHA256SUMS"))[:-10]
            for line in z.read(prefix + "SHA256SUMS").decode().splitlines():
                expected, name = line.split(maxsplit=1)
                if digest(z.read(prefix + name.removeprefix("./"))) != expected:
                    raise ValueError("member mismatch")

    def rows(path, name):
        with zipfile.ZipFile(path) as z:
            return list(csv.DictReader(io.StringIO(z.read(name).decode())))

    b = rows(paths[0], "catalog.csv")
    a = rows(paths[1], "Radar-Wrapped-2026/data/ranking-2026.csv")
    with zipfile.ZipFile(paths[2]) as z:
        ids = json.loads(z.read("ids.json"))
    if (
        [int(x["github_id"]) for x in a] != ids
        or len(ids) != 2027
        or len(set(ids)) != 2027
        or len(b) != 2027
        or len({int(x["github_id"]) for x in b}) != 2027
        or len(set(ids) | {int(x["github_id"]) for x in b}) != 3937
    ):
        raise ValueError("baseline mismatch")
    return a, b


def band(r):
    return sum(r["stars"] >= s for s in (100, 1000, 10000))


def exclusion(r, end):
    if r.get("hidden") or r.get("disabled"):
        return "unavailable"
    if r["archived"]:
        return "archived"
    if r["created"][:10] > end:
        return "created"
    if not r["pushed"] or not "2026-01-01" <= r["pushed"][:10] <= end:
        return "push-window"
    return ""


def select(core, candidates, top, size, end, prefer=True, previous=(), rotation=0):
    """Apply R09 star and age targets to additions, then balance direction and language."""
    accepted = {}
    reasons = {}
    names = set()
    pool = {}
    for x in core:
        i = x["id"]
        if x.get("hidden") or x.get("disabled") or x.get("archived"):
            reasons[i] = "core-unavailable"
        else:
            if x["name"].lower() in names or i in accepted:
                raise ValueError("core collision")
            names.add(x["name"].lower())
            accepted[i] = x
            reasons[i] = "core"
    if len(accepted) > size:
        raise ValueError("target smaller than protected core")
    for r in candidates:
        i = r["id"]
        if i in reasons and reasons[i].startswith("core"):
            continue
        reason = exclusion(r, end)
        if reason:
            reasons[i] = reason
        elif r["name"].lower() in names:
            reasons[i] = "alias"
        else:
            pool[i] = r
    initial = size - len(accepted)
    languages = Counter(r["language"] for r in accepted.values())
    domains = Counter(t for r in accepted.values() for t in (set(r["tags"]) & set(DOMAINS)))
    options = {i: sorted(set(r["tags"]) & set(DOMAINS)) or ["open"] for i, r in pool.items()}
    keys = {i: digest(f"Radar-R09-v1/{i}".encode()) for i in pool}
    counts = Counter()

    def add(i, why):
        r = pool.pop(i)
        if r["name"].lower() in names:
            reasons[i] = "alias"
            return
        names.add(r["name"].lower())
        lang = r["language"]
        languages[lang] += 1
        direction = min(options[i], key=lambda t: (domains[t], t))
        domains[direction] += 1
        accepted[i] = r
        j = band(r)
        counts[j] += 1
        counts[j, r["created"][:4] == "2026"] += 1
        reasons[i] = f"{why}/{direction}/{j}"

    keep = [i for i in previous if i in pool]
    for i in keep[: max(0, min(initial, len(keep) - rotation))]:
        add(i, "retained")
    groups = [{i for i, r in pool.items() if band(r) == j} for j in range(4)]
    for j, (weight, young) in enumerate(zip((30, 30, 25, 15), (50, 50, 25, 10), strict=True)):
        quota = round(initial * weight / 100)
        fresh = round(quota * young / 100)
        while counts[j] < quota and groups[j] and len(accepted) < size:
            want = counts[j, True] < fresh

            def priority(i):
                r = pool[i]
                return (
                    (r["created"][:4] == "2026") != want,
                    min(domains[t] for t in options[i]),
                    languages[r["language"]] if r["language"] else size,
                    prefer and i not in top,
                    keys[i],
                )

            i = min(groups[j], key=priority)
            groups[j].remove(i)
            add(i, "quota")
    for i in sorted(pool, key=lambda i: (prefer and i not in top, keys[i])):
        if len(accepted) == size:
            break
        add(i, "spill")
    for i in pool:
        reasons[i] = "reserve"
    return accepted, reasons


def compose(root, size, previous=(), rotation=0):
    root = Path(root)

    def read(name):
        return json.loads((root / name).read_bytes())

    meta = read("a/top.json")
    if meta["size"] != size:
        raise ValueError("size mismatch")
    core = read("core/fresh.json")
    seen = {x["id"] for x in core if x.get("hidden")}
    if (root / "hidden.json").exists():
        seen.update(read("hidden.json"))
    reserve = read("b/reserve.json")
    available = [x for x in meta["rows"] if x["id"] not in seen]
    a = {r["id"]: r for r in available[:size]}
    if len(a) != size or len(available) <= size:
        raise ValueError("insufficient ranking")
    pool = [r for r in [*reserve, *available] if r["id"] not in seen]
    for r in core:
        if r["id"] in seen:
            r["hidden"] = True
    radar_end = read("radar-end.json") if (root / "radar-end.json").exists() else meta["end"]
    b, reasons = select(core, pool, a, size, radar_end, True, previous, rotation)
    baseline, _ = select(core, pool, a, size, radar_end, False, previous, rotation)
    rows = b | a
    if len(rows) != len({r["name"].lower() for r in rows.values()}):
        raise ValueError("conflicting names")
    summary = dict(
        end=meta["end"],
        cut=available[size - 1]["stars"],
        next=available[size]["stars"],
        witness=meta["tie"],
        gaps=meta.get("gaps", []),
        a=len(a),
        b=len(b),
        both=len(a.keys() & b.keys()),
        union=len(rows),
        baseline=len(a.keys() & baseline.keys()),
        changed=len(b.keys() - baseline.keys()),
        core=sum(t == "core" for t in reasons.values()),
        excluded=dict(Counter(t.split("/")[0] for t in reasons.values())),
    )
    if radar_end != meta["end"]:
        summary["radarEnd"] = radar_end
    selection = dict(
        summary=summary, a=list(a), b=list(b), baseline=list(baseline), reasons=reasons
    )
    save(root / "selection.json", selection)
    save(root / "union.json", list(rows.values()))
    return selection, rows


SCHEMA = """
CREATE TABLE IF NOT EXISTS project(id INTEGER PRIMARY KEY, hidden INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS observation(id INTEGER REFERENCES project, at TEXT, name TEXT,
stars INTEGER, data TEXT, PRIMARY KEY(id,at));
CREATE TABLE IF NOT EXISTS edition(rev TEXT PRIMARY KEY, created TEXT, rules TEXT, summary TEXT);
CREATE TABLE IF NOT EXISTS member(rev TEXT REFERENCES edition, cohort TEXT, id INTEGER
REFERENCES project, rank INTEGER, reason TEXT, PRIMARY KEY(rev,cohort,id),
UNIQUE(rev,cohort,rank));
CREATE TABLE IF NOT EXISTS decision(rev TEXT REFERENCES edition,id INTEGER, reason
TEXT,PRIMARY KEY(rev,id));
CREATE TABLE IF NOT EXISTS document(id INTEGER REFERENCES project, source TEXT, sha TEXT,
data TEXT, PRIMARY KEY(id,source,sha));
CREATE TABLE IF NOT EXISTS artifact(id INTEGER REFERENCES project, operation TEXT,
cache_key TEXT, model TEXT, dimensions INTEGER, data BLOB, created TEXT, PRIMARY
KEY(id,operation,cache_key));
CREATE TABLE IF NOT EXISTS job(period TEXT, task TEXT, started TEXT, finished TEXT, state
TEXT, cursor TEXT, PRIMARY KEY(period,task));
PRAGMA user_version=1;
"""


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("pragma foreign_keys=on")
    if db.execute("pragma user_version").fetchone()[0] not in (0, 1):
        raise ValueError("unknown schema")
    db.executescript(SCHEMA)
    return db


def observe(db, rows):
    for r in rows:
        i = r["id"]
        db.execute("insert or ignore into project values(?,0)", (i,))
        db.execute(
            "insert or ignore into observation values(?,?,?,?,?)",
            (i, r["observed"], r.get("name"), r.get("stars"), json.dumps(r, sort_keys=True)),
        )
        if r.get("hidden"):
            db.execute("update project set hidden=1 where id=?", (i,))


def edition(db, rev, rules, selection):
    db.execute(
        "insert or ignore into edition values(?,?,?,?)",
        (rev, now(), rules, json.dumps(selection["summary"])),
    )
    for k in ("a", "b"):
        db.executemany(
            "insert or ignore into member values(?,?,?,?,?)",
            [
                (rev, k, i, rank, "stars/id" if k == "a" else selection["reasons"][i])
                for rank, i in enumerate(selection[k], 1)
            ],
        )
    db.executemany(
        "insert or ignore into decision values(?,?,?)",
        [(rev, i, r) for i, r in selection["reasons"].items()],
    )


def seed(db, paths):
    a, b = historical(paths)
    for group in (a, b):
        observe(
            db,
            [
                dict(
                    id=int(r["github_id"]),
                    observed=r.get("observed") or r["captured_at"],
                    name=r.get("name") or r["full_name"],
                    stars=int(r["stars"]),
                )
                for r in group
            ],
        )
    edition(
        db,
        "beta.6",
        "R09/R10",
        dict(
            a=[int(r["github_id"]) for r in a],
            b=[int(r["github_id"]) for r in b],
            reasons={int(r["github_id"]): "R09" for r in b},
            summary=dict(a=2027, b=2027, both=117, union=3937),
        ),
    )


def bootstrap(root, archives, export):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if (root / "store.db").exists() or (root / "core.json").exists():
        raise ValueError("use an empty state directory")
    repositories = json.loads(export.read_bytes())["repositories"]
    core = [dict(id=r["github_id"], node=r["node_id"]) for r in repositories]
    db = connect(root / "initial.db")
    try:
        with db:
            seed(db, archives)
            expected = {
                i for (i,) in db.execute("select id from member where rev='beta.6' and cohort='b'")
            }
            if (
                len(core) != len(expected)
                or {r["id"] for r in core} != expected
                or len({r["node"] for r in core if r["node"]}) != len(expected)
            ):
                raise ValueError("R09 identity mismatch")
    finally:
        db.close()
    save(root / "core.json", core)
    (root / "initial.db").replace(root / "store.db")


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("archives", type=Path, nargs=3)
    cli.add_argument("export", type=Path)
    args = cli.parse_args()
    bootstrap(args.root, args.archives, args.export)
