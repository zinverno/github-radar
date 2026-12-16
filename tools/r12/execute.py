"""One-off private R12 import. Offline verification is the default, with no scheduler hook."""

import argparse
import fcntl
import json
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import httpx
from tools.r11 import (
    assessment,
    binary,
    cascade,
    compact,
    extended,
    flash_run,
    negative,
    registry,
    study,
    vector_batches,
    vectors,
)
from tools.r11.acquire import now
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.unseen import read
from tools.r12 import budget, documents, expand, permit, signals, visibility


def groups(ids, plan):
    batch = []
    used = 0
    for s in ids:
        tokens = plan[s]["jobs"]["embedding"]["tokens"]
        if tokens > 7900:
            raise ValueError("unbatchable vector")
        if batch and (len(batch) == 12 or used + tokens > 7900):
            yield batch
            batch = []
            used = 0
        batch.append(s)
        used += tokens
    if batch:
        yield batch


def check_live(root, rows, ids):
    with closing(sqlite3.connect(root / "state/store.db", timeout=60)) as db:
        target = set(map(int, ids))
        if (
            documents.retry(
                vectors.visible, root, root / "replacement", db, [rows[i] for i in sorted(target)]
            )
            != target
        ):
            raise ValueError("withdrawal before dispatch")


def reconcile(policy, money):
    # A delayed receipt permits GET only. Never settle a batch owned by a different manifest.
    for batch, generation, jobs in money.execute(
        "select batch,generation,jobs from embedding_batches "
        "where total is null and generation is not null"
    ).fetchall():
        group = json.loads(jobs)
        if not group or not set(group) <= policy.approved:
            continue
        if key(group) != batch:
            raise ValueError("unbound batch")
        with httpx.Client(
            base_url=vector_batches.BASE,
            headers={"Authorization": "Bearer " + policy.credential()},
            trust_env=False,
            follow_redirects=False,
        ) as client:
            vector_batches.settle(client, money, batch, generation, policy.cfg["embedding"])


def embeddings(root, record, plan, rows, ids, write):
    if not ids:
        return
    p = permit.Jobs(root, record, plan, ids, "embedding")
    cfg = p.settings(flash_run.DIM)
    path = root / "state/store.db"
    with (
        closing(sqlite3.connect(path, timeout=60)) as db,
        closing(sqlite3.connect(p.path)) as money,
    ):

        def todo(part):
            missing = []
            for s in part:
                i = int(s)
                item = plan[s]
                job = item["jobs"]["embedding"]["job"]
                d = vectors.source(root, i, item, cfg)
                prior = money.execute(
                    "select phase,held,status,stamp from charges where job=?", (job,)
                ).fetchone()
                if not prior:
                    missing.append(s)
                elif (
                    prior[0] != "vectors"
                    or prior[1] != p.limits[job][1]
                    or prior[3] <= record["at"]
                ):
                    raise ValueError("foreign vector receipt")
                elif prior[2] == "ok" and not registry.primary(db, i, d, "embedding", cfg):
                    if not write or not registry.recover(db, money, i, d, "embedding", cfg):
                        raise ValueError("missing settled vector")
            return missing

        def chunk(batch):
            with closing(sqlite3.connect(path, timeout=60)) as store:
                docs = [(int(s), vectors.source(root, int(s), plan[s], cfg)) for s in batch]
                try:
                    return vector_batches.send(p, cfg, store, docs)
                except RuntimeError as err:
                    if str(err) != "batch awaiting confirmation":
                        raise
                    return 0

        if write:
            reconcile(p, money)
        with ThreadPoolExecutor(4) as pool:
            for j in range(0, len(ids), 80):
                part = ids[j : j + 80]
                missing = todo(part)
                if not missing:
                    continue
                if not write:
                    raise ValueError("incomplete vector pass")
                flash_run.remaining(
                    p, {"batch": [{"embedding": plan[s]["jobs"]["embedding"]} for s in missing]}
                )
                check_live(root, rows, missing)
                sent = sum(pool.map(chunk, groups(missing, plan)))
                if sent < len(missing):
                    reconcile(p, money)
                if todo(part):
                    raise ValueError("unrecorded vector")
                print(now(), "vectors", j + len(part), len(ids), sent, flush=True)


def final(root, record, plan, rows, index, ids, write):
    tag = f"r12-{index}"
    p = permit.Jobs(root, record, plan, ids, "analysis")
    bound = {s: dict(plan[s], jobs={"analysis": plan[s]["jobs"]["analysis"]}) for s in ids}
    resume = (root / (tag + "-requests.json")).exists()
    if write and not resume:
        extra = len(ids) * budget.QUOTA // budget.BLOCK * negative.maximum()
        flash_run.remaining(p, {"initial": [x["jobs"] for x in bound.values()]}, extra)
        Policy(root, pro=True).refresh()
        extended._execute(root, p, bound)
    first = assessment.results(root, p, map(int, ids), record["at"], primary=True)
    binary.verify_fields(root, {"primary": first})
    signature = key(record)
    cfg = dict(blocks=dict(initial=[ids]), quota=record["quota"], binding=signature)
    specs = cascade.eligible(root, p, cfg, "initial", 0, first)
    checkpoint = dict(
        registration=signature,
        primary=key(first),
        ids=ids,
        jobs={s: key(v) for s, v in specs.items()},
    )
    cascade.checkpoint(root, tag + "-requests", checkpoint, write)
    with closing(sqlite3.connect(p.path, timeout=60)) as db:
        pending = []
        for s, spec in specs.items():
            raw = study.full(root, study.source(root, int(s)))
            if compact.cached(db, int(s), "initial", spec, record["at"], raw) is None:
                pending.append((int(s), spec, raw))
        if pending:
            if not write or (root / (tag + "-final.json")).exists():
                raise ValueError("missing review receipt")
            auth = permit.Reviews(root, record, ids, first, specs)
            flash_run.remaining(auth, {}, sum(x[1]["maximum"] for x in pending))
            check_live(root, rows, specs)
            with ThreadPoolExecutor(4) as pool:
                tasks = []
                for i, spec, raw in pending:
                    tasks.append(pool.submit(compact.submit, auth, i, spec, raw, record["at"]))
                    time.sleep(0.3)
                for task in tasks:
                    task.result()
        decisions = {}
        for s, row in first.items():
            job = bound[s]["jobs"]["analysis"]
            settlement = db.execute(
                "select phase,held,status from charges where job=?", (job["job"],)
            ).fetchone()
            if not settlement or settlement[:2] != ("initial", job["maximum"]):
                raise ValueError("unverified Flash reservation")
            if row["technical"] and db.execute(
                "select provider from usage where job=?", (job["job"],)
            ).fetchone() != ("DeepInfra",):
                raise ValueError("wrong route")
            receipt = dict(status="not-selected", result=None)
            if s in specs:
                raw = study.full(root, study.source(root, int(s)))
                receipt = compact.cached(db, int(s), "initial", specs[s], record["at"], raw)
                if not receipt:
                    raise ValueError("missing compact receipt")
            verdict = negative.final(row["first"], receipt["status"], receipt["result"])
            decisions[s] = dict(
                first=row["first"],
                proof=row["proof"],
                flashStatus=settlement[2],
                final=verdict,
                review=receipt,
                request=specs.get(s),
                source="pro" if verdict == "ai" else "flash",
            )
    cascade.checkpoint(root, tag + "-final", decisions, write)
    print(
        now(),
        "verified",
        index,
        len(ids),
        len(specs),
        sum(d["source"] == "pro" for d in decisions.values()),
        flush=True,
    )
    return {s: v for s, v in first.items() if v["technical"]}, decisions


def run(root, registration, *, write=False):
    record = permit.open_registration(root, registration)
    plan = read(root, "current-corpus")
    rows = expand.identity(read(root, "replacement/union"))
    estimate = read(root, "quote")["estimate"]
    blocks = estimate["blocks"]
    if write:
        visibility.check(root, "before")
    embeddings(root, record, plan, rows, estimate["vectors"], write)
    if write and not (root / "r12-signals.json").exists():
        signals.neighbors(root, [int(s) for block in blocks for s in block])
    proof = {
        name: permit.sha(root / (name + ".json"))
        for name in ("local-index", "r119-semantic", "r119-neighbors")
    }
    cascade.checkpoint(root, "r12-signals", dict(registration=registration, inputs=proof), write)
    entries, decisions = {}, {}
    for index, ids in enumerate(blocks):
        extra, results = final(root, record, plan, rows, index, ids, write)
        if decisions.keys() & results.keys():
            raise ValueError("repeated primary")
        entries.update(extra)
        decisions.update(results)
    cascade.checkpoint(
        root,
        "r12-completed",
        dict(
            registration=registration,
            signals=key(proof),
            entries=key(entries),
            decisions=key(decisions),
        ),
        write,
    )
    print(now(), "done", len(entries), len(decisions), flush=True)
    return entries, decisions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--register", action="store_true")
    mode.add_argument("--execute")
    mode.add_argument("--verify")
    args = parser.parse_args()
    os.umask(0o077)
    root = args.folder.resolve() / "data"
    with (root / "r12.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.register:
            permit.register(root)
        else:
            run(root, args.execute or args.verify, write=args.execute is not None)


if __name__ == "__main__":
    main()
