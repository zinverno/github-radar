"""Build the read-only projection outside the web process and switch by digest."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import tomllib
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from tools.r11.acquire import digest, now, save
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


def revoked(path):
    previous = json.loads(path.read_bytes())
    if not isinstance(previous, list) or any(type(i) is not int or i <= 0 for i in previous):
        raise ValueError("invalid withdrawals")
    return set(previous)


@contextmanager
def locked_public(target, db):
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (target / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = target / "revoked.json"
        # A restored database must never roll back a later takedown.
        if not path.exists() and any(target.glob("*.json")):
            raise ValueError("missing withdrawals")
        denied = revoked(path) if path.exists() else set()
        denied.update(i for (i,) in db.execute("select id from project where hidden=1"))
        save(path, sorted(denied))
        yield denied


def withdrawals(target, db):
    with locked_public(target, db) as denied:
        return denied


def checked(target, pointer, denied, preview):
    version = pointer["version"]
    if not re.fullmatch("[a-f0-9]{64}", version):
        raise ValueError("bad revision")
    raw = (target / f"{version}.json").read_bytes()
    if digest(raw) != pointer["sha256"]:
        raise ValueError("projection checksum mismatch")
    data = json.loads(raw)
    if data["version"] != version or data["summary"]["preview"] is not preview:
        raise ValueError("wrong generation")
    if any(r["id"] in denied for r in data["records"]):
        raise ValueError("revoked identity")
    return data


def read_projection(root, name="preview"):
    target = root / "public"
    manifest = json.loads((target / f"{name}.json").read_bytes())
    denied = revoked(target / "revoked.json")
    return checked(target, manifest, denied, name in ("preview", "preview.previous")), manifest


def switch(target, data, denied):
    preview = data["summary"]["preview"]
    name = "preview" if preview else "active"
    current = target / f"{name}.json"
    path = target / (data["version"] + ".json")
    if any(r["id"] in denied for r in data["records"]):
        raise ValueError("revoked identity")
    checksum = digest(json.dumps(data, separators=(",", ":"), sort_keys=True).encode())
    if not path.exists():
        save(path, data)
    if digest(path.read_bytes()) != checksum:
        raise ValueError("immutable projection mismatch")
    pointer = dict(version=data["version"], sha256=checksum)
    if current.exists():
        old = json.loads(current.read_bytes())
        if old["version"] != pointer["version"]:
            save(target / f"{name}.previous.json", old)
    save(current, pointer)
    return data["version"]


def rollback(root, db, version, preview=False):
    target = Path(root) / "public"
    name = "preview" if preview else "active"
    with locked_public(target, db) as denied:
        pointer = json.loads((target / f"{name}.previous.json").read_bytes())
        if pointer["version"] != version:
            raise ValueError("unexpected rollback target")
        checked(target, pointer, denied, preview)
        save(target / f"{name}.json", pointer)
    return version


def promote(root, db, config, approved_sha256):
    """Only the exact reviewed preview may advance. The worker never calls this."""
    target = Path(root) / "public"
    with locked_public(target, db) as denied:
        pointer = json.loads((target / "preview.json").read_bytes())
        if pointer["sha256"] != approved_sha256:
            raise ValueError("preview changed after review")
        data = checked(target, pointer, denied, True)
        meta = data["summary"]
        rows = data["records"]
        if meta.get("method") == "router":
            from tools.r11.quality import verify_release

            if meta["partial"] or not verify_release(root, meta):
                raise ValueError("unapproved RouterAI quality")
        size = config["size"]
        if (
            meta["gaps"]
            or len(rows) != len({r["id"] for r in rows})
            or any(
                sorted(r[k] for r in rows if r[k]) != list(range(1, size + 1)) for k in ("a", "b")
            )
        ):
            raise ValueError("incomplete coverage")
        ranking = sorted((r for r in rows if r["a"]), key=lambda r: r["a"])
        if ranking != sorted(ranking, key=lambda r: (-r["stars"], r["id"])):
            raise ValueError("invalid ranking")
        cutoff = ranking[-1]["stars"]
        if (
            cutoff != meta["cut"]
            or meta["next"] > cutoff
            or [r["id"] for r in ranking if r["stars"] == cutoff]
            != meta["witness"][: sum(r["stars"] == cutoff for r in ranking)]
        ):
            raise ValueError("invalid cutoff witness")
        if meta["rules"] != config["rules"] or any(
            r["status"] not in ("author", "synthetic", "insufficient") for r in rows
        ):
            raise ValueError("unresolved sources or rules")
        old = data["version"]
        meta["preview"] = False
        data["version"] = key(["approved-1", old, approved_sha256])
        selected = {"summary": meta}
        for k in ("a", "b"):
            selected[k] = [r["id"] for r in sorted((r for r in rows if r[k]), key=lambda r: r[k])]
            known = db.execute(
                "select id from member where rev=? and cohort=? order by rank", (old, k)
            )
            if selected[k] != [i for (i,) in known]:
                raise ValueError("membership mismatch")
        selected["reasons"] = dict(db.execute("select id,reason from decision where rev=?", (old,)))
        with db:
            edition(db, data["version"], config["rules"], selected)
        return switch(target, data, denied)


def publish(root, db, selection, rows, docs, config):
    method = config.get("method", "control")
    if method not in ("control", "router"):
        raise ValueError("unknown analysis method")
    dense = method == "router"
    if dense:
        from tools.r11.registry import build_index, projected

        cfg = config["dense"]
    target = Path(root) / "public"
    if not withdrawals(target, db).isdisjoint(rows):
        raise ValueError("revoked identity")
    a, b = ({i: n for n, i in enumerate(selection[k], 1)} for k in ("a", "b"))
    if len(rows) != len(set(a) | set(b)) or set(rows) != set(a) | set(b):
        raise ValueError("invalid union")
    meta = selection["summary"]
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
            lines = d["lines"] if dense else content(d.get("lines", []))
            source = key([d.get("cleaner"), d["status"], lines])
            db.execute(
                "insert or ignore into document values(?,?,?,?)",
                (i, source, d.get("commit", ""), json.dumps(d, ensure_ascii=False)),
            )
            if dense:
                result = projected(db, i, d, cfg)
            else:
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
            if dense:
                entry.update(result["extra"])
                if "local" in cfg and d["lines"]:
                    expected, area = cfg["local"]["rows"][str(i)]
                    if d["source"] != expected:
                        raise ValueError("stale local search source")
                    if area and not tasks:
                        entry.update(area=area, suggested=True)
            if config["rules"] == "r11.8":
                from tools.r11.binary_metrics import status

                label = status(entry["role"], entry["analysisStatus"])
                if label == "failed":
                    entry["role"] = "failed"
                entry.update(classification=label, technologies=sorted(result["tech"]))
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
                lines=(
                    {str(tasks[k]): v for k, v in result["quotes"].items()}
                    if dense
                    else {str(n): s for n, s in lines if n in nums}
                )
                if d["status"] == "author"
                else {},
                reason=selection["reasons"].get(i) if i in b else None,
            )
        if dense:
            nn, matrix_hash = build_index(root, db, docs, records, cfg)
            vs = nn.keys()
            cluster_threshold = cfg["cluster"]
        else:
            cluster_threshold = 0.18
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
                if score >= cluster_threshold:
                    labels.setdefault(j, i)
        for i, r in records.items():
            r["cluster"] = labels.get(i)
            r["vector"] = i in vs
            verified = {k: r["tasks"][k] for k in r.get("checkedTasks", r["tasks"])}
            r["pairs"] = pairs(verified) if r["status"] == "author" else []
            if dense:
                evidence = r.get("taskQuotes", {})
                r["pairs"] = [
                    p
                    for p in r["pairs"]
                    if r.get("tasksChecked") and len({evidence[k] for k in p.split("/")}) == 2
                ]
            if config["rules"] == "r11.8":
                r["automaticPairs"] = (
                    [
                        pair
                        for pair in pairs(r["tasks"])
                        if pair not in r["pairs"]
                        and len({evidence[k] for k in pair.split("/")}) == 2
                    ]
                    if r["status"] == "author"
                    else []
                )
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
            "preview": True,
            "statistics": {k: stats([records[i] for i in ids]) for k, ids in [("a", a), ("b", b)]},
            "semanticAcross": len(
                {tuple(sorted((i, j))) for i in a for j, _ in nn.get(i, []) if j in b}
            ),
        }
        if dense:
            from tools.r11.plan import binding
            from tools.r11.router import SCHEMA

            summary.update(
                analysis=cfg["analysis"],
                index=cfg["embedding"],
                binding=cfg.get("binding", binding()),
                matrix=matrix_hash,
                dimensions=cfg["dimensions"],
                schema=cfg.get("schema", SCHEMA),
                decision=cfg.get("decision"),
                witnesses=key(cfg.get("witnesses", {})),
                audit=key(cfg.get("audits", {})),
                method="router",
                partial=cfg.get("partial", False),
                threshold=cfg["threshold"],
                duplicate=cfg["duplicate"],
                cluster=cfg["cluster"],
                intersectionFloor=cfg["intersectionFloor"],
                analyzed=max((r.get("analyzed", "") for r in records.values()), default=""),
                statistics={
                    k: stats([records[i] for i in ids])
                    for k, ids in [("a", a), ("b", b), ("all", records)]
                },
            )
        if dense and "local" in cfg:
            local = cfg["local"]
            summary.update(
                textModel=local["model"],
                textIndex=local["digest"],
                textIds=key(sorted(map(int, local["rows"]))),
                textCoverage=sum(str(i) in local["rows"] for i in records),
                reviewedBy=cfg.get("reviewedBy"),
            )
            if "passages" in local:
                summary["passages"] = local["passages"]
        if config["rules"] == "r11.8":
            from tools.r11.binary_metrics import aggregate

            summary["binaryPassed"] = cfg["binaryPassed"]
            for group, ids in (
                ("a", a),
                ("b", b),
                ("both", sorted(a.keys() & b.keys())),
                ("all", records),
            ):
                group_rows = [records[i] for i in ids]
                info = stats(group_rows)
                info["binary"] = aggregate(group_rows)
                for k, accepted_types in (
                    ("author", {"author"}),
                    ("extended", {"author", "synthetic"}),
                ):
                    info[k]["binary"] = aggregate(
                        [r for r in group_rows if r["status"] in accepted_types]
                    )
                summary["statistics"][group] = info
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
        counts = Counter(k for x in chosen for k in (list(x["tasks"]) or [x["area"]]))
        joint = Counter(pair for x in chosen for pair in x["pairs"])
        # Fixed slots keep positions stable across changing membership.
        positions = {
            t: [110 + 220 * (j % 5) + 26 * ((j // 5) % 2), 65 + 122 * (j // 5)]
            for j, t in enumerate(titles)
        }
        pages[group] = dict(
            areas=counts.most_common(), pairs=joint.most_common(24), positions=positions
        )
        if config["rules"] == "r11.8":
            pages[group]["automaticPairs"] = Counter(
                pair for x in chosen for pair in x["automaticPairs"]
            ).most_common(24)
    projection = dict(
        version=version,
        summary=summary,
        titles=titles,
        pages=pages,
        records=list(records.values()),
        details=details,
    )
    if dense and "local" in cfg:
        projection["textIds"] = sorted(map(int, cfg["local"]["rows"]))
    with locked_public(target, db) as denied:
        if "baseline" in selection:
            baseline = Path(root) / "baselines"
            baseline.mkdir(mode=0o700, exist_ok=True)
            save(baseline / f"{version}.json", selection["baseline"])
        return switch(target, projection, denied)


def assemble(root, config, previous=(), dbpath=None):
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
        state = Path(dbpath).parent if dbpath else root
        hidden = withdrawals(state / "public", db)
        save(blocked, sorted(hidden))
        selection, rows = compose(root, config["size"], previous, config["rotation"])
        ver = publish(state, db, selection, rows, docs, config)
    finally:
        db.close()
    print(ver, selection["summary"])
    return ver


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("--preview", action="store_true", help="use only the local preview slot")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--release", metavar="REVIEWED_PREVIEW_SHA256")
    action.add_argument("--rollback", metavar="EXPECTED_PREVIOUS_VERSION")
    args = cli.parse_args()
    config = tomllib.loads(Path("config/r11.toml").read_text())
    if args.release and args.preview:
        cli.error("--release cannot be combined with --preview")
    if args.rollback or args.release:
        with closing(connect(args.root / "store.db")) as db:
            if args.rollback:
                print(rollback(args.root, db, args.rollback, args.preview))
            else:
                print(promote(args.root, db, config, args.release))
    elif args.preview:
        assemble(args.root, config)
    else:
        cli.error("specify --preview, --release or --rollback")
