"""R11.5. Independent text-index and classification admissions, on a private copy."""

import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from tools.r11 import (
    claims,
    flash,
    flash_gate,
    flash_run,
    referee,
    registry,
    review,
    router,
    unseen,
)
from tools.r11.acquire import now, save
from tools.r11.pricing import PRO, REVISED, Policy, quote
from tools.r11.publish import key
from tools.r11.quality import CLASSES, metrics
from tools.r11.unseen import lock, read
from tools.r11.vectors import visible

SEED = "github-radar/r115/first"
PILOT_LIMIT = 150_000_000
# Cost ceilings, including unresolved holds. No substitutions after unblinding.
CONTROL_REVIEW = 30_000_000
INITIAL_REVIEW = 300_000_000
RULES = dict(technical=0.98, accuracy=0.90, macro=0.80, previous=0.85)


def source(root, i):
    d = read(root, f"flash-docs/{i}")
    if d["id"] != i or key([d["cleaner"], d["status"], d["lines"]]) != d["source"]:
        raise ValueError("unbound source")
    return d


def full(root, doc):
    raw = (
        unseen.full(root, doc)
        if (root / f"docs/{doc['id']}.json").exists()
        else read(root, f"new/raw-{doc['id']}")["lines"]
    )
    if key(raw) != doc["full_hash"]:
        raise ValueError("source changed")
    return raw


def contract(root):
    code = {
        name: key(Path(__file__).with_name(name + ".py").read_text())
        for name in (
            "study",
            "referee",
            "flash",
            "flash_gate",
            "flash_run",
            "pricing",
            "router",
            "quality",
            "registry",
            "claims",
            "unseen",
            "vectors",
            "review",
            "analysis",
            "reading",
            "plan",
            "retrieval",
        )
    }
    return key(
        [
            code,
            RULES,
            SEED,
            PRO,
            REVISED,
            flash_gate.binding(),
            flash_gate.LIMITS,
            {
                k: key(read(root, k))
                for k in (
                    "r115-start",
                    "control",
                    "flash-plan",
                    "flash-audits",
                    "grades",
                    "thresholds",
                    "pilot",
                    "challenges",
                )
            },
        ]
    )


def candidates(root, money):
    start = read(root, "r115-start")
    if start["seed"] != SEED:
        raise ValueError("different seed")
    blocked = unseen.exclusions(root)
    blocked.update(
        i
        for (i,) in money.execute(
            """select distinct repo from usage join charges using(job) where stamp<=?""",
            (start["at"],),
        )
    )
    blocked.update(
        {r["id"] for r in read(root, "control")} - set(map(int, read(root, "flash-corpus")))
    )
    if not set(start["excluded"]) <= blocked:
        raise ValueError("missing prior exclusions")
    panel = unseen.select(root, blocked, SEED)
    prints = set()
    for i in [*sorted(blocked), *panel["ids"]]:
        if not (root / f"flash-docs/{i}.json").exists():
            if i in panel["ids"]:
                raise ValueError("missing panel source")
            continue
        d = source(root, i)
        if not d["lines"]:
            continue
        fp = key([s for _, s in d["analysis_lines"]])
        if i in panel["ids"] and fp in prints:
            raise ValueError("duplicate Flash input")
        prints.add(fp)
    return panel


def draw(root, money):
    if (root / "r115-panel.json").exists():
        raise ValueError("panel already drawn")
    panel = candidates(root, money)
    lock(root, "r115-panel", panel)
    return key(panel), panel["strata"]


def annotate(root, refs):
    panel = read(root, "r115-panel")
    labels = []
    for i, marks in zip(panel["ids"], refs, strict=True):
        d = source(root, i)
        lines = dict(full(root, d))
        citations = [dict(line=int(n), quote=lines[int(n)][:350]) for n in marks[1:].split(",")]
        labels.append(
            dict(
                id=i,
                role=dict(P="primary", A="auxiliary", O="other", U="unknown")[marks[0]],
                source=d["full_hash"],
                cites=citations,
            )
        )
    lock(root, "r115-labels", dict(at=now(), reviewer="Codex", panel=key(panel), cases=labels))


def freeze(root, policy, *, create=False):
    panel = read(root, "r115-panel")
    labels = read(root, "r115-labels")
    with closing(sqlite3.connect(policy.path)) as money:
        if panel != candidates(root, money):
            raise ValueError("changed selection")
        if (
            labels["panel"] != key(panel)
            or not labels["reviewer"]
            or len(panel["ids"]) != 64
            or not set(CLASSES) <= {x["role"] for x in labels["cases"]}
        ):
            raise ValueError("invalid blind labels")
        plans = {}
        for i, item in zip(panel["ids"], labels["cases"], strict=True):
            d = source(root, i)
            text = dict(full(root, d))
            if (
                i != item["id"]
                or d["status"] != "author"
                or d["full_hash"] != item["source"]
                or not item["cites"]
                or item["role"] not in (*CLASSES, "unknown")
                or not all(c["quote"] and c["quote"] in text[c["line"]] for c in item["cites"])
            ):
                raise ValueError("changed evidence")
            row = flash_run.document_jobs(policy, i, d)
            del row["jobs"]["embedding"]
            if create and review.payment(money, row["jobs"]["analysis"]["job"]):
                raise ValueError("previously billed")
            plans[str(i)] = row
        bound = dict(code=contract(root), panel=key(panel), labels=key(labels), plan=plans)
        if create:
            flash_run.remaining(
                policy, {"control": [r["jobs"] for r in plans.values()]}, CONTROL_REVIEW
            )
            lock(root, "r115-freeze", dict(bound, at=now()))
        frozen = read(root, "r115-freeze")
        if frozen != dict(bound, at=frozen["at"]) or frozen["at"] <= labels["at"]:
            raise ValueError("changed blind registration")
        return frozen


def groups(root):
    ids = read(root, "pilot")
    extra = read(root, "challenges")["ids"]
    if key(ids) != flash_gate.PILOT or key(dict(ids=extra)) != flash_gate.CHALLENGES:
        raise ValueError("unbound historical groups")
    return dict(pilot=[i for i in ids["ids"] if source(root, i)["lines"]], challenges=extra)


def paid(money, i, d, cfg, after=None):
    job = registry.job_key(i, d, "analysis", cfg)
    status, answer, at = review.receipt(money, job)
    if status == "missing":
        return None, None
    if after and at <= after:
        raise ValueError("premature answer")
    if status == "ok" and money.execute(
        "select repo,operation,model from usage where job=?", (job,)
    ).fetchone() != (i, "analysis", cfg["analysis"]):
        raise ValueError("mismatched receipt")
    return answer, review.payment(money, job)


def disputes(root, policy, ids, max_cost, *, after=None):
    entries = {}
    total = 0
    with closing(sqlite3.connect(policy.path)) as money:
        for i in sorted(ids, key=lambda i: key([SEED, i])):
            d = source(root, i)
            raw, _ = paid(money, i, d, REVISED, after)
            if raw is None:
                continue
            q = referee.question(d, raw, full(root, d), policy.count["analysis"])
            if q is None:
                continue
            job = registry.job_key(i, q, "analysis", PRO)
            n, maximum = quote(
                "analysis", referee.body(q), policy.count["analysis"], PRO["rates"]["analysis"]
            )
            allowed = total + maximum <= max_cost
            if allowed:
                total += maximum
            entries[str(i)] = dict(
                job=job,
                maximum=maximum,
                tokens=n,
                allowed=allowed,
                conflicts=q["conflicts"],
                partial=len(q["sent"]) < len(q["analysis_lines"]),
            )
    return entries


def authorize(policy, entries, extra=0):
    return flash_run.remaining(
        policy, {"reviews": [{"analysis": v} for v in entries.values() if v["allowed"]]}, extra
    )


def execute_reviews(root, original, policy, entries, expected):
    if key(entries) != expected:
        raise ValueError("changed reviews")
    policy.refresh()
    authorize(policy, entries)
    cfg = policy.settings(flash_run.DIM)
    rows = {r["id"]: r for r in read(original, "union") + read(root, "rank/top")["rows"]}
    with closing(sqlite3.connect(policy.path)) as money:
        todo = [
            int(i)
            for i, x in entries.items()
            if x["allowed"] and not review.payment(money, x["job"])
        ]
    policy.approved = {entries[str(i)]["job"] for i in todo}

    def send(i):
        d = source(root, i)
        with closing(sqlite3.connect(policy.path)) as money:
            first, _ = paid(money, i, d, REVISED)
        q = referee.question(d, first, full(root, d), policy.count["analysis"])
        if not q or registry.job_key(i, q, "analysis", cfg) != entries[str(i)]["job"]:
            raise ValueError("dispute changed")
        try:
            router.perform(policy.path, cfg, policy.stage, i, q, "analysis")
            return "ok"
        except RuntimeError as err:
            if "requires review" not in str(err) and "review previous" not in str(err):
                raise
            return "refused"

    totals = Counter()
    with (
        closing(sqlite3.connect(root / "state/store.db", timeout=60)) as db,
        ThreadPoolExecutor(4) as pool,
    ):
        for j in range(0, len(todo), 12):
            batch = todo[j : j + 12]
            if visible(root, original, db, [rows[i] for i in batch]) != set(batch):
                raise ValueError("withdrawn")
            totals.update(pool.map(send, batch))
            print(dict(totals), flush=True)
            if totals["refused"] > max(2, totals["ok"]):
                raise ValueError("inspect provider failures")
    return dict(totals)


def decision(doc, raw, first, patch, count):
    entry = flash.expand(first, doc)
    q = referee.question(doc, first, raw, count)
    if not q:
        if patch is not None:
            raise ValueError("unsolicited correction")
        return entry, {}
    if patch is None:
        return entry, q["conflicts"]
    return referee.apply(q, patch), {}


def resolve(root, money, policy, i, reviews, after=None):
    """Single decision path for development, held-out data and the corpus."""
    d = source(root, i)
    first, proof = paid(money, i, d, REVISED, after)
    if not proof:
        raise ValueError("unattempted primary operation")
    if first is None:
        return dict(first="error", role="error", proof=proof, technical=False, entry=None)
    raw = full(root, d)
    q = referee.question(d, first, raw, policy.count["analysis"])
    patch = receipt = None
    spec = reviews.get(str(i))
    if bool(spec) != bool(q):
        raise ValueError("inconsistent referral")
    if q is not None:
        if spec["job"] != registry.job_key(i, q, "analysis", PRO):
            raise ValueError("unbound arbitration")
        if spec["allowed"]:
            patch, receipt = paid(money, i, q, PRO, after)
            if not receipt:
                raise ValueError("unattempted dispute")
    entry, unresolved = decision(d, raw, first, patch, policy.count["analysis"])
    return dict(
        first=first["role"],
        technical=True,
        entry=entry,
        role="error" if "role" in unresolved else entry["value"]["role"],
        unresolved=unresolved,
        proof=key([proof, receipt, spec, entry]),
        reviewed=bool(patch),
        job=registry.job_key(i, d, "analysis", REVISED),
    )


def inherited(entry, old, prior):
    if not prior:
        return {}
    accepted = claims.checked(old, prior)
    before = claims.evidence(old)["fields"]
    return {
        f: prior["fields"][f]
        for f, digest in claims.evidence(entry)["fields"].items()
        if f in accepted and before[f] == digest
    }


def reviewed(row, record):
    if "visibility" in row:
        masks = claims.visibility(row["entry"], row["checks"], row["unresolved"])
        if masks != row["visibility"] or key([row["proof"], masks, row["entry"]]) != row["seal"]:
            raise ValueError("changed publication decision")
        return set(masks["checked"] + masks["automatic"])
    if not row["entry"] or not record:
        return set()
    if record.get("operation") != row["proof"]:
        raise ValueError("unbound decision review")
    accepted = claims.checked(row["entry"], record)
    for name in row.get("unresolved", {}):
        if name == "role":
            accepted.difference_update(("role", "rationale", "aiFeature"))
        else:
            accepted = {k for k in accepted if k.split(".")[0] != name}
    return accepted


def classification(root, original, digest):
    """No label or control input is supplied to a model or the referral detector."""
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    if key(frozen) != digest:
        raise ValueError("unapproved registration")
    p.refresh()
    plan = frozen["plan"]
    flash_run.remaining(p, {"blind": [r["jobs"] for r in plan.values()]}, CONTROL_REVIEW)
    flash_run._execute(root, original, p, plan)
    p = Policy(root, pro=True)
    entries = disputes(root, p, map(int, plan), CONTROL_REVIEW, after=frozen["at"])
    if not (root / "r115-control-jobs.json").exists():
        lock(root, "r115-control-jobs", entries)
    if entries != read(root, "r115-control-jobs"):
        raise ValueError("changed review list")
    print("review bound", key(entries), len(entries), authorize(p, entries), flush=True)
    execute_reviews(root, original, p, entries, key(entries))


def outcomes(root, policy, frozen):
    cohorts = groups(root)
    if len(cohorts["pilot"]) != 95 or len(cohorts["challenges"]) != 2:
        raise ValueError("lost cases")
    pilots = disputes(root, policy, cohorts["pilot"] + cohorts["challenges"], 30_000_000)
    cohorts["control"] = list(map(int, frozen["plan"]))
    control = disputes(root, policy, cohorts["control"], CONTROL_REVIEW, after=frozen["at"])
    if pilots != read(root, "r115-pilot-jobs") or control != read(root, "r115-control-jobs"):
        raise ValueError("changed referral evidence")
    with closing(sqlite3.connect(policy.path)) as money:
        return {
            name: {
                str(i): resolve(
                    root,
                    money,
                    policy,
                    i,
                    control if name == "control" else pilots,
                    frozen["at"] if name == "control" else None,
                )
                for i in ids
            }
            for name, ids in cohorts.items()
        }


def scores(refs, results, old):
    pairs = [(x["role"], results[str(x["id"])]["role"]) for x in refs]
    base = [(x["role"], results[str(x["id"])]["first"]) for x in refs]
    return dict(
        first=metrics(base),
        final=metrics(pairs),
        previous=metrics(
            [p for p, x in zip(pairs, refs, strict=True) if old[x["id"]] == "unknown"]
        ),
        unclear=[guess for y, guess in pairs if y == "unknown"],
        fixes=sum(
            y == a and b != a for (y, a), (_, b) in zip(pairs, base, strict=True) if y in CLASSES
        ),
        regressions=sum(
            y == b and a != b for (y, a), (_, b) in zip(pairs, base, strict=True) if y in CLASSES
        ),
    )


def measure(root):
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    results = outcomes(root, p, frozen)
    notes = read(root, "r115-notes")
    if notes["freeze"] != key(frozen) or set(notes["cases"]) != {
        s for g in results.values() for s, r in g.items() if r["technical"]
    }:
        raise ValueError("incomplete audit")
    approved = {}
    coverage = {}
    for group in results.values():
        for s, row in group.items():
            approved[s] = sorted(reviewed(row, notes["cases"].get(s)))
            if row["entry"]:
                published, relations = claims.redact(row["entry"], set(approved[s]))
                coverage[s] = key([published, relations])
    old = {x["id"]: x["role"] for x in read(root, "control")}
    score = scores(read(root, "r115-labels")["cases"], results["control"], old)
    technical = {
        k: [sum(r["technical"] for r in group.values()), len(group)] for k, group in results.items()
    }
    plan = read(root, "flash-plan")
    if plan != flash_run.pilot_plan(root, Policy(root, flash=True), verification=True)[0]:
        raise ValueError("changed historical inputs")
    with closing(sqlite3.connect(p.path)) as money:
        positions = flash_run.check_positions(money, p, plan)
        for doc, job in zip(
            flash_run.positions(p.count["analysis"]), plan["examples"][1:], strict=True
        ):
            obj = review.receipt(money, job["analysis"]["job"])[1]
            if referee.reasons(doc, obj, doc["lines"]):
                raise ValueError("positional fixture requires arbitration")
        total, over = money.execute(
            "select sum(coalesce(cost,held)),max(cost>held) from charges"
        ).fetchone()
        pilot, pending = money.execute("""select sum(coalesce(cost,held)),sum(status='pending') from
                                       charges where phase='pilot'""").fetchone()
    evaluation = flash_gate.evaluate(
        root,
        read(root, "grades"),
        flash_gate.LIMITS["threshold"],
        flash_gate.LIMITS["duplicate"],
    )
    ranking = {k: v["ndcg"] for k, v in evaluation.items()}
    checks = dict(
        positions=sum(v["role"] for v in positions) == 40,
        tools=sum(v["tools"] for v in positions) == 80,
        budget=not over and not pending and pilot <= PILOT_LIMIT and total <= 1_000_000_000,
        retrieval=ranking["dense"] >= max(ranking["sparse"], ranking["tags"])
        and evaluation["dense"]["comparable"] + evaluation["dense"]["noMatch"] >= 30
        and read(root, "thresholds") == flash_gate.LIMITS,
        technical=all(n >= RULES["technical"] * m for n, m in technical.values()),
        roles=score["final"]["accuracy"] >= RULES["accuracy"],
        macro=score["final"]["macroF1"] >= RULES["macro"],
        resolved=score["previous"]["accuracy"] >= RULES["previous"],
        grounding=bool(coverage)
        and set(coverage) == set(notes["cases"])
        and all(notes["cases"][s]["published"] == v for s, v in coverage.items()),
    )
    return dict(
        checks=checks,
        passed=all(checks.values()),
        technical=technical,
        proof=key([frozen, results, positions, approved, notes]),
        score=score,
        ranking=ranking,
        binding=contract(root),
        decision=referee.VERSION,
        dimensions=flash_run.DIM,
        thresholds=flash_gate.LIMITS,
        pilot=pilot,
    )


def initial(root, original, approval):
    """A fixed ceiling for Pro is part of the preflight, even before Flash can raise disputes."""
    if (root / "r116-freeze.json").exists():
        from tools.r11.assessment import initial as run

        return run(root, original, approval)
    gate = measure(root)
    if not gate["passed"] or approval != key(gate):
        raise ValueError("no classification admission")
    policy = Policy(root, revised=True)
    policy.stage = "initial"
    policy.refresh()
    plan = read(root, "current-corpus")
    jobs = {
        i: dict(row, jobs={"analysis": row["jobs"]["analysis"]})
        for i, row in plan.items()
        if row["jobs"]
    }
    remaining = flash_run.remaining(
        policy, {"initial": [x["jobs"] for x in jobs.values()]}, INITIAL_REVIEW
    )
    print(key(jobs), remaining, flush=True)
    flash_run._execute(root, original, policy, jobs)
    pro = Policy(root, pro=True)
    pro.stage = "initial"
    reviewed_ids = set(read(root, "r115-notes")["cases"])
    entries = disputes(root, pro, map(int, set(jobs) - reviewed_ids), INITIAL_REVIEW)
    save(root / "r115-initial-jobs.json", entries)
    execute_reviews(root, original, pro, entries, key(entries))
