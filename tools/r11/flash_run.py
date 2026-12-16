"""Costed, single-pass private runs. Nothing here is imported from a public route."""

import sqlite3
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from tools.r11 import flash, registry, router
from tools.r11.acquire import now
from tools.r11.batch import verify_visibility
from tools.r11.cases import CASES
from tools.r11.plan import operations, read_doc
from tools.r11.pricing import FLASH, quote
from tools.r11.sources import sanitized
from tools.r11.unseen import full, read

DIM = 4096
# Upper limits from pricing.quote including framing, 10% and 1,000 micro-RUB.
MAX_CARD = 11_000 * 12 * 110 // 100 + flash.OUTPUT * 24 + 1000
MAX_VECTOR = 8192 * 5 * 110 // 100 + 1000
CONTROL_BOUND = 64 * (MAX_CARD + MAX_VECTOR)


def example(lines, count):
    return flash.prepare(dict(status="author", lines=lines, cleaner="position-flash"), lines, count)


def positions(count):
    for text, _ in CASES:
        for pos in (0, 6, 18, 70):
            raw = "\n".join(
                [
                    "[Home](#home)",
                    "![badge](https://shields.io)",
                    *(f"Section {j}" for j in range(pos)),
                    text,
                    *(f"Appendix {j}: " + "filler " * 40 for j in range(120)),
                ]
            )
            d = example(sanitized(raw), count)
            if [pos + 3, text] not in d["analysis_lines"]:
                raise ValueError("lost purpose")
            yield d


def prepare(root, i, count):
    if not (root / f"docs/{i}.json").exists():
        from tools.r11.publish import key

        d = read(root, f"new/{i}")
        raw = read(root, f"new/raw-{i}")
        if (
            d["id"] != i
            or d["source"] != key([d["cleaner"], d["status"], d["lines"]])
            or any(raw.get(k) != d.get(k) for k in ("commit", "blob", "source_hash", "id"))
        ):
            raise ValueError("unbound new source")
        return flash.prepare(d, raw["lines"], count) if d["lines"] else d
    d = read_doc(root, i)
    if not d["lines"]:
        return d
    lines = full(root, d)
    return flash.prepare(d, lines, count)


def jobs(policy, i, d):
    if i == 0:
        cfg = policy.settings(DIM)
        body = flash.body(d)
        n, maximum = quote("analysis", body, policy.count["analysis"], cfg["rates"]["analysis"])
        return dict(
            analysis=dict(job=registry.job_key(i, d, "analysis", cfg), tokens=n, maximum=maximum)
        )
    return operations(i, d, policy.settings(DIM), policy.count)


def manifest(root, policy, ids):
    plans = {}
    for i in ids:
        d = prepare(root, i, policy.count["analysis"])
        plans[str(i)] = document_jobs(policy, i, d)
    return plans


def remaining(policy, groups, extra=0):
    """Quote every still-unpaid distinct operation before authorizing any job."""
    with closing(sqlite3.connect(policy.path)) as db:
        charges = db.execute(
            "select job,phase,day,coalesce(cost,held),status,cost>held from charges"
        ).fetchall()
    if not charges or any(x[-1] for x in charges):
        raise ValueError("ledger missing or prior overrun")
    spent = {r[0] for r in charges}
    authorized = set()
    totals = Counter()
    for group, rows in groups.items():
        for row in rows:
            for op, v in row.items():
                if v["job"] in spent or v["job"] in authorized:
                    continue
                authorized.add(v["job"])
                totals[group + "-" + op] += v["maximum"]
    required = sum(totals.values()) + extra
    total = sum(x[3] for x in charges)
    today = sum(x[3] for x in charges if x[2] == now()[:10])
    pilot = sum(x[3] for x in charges if x[1] == "pilot")
    limit = min(1_000_000_000 - total, 1_000_000_000 - today)
    if policy.stage == "pilot":
        limit = min(limit, min(150, getattr(policy, "cfg", FLASH)["pilot_rub"]) * 1_000_000 - pilot)
    if policy.stage == "vectors":
        limit = min(limit, 50_000_000 - sum(x[3] for x in charges if x[1] == "vectors"))
    if required > limit:
        raise ValueError(f"unfunded by {required - limit} micro-RUB")
    return dict(
        amounts=dict(totals),
        extra=extra,
        maximum=required,
        pilot=pilot,
        total=total,
        headroom=limit - required,
    )


def pilot_plan(root, policy, *, verification=False):
    from tools.r11.flash_gate import CHALLENGES, PILOT
    from tools.r11.publish import key

    if (
        key(read(root, "pilot")) != PILOT
        or key(dict(ids=read(root, "challenges")["ids"])) != CHALLENGES
    ):
        raise ValueError("unapproved pilot membership")
    count = policy.count["analysis"]
    plan = {}
    for panel in ("pilot", "challenges"):
        plan[panel] = manifest(root, policy, read(root, panel)["ids"])
    demo = example(router.probe_doc()["lines"], count)
    examples = [demo, *positions(count)]
    tests = [jobs(policy, 0, d) for d in examples]
    groups = {k: [v["jobs"] for v in docs.values()] for k, docs in plan.items()}
    groups.update(probe=tests[:1], positions=tests[1:])
    report = None if verification else remaining(policy, groups, CONTROL_BOUND)
    return dict(examples=tests, plans=plan, settings=FLASH, version=flash.VERSION), report


def _execute(root, original, policy, plan):
    """Verify public status immediately before transfer. Rehydrate paid cache after a crash."""
    cfg = policy.settings(DIM)
    rows = {r["id"]: r for r in read(original, "union")}
    rows.update({r["id"]: r for r in read(root, "rank/top")["rows"]})
    path = root / "state/store.db"
    ids = [int(k) for k, v in plan.items() if v["jobs"]]
    outcomes = Counter()
    paced = (root / "r118-freeze.json").is_file()
    if paced and any(set(row["jobs"]) != {"analysis"} for row in plan.values()):
        raise ValueError("primary analysis only")
    throttle = threading.Lock()
    next_start = 0.0

    def process(i):
        nonlocal next_start
        d = prepare(root, i, policy.count["analysis"])
        row = plan[str(i)]
        if (row["context"], row["raw"], row["commit"], row["source"]) != (
            d["analysis_hash"],
            d["full_hash"],
            d["commit"],
            d["source"],
        ):
            raise ValueError("changed document")
        stats = []
        with (
            closing(sqlite3.connect(path, timeout=60)) as db,
            closing(sqlite3.connect(policy.path, timeout=60)) as money,
        ):
            if db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
                raise ValueError("withdrawn")
            for op, v in row["jobs"].items():
                if registry.job_key(i, d, op, cfg) != v["job"]:
                    raise ValueError("changed operation")
                if registry.lookup(db, i, d, op, cfg):
                    stats.append(op + "-cache")
                    continue
                try:
                    if registry.recover(db, money, i, d, op, cfg):
                        stats.append(op + "-recovered")
                        continue
                    if paced:
                        # Only new calls consume a slot. The ledger, not the clock,
                        # guards against duplicates between simultaneous runners.
                        with throttle:
                            time.sleep(max(0, next_start - time.monotonic()))
                            next_start = time.monotonic() + 0.25
                    policy.approved.add(v["job"])
                    value = router.perform(policy.path, cfg, policy.stage, i, d, op)
                except RuntimeError as err:
                    if "requires review" not in str(err) and "review previous" not in str(err):
                        raise
                    if paced and any(
                        v in str(err) for v in ("rate-limit", "http-error", "uncertain")
                    ):
                        with throttle:
                            next_start = max(next_start, time.monotonic() + 15)
                        stats.append("transport")
                    stats.append(op + "-rejected")
                    continue
                registry.record(db, i, d, op, cfg, value)
                stats.append(op + "-ready")
        return stats

    with (
        closing(sqlite3.connect(path, timeout=60)) as db,
        ThreadPoolExecutor(max_workers=12 if paced else 6) as pool,
    ):
        width = 60 if paced else 18
        for j in range(0, len(ids), width):
            part = ids[j : j + width]
            before = outcomes["transport"]
            if paced:
                import httpx
                from tools.r11.vectors import visible as live

                for attempt in range(4):
                    try:
                        visible = live(root, original, db, [rows[i] for i in part])
                        break
                    except (httpx.TransportError, RuntimeError) as err:
                        if attempt == 3 or (
                            isinstance(err, RuntimeError)
                            and str(err)
                            not in ("GitHub 502", "GitHub 503", "GitHub 504", "GitHub 429")
                        ):
                            raise
                        time.sleep(5 * 2**attempt)
            else:
                visible = verify_visibility(root, original, [rows[i] for i in part], db)
            if set(part) != visible:
                raise ValueError("withdrawn before transfer")
            for stats in pool.map(process, part):
                outcomes.update(stats)
            print(now(), dict(outcomes), flush=True)
            if paced and outcomes["transport"] - before >= 4:
                raise RuntimeError("transport circuit open, retain every hold")
    return dict(outcomes)


def check_positions(money, policy, plan):
    from tools.r11.review import payment, receipt

    results = []
    for j, (row, d) in enumerate(
        zip(plan["examples"][1:], positions(policy.count["analysis"]), strict=True)
    ):
        if jobs(policy, 0, d) != row:
            raise ValueError("unbound position")
        job = row["analysis"]["job"]
        status, obj, _ = receipt(money, job)
        record = dict(status=status, role=False, tools=0, payment=payment(money, job))
        if obj:
            entry = flash.expand(obj, d)
            expected = {5: ("mention", ""), 6: ("comparison", "comparison")}.get(j // 4, ("", ""))
            record.update(
                role=entry["value"]["role"] == CASES[j // 4][1],
                tools=sum(
                    set(entry["claims"][k]) == set(relation.split())
                    for k, relation in zip(("claude", "codex"), expected, strict=True)
                ),
            )
        results.append(record)
    return results


def run_positions(root, policy, plan):
    live, report = pilot_plan(root, policy)
    if live != plan:
        raise ValueError("changed plan")
    print(report, flush=True)
    policy.approved = {x["analysis"]["job"] for x in live["examples"][1:]}

    def run(d):
        try:
            router._request(policy.path, policy.settings(DIM), "pilot", 0, d, "analysis")
        except RuntimeError as err:
            if "requires review" not in str(err) and "review previous" not in str(err):
                raise
            print(str(err), flush=True)

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(run, positions(policy.count["analysis"])))
    with closing(sqlite3.connect(policy.path)) as money:
        results = check_positions(money, policy, live)
    return [
        (j, x["status"], x["role"], x["tools"])
        for j, x in enumerate(results)
        if not x["role"] or x["tools"] != 2
    ]


def pilot(root, original, policy):
    from tools.r11.review import receipt

    live, report = pilot_plan(root, policy)
    if live != read(root, "flash-plan"):
        raise ValueError("unapproved manifest")
    with closing(sqlite3.connect(policy.path)) as money:
        probe = receipt(money, live["examples"][0]["analysis"]["job"])[1]
        if not probe:
            raise ValueError("missing probe")
        flash.expand(probe, example(router.probe_doc()["lines"], policy.count["analysis"]))
        checks = check_positions(money, policy, live)
        if len(checks) != 40 or any(not x["role"] or x["tools"] != 2 for x in checks):
            raise ValueError("failed positions")
    print(report, flush=True)
    return _execute(
        root, original, policy, {**live["plans"]["pilot"], **live["plans"]["challenges"]}
    )


def catalog_ids(root, original):
    with closing(sqlite3.connect(root / "state/store.db")) as db:
        hidden = {i for (i,) in db.execute("select id from project where hidden")}
    hidden.update(read(root, "state/public/revoked"))
    hidden.update(read(original, "public/revoked"))
    rank = read(root, "rank/top")
    top = [x["id"] for x in rank["rows"] if x["id"] not in hidden][: rank["size"]]
    radar = read(original, "selection")["b"]
    if len(set(top)) != rank["size"] or len(set(radar) - hidden) != rank["size"]:
        raise ValueError("incomplete catalog")
    return sorted(set(top) | set(radar))


def corpus(root, original, policy):
    """Build the complete initial manifest from the two fixed cohorts, not an extrapolation."""
    from tools.r11.acquire import save

    out = root / "flash-docs"
    out.mkdir(exist_ok=True, mode=0o700)
    ids = catalog_ids(root, original)

    def row(i):
        d = prepare(root, i, policy.count["analysis"])
        save(out / f"{i}.json", d)
        return str(i), document_jobs(policy, i, d)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(pool.map(row, ids))


def document_jobs(policy, i, d):
    return dict(
        source=d["source"],
        context=d.get("analysis_hash"),
        raw=d.get("full_hash"),
        commit=d["commit"],
        jobs=jobs(policy, i, d),
    )


def initial(root, original, sha, quality):
    from tools.r11.acquire import save
    from tools.r11.pricing import Policy
    from tools.r11.publish import key
    from tools.r11.quality import require

    gate = require(root, quality)
    if gate["decision"] != flash.VERSION:
        raise ValueError("wrong analysis")
    policy = Policy(root, flash=True)
    policy.stage = "initial"
    policy.refresh()
    plan = corpus(root, original, policy)
    if key(plan) != sha:
        raise ValueError("changed initial manifest")
    remaining(policy, {"initial": [x["jobs"] for x in plan.values()]})
    outcome = _execute(root, original, policy, plan)
    if not any(k.endswith("-rejected") for k in outcome):
        from tools.r11.stage import stage

        # A local read-only preview is still subject to the separate publication gate.
        save(root / "admission.json", dict(quality=quality, manifest=sha))
        for panel in ("radar", "reranked"):
            stage(root, original, panel, single=True)
    return outcome


def main():
    import argparse
    import os
    from pathlib import Path

    from tools.r11 import flash_gate
    from tools.r11.acquire import save
    from tools.r11.pricing import Policy
    from tools.r11.publish import key
    from tools.r11.unseen import lock

    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("original", type=Path)
    cli.add_argument(
        "action",
        choices=(
            "estimate",
            "probe",
            "positions",
            "pilot",
            "check",
            "draw",
            "freeze",
            "control",
            "measure",
            "corpus",
        ),
    )
    cli.add_argument("--execute", help="SHA-256 of exact manifest for a paid step")
    args = cli.parse_args()
    root = args.root
    policy = Policy(root, flash=True)
    action = args.action
    if action in ("check", "measure"):
        result = flash_gate.measure(root, ready=action == "check")
        save(root / f"flash-{action}.json", result)
        print(key(result), result["checks"], result["results"])
        return
    if action == "corpus":
        policy.stage = "initial"
        rows = corpus(root, args.original, policy)
        save(root / "flash-corpus.json", rows)
        print(key(rows), remaining(policy, {"initial": [x["jobs"] for x in rows.values()]}))
        return
    if action == "draw":
        print(flash_gate.draw(root))
        return
    if action in ("freeze", "control"):
        frozen = flash_gate.registration(root, policy, freeze=action == "freeze")
        plan = frozen["manifest"]
        print(key(frozen), remaining(policy, {"control": [x["jobs"] for x in plan.values()]}))
        if action == "control":
            if key(frozen) != args.execute:
                raise ValueError("unapproved freeze")
            if not all(flash_gate.measure(root, ready=True)["checks"].values()):
                raise ValueError("pilot no longer valid")
            policy.refresh()
            _execute(root, args.original, policy, plan)
        return
    policy.refresh()
    live, estimate = pilot_plan(root, policy)
    if action == "estimate":
        if not (root / "flash-plan.json").exists():
            lock(root, "flash-plan", live)
        elif read(root, "flash-plan") != live:
            raise ValueError("use a new study directory")
        print(key(live), estimate)
        return
    if key(live) != args.execute or live != read(root, "flash-plan"):
        raise ValueError("unapproved manifest")
    if action == "probe":
        demo = example(router.probe_doc()["lines"], policy.count["analysis"])
        policy.approved = {live["examples"][0]["analysis"]["job"]}
        router._request(
            policy.path, policy.settings(DIM), "pilot", 0, demo, "analysis", probing=True
        )
    elif action == "positions":
        print(run_positions(root, policy, live))
    else:
        print(pilot(root, args.original, policy))


if __name__ == "__main__":
    main()
