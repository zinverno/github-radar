"""Verify the single-read experiment without sending requests or touching previous panels."""

import sqlite3
from contextlib import closing
from pathlib import Path

from tools.r11 import claims, flash, flash_run, registry, review, unseen
from tools.r11.acquire import now
from tools.r11.pricing import FLASH, Policy
from tools.r11.publish import key
from tools.r11.quality import CLASSES, metrics
from tools.r11.retrieval import evaluate
from tools.r11.unseen import lock, read

SEED = "radar-r114/untouched/1"
LIMITS = dict(threshold=0.55, duplicate=0.999, intersectionFloor=0.6, cluster=0.6)
PILOT = "234239565e907a3d32802a8157c37dda4a9f2a0487bb9043768f94d56802090d"
CHALLENGES = "8ac97847fa4583a83547d5f99bfa997f608a6efa312cace580ff2a2ffd0829e8"


def binding():
    return key(
        [
            FLASH,
            flash.VERSION,
            flash.PROMPT,
            flash.TOKENIZER,
            flash.CONTEXT,
            flash.OUTPUT,
            flash.SCHEMA,
        ]
    )


def contract(root):
    code = {
        p.name: key(p.read_text())
        for p in Path(__file__).parent.glob("*.py")
        if not p.name.startswith("test_")
    }
    return key(
        [
            code,
            binding(),
            SEED,
            {
                k: key(read(root, k))
                for k in (
                    "pilot",
                    "challenges",
                    "heldout",
                    "fresh",
                    "unseen",
                    "control",
                    "blind",
                    "ranked",
                    "grades",
                    "thresholds",
                    "flash-plan",
                    "flash-audits",
                    "excluded-r113",
                    "exclusions",
                )
            },
        ]
    )


def audits(root):
    return read(root, "flash-audits") if (root / "flash-audits.json").exists() else {}


def admitted(root):
    """Only a successful frozen study can admit new, ungraded cards to a full build."""
    from tools.r11.quality import require

    if not (root / "admission.json").exists():
        return False
    study = root / "acceptance" if (root / "acceptance").is_dir() else root
    gate = require(study, read(root, "admission")["quality"])
    if gate["binding"] != binding() or gate["decision"] != flash.VERSION:
        raise ValueError("unapproved single pass")
    return True


def verify(db, money, policy, d, row, notes, after=None):
    """Both operations must belong to this exact public document and paid response."""
    i = d["id"]
    cfg = policy.settings(flash_run.DIM)
    if db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,):
        raise ValueError("unavailable study input")
    if row["jobs"] != flash_run.jobs(policy, i, d) or (
        row["context"],
        row["source"],
        row["commit"],
        row["raw"],
    ) != (d["analysis_hash"], d["source"], d["commit"], d["full_hash"]):
        raise ValueError("unbound study input")
    proof = {}
    hits = {}
    for op, job in row["jobs"].items():
        status, value, stamp = review.receipt(money, job["job"])
        if status == "missing":
            raise ValueError("unattempted study operation")
        if status == "ok" and money.execute(
            "select repo,operation,model from usage where job=?", (job["job"],)
        ).fetchone() != (i, op, cfg[op]):
            raise ValueError("wrong billed operation")
        hit = registry.lookup(db, i, d, op, cfg)
        if bool(hit) != (status == "ok") or (after and stamp and stamp <= after):
            raise ValueError("unbound or contaminated operation")
        if hit:
            same = (
                hit[0] == value
                if op == "analysis"
                else all(abs(a - b) <= 1e-12 for a, b in zip(hit[0], value, strict=True))
            )
            if not same:
                raise ValueError("charge mismatch")
            hits[op] = hit[0]
        proof[op] = review.payment(money, job["job"])
    entry = flash.expand(hits["analysis"], d) if "analysis" in hits else None
    note = notes.get(str(i))
    if note and (
        not entry or note["at"] <= review.receipt(money, row["jobs"]["analysis"]["job"])[2]
    ):
        raise ValueError("stale audit")
    valid = bool(entry and claims.filter_card(entry, note)[1])
    return dict(
        id=i,
        role=entry["value"]["role"] if entry else "error",
        grounded=valid,
        pair=valid and "embedding" in hits,
        proof=key([proof, entry, note]),
    )


def measure(root, *, ready=False):
    policy = Policy(root, flash=True)
    plan = read(root, "flash-plan")
    notes = audits(root)
    if (
        read(root, "thresholds") != LIMITS
        or plan != flash_run.pilot_plan(root, policy, verification=True)[0]
    ):
        raise ValueError("changed preregistered pilot")
    frozen = None
    refs = []
    plans = dict(plan["plans"])
    if not ready:
        frozen = registration(root, policy)
        refs = read(root, "flash-labels")["cases"]
        plans["control"] = frozen["manifest"]
        labels = read(root, "flash-final-audits")
        if labels["freeze"] != key(frozen) or set(notes) & set(labels["cases"]):
            raise ValueError("invalid review binding")
        notes.update(labels["cases"])
    panels = {}
    with (
        closing(sqlite3.connect(root / "state/store.db")) as db,
        closing(sqlite3.connect(policy.path)) as money,
    ):
        positions = flash_run.check_positions(money, policy, plan)
        denied = set(read(root, "state/public/revoked"))
        for panel, rows in plans.items():
            panels[panel] = []
            for s, row in rows.items():
                if not row["jobs"]:
                    continue
                if int(s) in denied:
                    raise ValueError("withdrawn")
                d = flash_run.prepare(root, int(s), policy.count["analysis"])
                panels[panel].append(
                    verify(
                        db,
                        money,
                        policy,
                        d,
                        row,
                        notes,
                        frozen["at"] if panel == "control" else None,
                    )
                )
        charges = money.execute("""select status,count(*),sum(coalesce(cost,held)) from charges
            where phase='pilot' group by status order by status""").fetchall()
        total, over = money.execute(
            "select sum(coalesce(cost,held)),max(cost>held) from charges"
        ).fetchone()
    cost = sum(x[2] for x in charges)
    results = {
        name: dict(
            eligible=len(rows),
            pairs=sum(x["pair"] for x in rows),
            valid=sum(x["role"] != "error" for x in rows),
        )
        for name, rows in panels.items()
    }
    issued = {
        str(x["id"]): x["grounded"]
        for rows in panels.values()
        for x in rows
        if x["role"] != "error"
    }
    retrieval = {
        k: {f: v for f, v in row.items() if f != "rows"}
        for k, row in evaluate(
            root, read(root, "grades"), LIMITS["threshold"], LIMITS["duplicate"]
        ).items()
    }
    dense = retrieval["dense"]
    checks = dict(
        positions=sum(x["role"] for x in positions) == len(positions) == 40,
        tools=sum(x["tools"] for x in positions) == 80,
        pilotPairs=results["pilot"]["eligible"] == 95 and results["pilot"]["pairs"] >= 94,
        challenges=results["challenges"]["eligible"] == results["challenges"]["pairs"] == 2,
        grounding=bool(issued) and set(issued) == set(notes) and all(issued.values()),
        budget=0 < cost <= 100_000_000
        and total <= 1_000_000_000
        and not over
        and not any(x[0] == "pending" for x in charges),
        retrieval=dense["ndcg"] >= max(retrieval[k]["ndcg"] for k in ("sparse", "tags"))
        and dense["comparable"] + dense["noMatch"] >= 30,
    )
    if not ready:
        answers = {x["id"]: x["role"] for x in panels["control"]}
        old = {r["id"]: r["role"] for r in read(root, "control")}
        pairs = [(x["role"], answers[x["id"]]) for x in refs]
        results["role"] = metrics(pairs)
        results["previousUnknown"] = metrics(
            [p for p, x in zip(pairs, refs, strict=True) if old[x["id"]] == "unknown"]
        )
        results["unclear"] = [guess for role, guess in pairs if role == "unknown"]
        checks.update(
            roles=results["role"]["accuracy"] >= 0.9,
            macro=results["role"]["macroF1"] >= 0.8,
            resolved=results["previousUnknown"]["accuracy"] >= 0.85,
            controlPairs=results["control"]["pairs"] >= 0.98 * len(refs),
        )
        checks["pairs"] = checks["controlPairs"] and checks["pilotPairs"]
    return dict(
        results=results,
        checks=checks,
        passed=not ready and all(checks.values()),
        proof=key([panels, positions, notes, frozen]),
        positions=sum(x["role"] for x in positions),
        tools=sum(x["tools"] for x in positions),
        retrieval=retrieval,
        costUpper=cost,
        charges=charges,
        decision=flash.VERSION,
        binding=binding(),
        thresholds=LIMITS,
        dimensions=flash_run.DIM,
    )


def exclusions(root, policy, at):
    seen = unseen.exclusions(root)
    with (
        closing(sqlite3.connect(policy.path)) as money,
        closing(sqlite3.connect(root / "state/store.db")) as db,
    ):
        seen.update(
            i
            for (i,) in money.execute(
                "select distinct repo from usage join charges using(job) where stamp<=?", (at,)
            )
        )
        seen.update(i for (i,) in db.execute("select id from project where hidden"))
    return seen


def panel_for(root, seen, policy):
    """Reject duplicate actual model inputs as well as duplicate source documents."""
    panel = unseen.select(root, seen, SEED)
    selected = set(panel["ids"])
    fingerprints = set()
    for i in sorted(seen | selected, key=lambda n: (n in selected, n)):
        if not (root / f"docs/{i}.json").exists():
            continue
        d = flash_run.prepare(root, i, policy.count["analysis"])
        if d["lines"]:
            value = key([s for _, s in d["analysis_lines"]])
            if i in selected and value in fingerprints:
                raise ValueError("duplicate Flash context")
            fingerprints.add(value)
    return panel


def draw(root):
    policy = Policy(root, flash=True)
    ready = measure(root, ready=True)
    if not all(ready["checks"].values()):
        raise ValueError("pilot prerequisites failed")
    flash_run.remaining(policy, {}, flash_run.CONTROL_BOUND)
    # Exclusive creation precedes selection. Never reuse an opened panel.
    at = now()
    seen = exclusions(root, policy, at)
    protocol = dict(
        seed=SEED, at=at, excluded=sorted(seen), contract=contract(root), pilot=ready["proof"]
    )
    lock(root, "flash-protocol", protocol)
    panel = panel_for(root, seen, policy)
    lock(root, "flash-panel", panel)
    return key(panel)


def registration(root, policy, *, freeze=False):
    protocol = read(root, "flash-protocol")
    seen = exclusions(root, policy, protocol["at"])
    panel = read(root, "flash-panel")
    labels = read(root, "flash-labels")
    refs = labels["cases"]
    if (
        protocol["contract"] != contract(root)
        or protocol["seed"] != SEED
        or protocol["excluded"] != sorted(seen)
        or panel != panel_for(root, seen, policy)
        or labels["panel"] != key(panel)
        or labels["at"] <= protocol["at"]
        or not labels["reviewer"]
        or panel["ids"] != [x["id"] for x in refs]
        or not set(CLASSES) <= {x["role"] for x in refs}
        or len(refs) != 64
    ):
        raise ValueError("changed blind study")
    for x in refs:
        d = unseen.read_doc(root, x["id"])
        raw = dict(unseen.full(root, d))
        if (
            d["source"] != x["source"]
            or x["role"] not in (*CLASSES, "unknown")
            or not x["cites"]
            or not all(e["quote"] and e["quote"] in raw.get(e["line"], "") for e in x["cites"])
        ):
            raise ValueError("invalid blind evidence")
    plan = flash_run.manifest(root, policy, panel["ids"])
    bound = dict(protocol=key(protocol), panel=key(panel), labels=key(labels), manifest=plan)
    if freeze:
        ready = measure(root, ready=True)
        if not all(ready["checks"].values()) or protocol["pilot"] != ready["proof"]:
            raise ValueError("changed pilot")
        flash_run.remaining(policy, {"control": [v["jobs"] for v in plan.values()]})
        with closing(sqlite3.connect(policy.path)) as money:
            if any(
                review.payment(money, job["job"])
                for v in plan.values()
                for job in v["jobs"].values()
            ):
                raise ValueError("prior operation")
        lock(root, "flash-study", dict(bound, at=now()))
    frozen = read(root, "flash-study")
    if frozen != dict(bound, at=frozen["at"]) or frozen["at"] <= labels["at"]:
        raise ValueError("unbound freeze")
    return frozen
