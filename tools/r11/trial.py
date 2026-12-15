"""One blinded comparison. Only new requests go through the private budget ledger."""

import argparse
import os
import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from tools.r11 import decisions, review, router
from tools.r11.acquire import now, save
from tools.r11.batch import verify_visibility
from tools.r11.plan import binding, operations, read_doc
from tools.r11.pricing import Policy
from tools.r11.publish import key, revoked
from tools.r11.registry import lookup, record
from tools.r11.unseen import draw, full, lock, read


def contract(root):
    modules = (
        "decisions",
        "router",
        "registry",
        "quality",
        "review",
        "unseen",
        "trial",
        "variants",
        "pricing",
        "cases",
        "reading",
        "plan",
        "batch",
        "retrieval",
    )
    return dict(
        code={k: key(Path(__file__).with_name(k + ".py").read_text()) for k in modules},
        rules=decisions.version(),
        primary=binding(),
        datasets={
            k: key(read(root, k))
            for k in (
                "control",
                "pilot",
                "fresh",
                "labels",
                "heldout",
                "fresh-labels",
                "challenges",
                "grades",
                "thresholds",
                "blind",
                "ranked",
                "probe",
                "variations",
                "variations-review",
                "unseen",
                "unseen-labels",
                "exclusions",
            )
        },
    )


def samples(root, stage):
    if stage == "unseen":
        return read(root, "unseen")["ids"]
    if stage == "regression":
        return sorted(
            {i for k in ("pilot", "heldout", "fresh", "challenges") for i in read(root, k)["ids"]}
        )
    raise ValueError("unapproved stage")


def plan(root, stage, cfg):
    policy = cfg["policy"]
    out = {}
    totals = Counter()
    control = {r["id"]: r for r in read(root, "control")}
    if read(root, "probe")["binding"] != binding():
        raise ValueError("probe mismatch")
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path)) as money,
    ):
        for i in samples(root, stage):
            d = read_doc(root, i)
            if d["source"] != control[i]["input"] or d["commit"] != control[i]["commit"]:
                raise ValueError("unbound source")
            if not d["lines"]:
                continue
            raw = full(root, d)
            jobs = {}
            if stage == "regression":
                _, _, second, trace = review.eligible(db, money, root, d, cfg)
                if trace["firstStatus"] not in ("ok", "invalid") or not lookup(
                    db, i, d, "embedding", cfg
                ):
                    raise ValueError("baseline changed")
                if second:
                    jobs[second["dispute"]] = review.estimate(i, second, cfg)
            else:
                jobs = operations(i, d, cfg, policy.count)
                for kind in ("role", "card"):
                    doc = review.question(d, raw, policy.count["analysis"], kind)
                    if doc["lines"] and not decisions.weak(raw):
                        jobs[kind] = review.estimate(i, doc, cfg)
            out[i] = dict(source=d["source"], raw=key(raw), commit=d["commit"], jobs=jobs)
            for op, v in jobs.items():
                totals[op] += 1
                totals[op + "Max"] += v["maximum"]
            totals["ceiling"] += sum(
                v["maximum"] for op, v in jobs.items() if op not in ("card", "role")
            ) + max((v["maximum"] for op, v in jobs.items() if op in ("card", "role")), default=0)
    return dict(
        stage=stage,
        documents=out,
        totals=dict(totals),
        rules=decisions.version(),
        primary=binding(),
    )


def registration(root):
    if not (root / "amendment.json").exists():
        return read(root, "freeze")
    current = read(root, "amendment")
    original = read(root, "freeze")
    if (
        current["parent"] != key(original)
        or current["contract"]["datasets"] != original["contract"]["datasets"]
        or current["contract"]["primary"] != original["contract"]["primary"]
    ):
        raise ValueError("changed preregistered data")
    return current


def preregister(root, amend=False):
    policy = Policy(root)
    if read(root, "unseen") != draw(root):
        raise ValueError("contaminated selection")
    labels = read(root, "unseen-labels")
    panel = read(root, "unseen")
    if (
        labels["panel"] != key(panel)
        or [r["id"] for r in labels["cases"]] != panel["ids"]
        or not {"primary", "auxiliary", "other"} <= {r["role"] for r in labels["cases"]}
    ):
        raise ValueError("unbound reference")
    cfg = policy.settings(read(root, "probe")["dimensions"])
    stages = ("unseen",) if amend else ("regression", "unseen")
    manifests = {s: plan(root, s, cfg) for s in stages}
    with closing(sqlite3.connect(policy.path)) as money:
        consumed = {j for (j,) in money.execute("select job from charges")}
        if any(
            v["job"] in consumed
            for m in manifests.values()
            for row in m["documents"].values()
            for v in row["jobs"].values()
        ):
            raise ValueError("already attempted")
    frozen = dict(
        at=now(),
        contract=contract(root),
        plans={s: key(m) for s, m in manifests.items()},
        totals={s: m["totals"] for s, m in manifests.items()},
        usage=policy.usage(),
    )
    for m in manifests.values():
        save(root / ("jobs-" + key(m) + ".json"), m)
    if amend:
        original = read(root, "freeze")
        if frozen["contract"]["datasets"] != original["contract"]["datasets"]:
            raise ValueError("changed controls")
        frozen["parent"] = key(original)
        lock(root, "amendment", frozen)
    else:
        lock(root, "freeze", frozen)
    print(key(frozen), frozen["totals"], frozen["usage"])


def run(root, original, stage, execute):
    policy = Policy(root)
    cfg = dict(policy.settings(read(root, "probe")["dimensions"]), decision=decisions.version())
    manifest = plan(root, stage, cfg)
    digest = key(manifest)
    print(digest, manifest["totals"], policy.usage(), flush=True)
    save(root / ("jobs-" + digest + ".json"), manifest)
    if not execute:
        return
    freeze = registration(root)
    if (
        execute != key(freeze)
        or freeze["plans"][stage] != digest
        or freeze["contract"] != contract(root)
    ):
        raise ValueError("changed preregistration")
    policy.refresh()
    policy.approved = {
        item["job"] for row in manifest["documents"].values() for item in row["jobs"].values()
    }
    with closing(sqlite3.connect(policy.path)) as money:
        existing = {j: t for j, t in money.execute("select job,stamp from charges")}
        if any(existing[j] < freeze["at"] for j in policy.approved & existing.keys()):
            raise ValueError("non-blind request")
        pending = 0
        for row in manifest["documents"].values():
            jobs = {op: v["maximum"] for op, v in row["jobs"].items() if v["job"] not in existing}
            pending += (
                jobs.get("analysis", 0)
                + jobs.get("embedding", 0)
                + max(jobs.get("card", 0), jobs.get("role", 0))
            )
        if pending + sum(c + h for _, _, _, c, h in policy.usage()) > 50_000_000:
            raise ValueError("pilot would not cover worst case")
    path = root / "state/store.db"
    rows = {r["id"]: r for r in read(original, "union")}

    def process(i):
        d = read_doc(root, i)
        row = manifest["documents"][i]
        jobs = row["jobs"]
        if (d["source"], key(full(root, d)), d["commit"]) != (
            row["source"],
            row["raw"],
            row["commit"],
        ):
            raise ValueError("changed evidence")
        with closing(sqlite3.connect(path, timeout=30)) as db:
            if any(
                i in revoked(base / "public/revoked.json") for base in (original, root / "state")
            ) or db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                raise ValueError("withdrawn")
            for op in ("analysis", "embedding"):
                if op not in jobs or lookup(db, i, d, op, cfg):
                    continue
                try:
                    value = router.perform(policy.path, cfg, "pilot", i, d, op)
                except RuntimeError as err:
                    if "provider result requires review" not in str(
                        err
                    ) and "review previous" not in str(err):
                        raise
                    continue
                record(db, i, d, op, cfg, value)
            result = review.apply(db, root, d, cfg, {j["job"] for j in jobs.values()})
            return result["status"] if result else "missing"

    counts = Counter()
    ids = list(manifest["documents"])
    with (
        closing(sqlite3.connect(path, timeout=30)) as db,
        ThreadPoolExecutor(max_workers=6) as pool,
    ):
        for j in range(0, len(ids), 18):
            part = ids[j : j + 18]
            visible = verify_visibility(root, original, [rows[i] for i in part], db)
            counts["withdrawn"] += len(part) - len(visible)
            counts.update(pool.map(process, sorted(visible)))
            print(now(), dict(counts), policy.usage(), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser()
    cli.add_argument("root", type=Path)
    cli.add_argument("original", type=Path)
    cli.add_argument("stage", choices=["regression", "unseen", "freeze", "amend"])
    cli.add_argument("--execute")
    args = cli.parse_args()
    if args.stage in ("freeze", "amend"):
        preregister(args.root, args.stage == "amend")
    else:
        run(args.root, args.original, args.stage, args.execute)
