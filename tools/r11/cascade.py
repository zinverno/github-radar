"""One private binary control. Labels never enter Flash requests or the projection."""

import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.r11 import (
    assessment,
    binary,
    compact,
    extended,
    flash,
    flash_run,
    negative,
    risk,
    study,
    unseen,
)
from tools.r11.acquire import now
from tools.r11.binary_metrics import breakdown, criteria
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.unseen import lock, read

VERSION = "binary-cascade-1"
SEED = "github-radar/r119/binary/one-draw"
SIZE = 150


def panel(root, money, at):
    seen = assessment.exclusions(root, money, at)
    for tag in ("r116", "r117", "r118"):
        seen.update(read(root, tag + "-panel")["ids"])
    for tag in ("r117", "r118", "r119"):
        seen.update(read(root, tag + "-exposed"))
    active = set(map(int, binary.remaining_plan(root)))
    blocked = set()
    for i in seen:
        if (root / f"flash-docs/{i}.json").exists():
            doc = study.source(root, i)
            if doc["lines"]:
                blocked.add(key([s for _, s in doc["analysis_lines"]]))
                blocked.update(unseen.fingerprints(study.full(root, doc)))
    pool = []
    for row, _, raw, prints in unseen.pool(root, seen):
        if row["id"] not in active:
            continue
        doc = study.source(root, row["id"])
        prints.add(key([s for _, s in doc["analysis_lines"]]))
        if doc["full_hash"] != key(raw):
            raise ValueError("unbound original")
        extra = bool(unseen.EXTRA.search("\n".join(s for _, s in raw)))
        pool.append((row, doc["analysis_partial"], extra, prints))
    eligible = []
    for row, partial, extra, prints in sorted(pool, key=lambda v: key([SEED, v[0]["id"]])):
        if not prints & blocked:
            blocked.update(prints)
            eligible.append((row, partial, extra))
    chosen = binary.select(eligible)
    ids = sorted(chosen, key=lambda i: key(["display", SEED, i]))
    if len(ids) != SIZE or set(ids) & seen:
        raise ValueError("invalid study membership")
    return dict(
        at=at,
        seed=SEED,
        ids=ids,
        excluded=key(sorted(seen)),
        eligible=len(eligible),
        strata=dict(Counter(chosen.values())),
        method=key(chosen),
        sources=[study.source(root, i)["full_hash"] for i in ids],
    )


def draw(root):
    if (root / "r119-panel.json").exists():
        raise ValueError("only one draw")
    p = Policy(root, revised=True)
    with closing(sqlite3.connect(p.path)) as money:
        data = panel(root, money, now())
    lock(root, "r119-panel", data)
    plan = assessment.primary_plan(root, data["ids"])
    return (
        key(data),
        data["eligible"],
        data["strata"],
        flash_run.remaining(p, {"control": [x["jobs"] for x in plan.values()]}),
    )


def blocks(plan, control):
    remaining = sorted(plan.keys() - control.keys(), key=lambda s: key([SEED, "bulk", int(s)]))
    if len(control) != SIZE or not control.keys() <= plan.keys():
        raise ValueError("invalid study")
    return {
        "pilot": [sorted(control, key=int)],
        "initial": [remaining[j : j + SIZE] for j in range(0, len(remaining), SIZE)],
    }


def budget(plan, control, used):
    def total(group):
        return sum(row["jobs"]["analysis"]["maximum"] for row in group.values())

    first = total(control)
    all_flash = total(plan)
    groups = blocks(plan, control)
    for quota in range(20, 0, -1):
        extra = sum(len(b) * quota // SIZE for b in groups["initial"])
        pilot = first + quota * negative.maximum()
        project = all_flash + (extra + quota) * negative.maximum()
        if used["pilot"] + pilot <= study.PILOT_LIMIT and used["total"] + project <= 1_000_000_000:
            return dict(
                quota=quota,
                proInitial=extra,
                flashControl=first,
                flashAll=all_flash,
                pilot=pilot,
                project=project,
                used=used,
            )
    raise ValueError("no room for independent review")


def binding(root):
    from github_radar import local_search, passages

    return key(
        [
            binary.binding(root),
            {
                k: key(Path(__file__).with_name(k + ".py").read_text())
                for k in ("negative", "risk", "compact", "cascade")
            },
            [key(Path(m.__file__).read_text()) for m in (passages, local_search)],
            {
                k: key(read(root, k))
                for k in (
                    "quality-r118",
                    "r118-freeze",
                    "r119-diagnostic",
                    "r119-semantic",
                    "r119-neighbors",
                    "r119-exposed",
                    "r115-labels",
                    "r116-labels",
                    "local-index",
                    "state/private-review",
                    "control",
                )
            },
        ]
    )


def freeze(root, p, *, create=False):
    data = read(root, "r119-panel")
    refs = read(root, "r119-labels")
    extended.validate_labels(root, data, refs)
    plan = binary.remaining_plan(root)
    control = assessment.primary_plan(root, data["ids"])
    frozen = None if create else read(root, "r119-freeze")
    if create:
        if (root / "r119-freeze.json").exists() or (root / "quality-r119.json").exists():
            raise ValueError("registration already exists")
        with closing(sqlite3.connect(p.path)) as money:
            if panel(root, money, data["at"]) != data:
                raise ValueError("changed selection")
            if {r[0] for r in money.execute("select job from charges")} & {
                r["jobs"]["analysis"]["job"] for r in plan.values()
            }:
                raise ValueError("already paid")
        p.refresh()
        Policy(root, pro=True).refresh()
        used = flash_run.remaining(p, {})
    else:
        used = frozen["budget"]["used"]
    for s, v in control.items():
        doc = study.source(root, int(s))
        if (
            v != plan[s]
            or flash_run.jobs(p, int(s), doc)["analysis"] != v["jobs"]["analysis"]
            or (create and flash_run.prepare(root, int(s), p.count["analysis"]) != doc)
        ):
            raise ValueError("unverified control")
    dev, positions = assessment.development(root, p, primary=True)
    if (
        {k: len(v) for k, v in dev.items()} != {"pilot": 95, "challenges": 2}
        or len(positions) != 40
        or not all(x["role"] and x["tools"] == 2 for x in positions)
        or not all(
            sum(x["technical"] for x in g.values()) >= len(g) * study.RULES["technical"]
            for g in dev.values()
        )
    ):
        raise ValueError("prior checks failed")
    binary.verify_fields(root, dev)
    quote = budget(plan, control, used)
    bound = dict(
        panel=key(data),
        labels=key(refs),
        version=VERSION,
        prompt=flash.VERSION,
        schema=key(flash.SCHEMA),
        pro=compact.PRO,
        operation=negative.VERSION,
        model=p.cfg,
        binding=binding(root),
        development=key([dev, positions]),
        blocks=blocks(plan, control),
        plan=control,
        initial=key({s: v for s, v in plan.items() if s not in control}),
        quota=quote["quota"],
        budget=quote,
        metrics="accuracy>9/10;macro>=.80;old>=.85;technical>=.98;all checks",
        risk=risk.THRESHOLD,
        proLimit=[negative.LIMIT, negative.OUTPUT],
        seed=SEED,
    )
    if create:
        frozen = dict(bound, at=now())
        lock(root, "r119-freeze", frozen)
    if frozen != dict(bound, at=frozen["at"]) or frozen["at"] <= refs["at"]:
        raise ValueError("changed registration")
    return frozen


def checkpoint(root, name, data, write):
    from tools.r11.acquire import save

    if write and not (root / (name + ".json")).exists():
        save(root / (name + ".json"), data)
    if read(root, name) != data:
        raise ValueError("changed checkpoint")


def eligible(root, p, frozen, phase, index, rows):
    ids = frozen["blocks"][phase][index]
    if set(rows) != set(ids):
        raise ValueError("incomplete primary block")
    features = read(root, "r119-semantic")
    risk_scores = risk.rank(root, rows, features, read(root, "r119-neighbors"))
    selected = risk.select(risk_scores, len(ids), frozen["quota"])
    specs = {}
    for s in selected:
        doc = study.source(root, int(s))
        specs[s] = negative.request(
            doc,
            rows[s],
            study.full(root, doc),
            features.get(s, [0, []]),
            p.count["analysis"],
            frozen["binding"],
        )
    return specs


def send(root, p, phase, block, specs, registration, after):
    import time
    from concurrent.futures import ThreadPoolExecutor

    from tools.r11.vectors import visible

    auth = compact.Compact(root, phase, registration, block, specs)
    auth.refresh()
    todo = []
    with closing(sqlite3.connect(p.path)) as db:
        for s, spec in specs.items():
            raw = study.full(root, study.source(root, int(s)))
            if compact.cached(db, int(s), phase, spec, after, raw) is None:
                todo.append((int(s), spec, raw))
    if not todo:
        return
    flash_run.remaining(auth, {}, sum(item[1]["maximum"] for item in todo))
    rows = {r["id"]: r for r in read(root, "replacement/union") + read(root, "rank/top")["rows"]}
    ids = [i for i, _, _ in todo]
    with closing(sqlite3.connect(root / "state/store.db")) as db:
        if visible(root, root / "replacement", db, [rows[i] for i in ids]) != set(ids):
            raise ValueError("withdrawn before compact review")
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = []
        for i, spec, raw in todo:
            futures.append(pool.submit(compact.submit, auth, i, spec, raw, after))
            time.sleep(0.3)
        for f in futures:
            f.result()


def process(root, p, frozen, phase, index, *, write=False):
    ids = frozen["blocks"][phase][index]
    plan = assessment.primary_plan(root, map(int, ids))
    if write:
        if frozen != read(root, "r119-freeze") or phase not in ("pilot", "initial"):
            raise ValueError("unregistered block")
        if phase == "initial":
            gate = read(root, "quality-r119")
            approval = read(root, "r119-initial")
            require(gate, frozen, approval["gate"])
            if approval["plan"] != frozen["initial"]:
                raise ValueError("unapproved manifest")
        elif plan != frozen["plan"] or (root / "quality-r119.json").exists():
            raise ValueError("closed or changed pilot")
    tag = f"r119-{phase}-{index}"
    if write and not (root / (tag + "-requests.json")).exists():
        p.stage = phase
        extended._execute(root, p, plan)
    rows = assessment.results(root, p, map(int, ids), frozen["at"], primary=True)
    binary.verify_fields(root, {"primary": rows})
    specs = eligible(root, p, frozen, phase, index, rows)
    registration = key(frozen)
    pending = dict(
        ids=ids,
        phase=phase,
        registration=registration,
        primary=key(rows),
        jobs={s: key(v) for s, v in specs.items()},
    )
    checkpoint(root, tag + "-requests", pending, write)
    if write and specs and not (root / (tag + "-final.json")).exists():
        send(root, p, phase, tag + "-requests", specs, registration, frozen["at"])
    decisions = {}
    with closing(sqlite3.connect(p.path)) as db:
        for s, row in rows.items():
            job = plan[s]["jobs"]["analysis"]
            settlement = db.execute(
                "select phase,held,status from charges where job=?", (job["job"],)
            ).fetchone()
            if not settlement or settlement[:2] != (phase, job["maximum"]):
                raise ValueError("incorrect Flash receipt")
            if row["technical"] and db.execute(
                "select provider from usage where job=?", (job["job"],)
            ).fetchone() != ("DeepInfra",):
                raise ValueError("incorrect Flash route")
            receipt = dict(status="not-selected", result=None)
            if s in specs:
                raw = study.full(root, study.source(root, int(s)))
                receipt = compact.cached(db, int(s), phase, specs[s], frozen["at"], raw)
                if not receipt:
                    raise ValueError("missing review")
            final = negative.final(row["first"], receipt["status"], receipt["result"])
            decisions[s] = dict(
                first=row["first"],
                flashStatus=settlement[2],
                proof=row["proof"],
                final=final,
                review=receipt,
                request=specs.get(s),
                source="pro" if final == "ai" else "flash",
            )
    checkpoint(root, tag + "-final", decisions, write)
    return rows, decisions


def score(root, decisions):
    from tools.r11.binary_metrics import LABELS, metrics

    previous = {x["id"] for x in read(root, "control") if x["role"] == "unknown"}
    values = []
    for case in read(root, "r119-labels")["cases"]:
        i = case["id"]
        doc = study.source(root, i)
        d = decisions[str(i)]
        # The binary scorer treats the two AI roles identically. Use a binary alias only in metrics.
        final = "primary" if d["final"] == "ai" else d["final"]
        chars = sum(len(s) for _, s in study.full(root, doc))
        values.append(
            [case["role"], d["first"], final, i in previous, doc["analysis_partial"], chars]
        )

    def report(col):
        rows = [[r[0], r[col], r[3], r[4]] for r in values]
        result = breakdown(rows)
        for name, low, high in (
            ("short", 0, 2500),
            ("medium", 2500, 12000),
            ("long", 12000, float("inf")),
        ):
            result[name] = metrics((r[0], r[col]) for r in values if low <= r[5] < high)
        return result

    changes = Counter(LABELS[t] for t, b, c, *_ in values if b != c)
    stats = Counter(v["review"]["status"] for v in decisions.values())
    return dict(
        firstBinary=report(1),
        binary=report(2),
        fixed=changes["ai"],
        regressed=changes["non-ai"],
        reviewed=SIZE - stats["not-selected"],
        reviews=dict(stats),
    )


def measure(root, p, frozen):
    control, decisions = process(root, p, frozen, "pilot", 0)
    data, positions = assessment.development(root, p, primary=True)
    data["control"] = control
    fields = binary.verify_fields(root, data)
    result = assessment.summarize(root, p, frozen, data, positions, "r119", VERSION)
    result.update(
        score(root, decisions), fields=fields, registration=key(frozen), answers=key(decisions)
    )
    checks = result["checks"]
    checks.pop("roles")
    checks.update(criteria(result["binary"]))
    checks["grounding"] = fields.get("validated") == sum(x[0] for x in result["technical"].values())
    result["passed"] = all(checks.values())
    return result


def require(gate, frozen, approval):
    if (
        gate["registration"] != key(frozen)
        or not gate["passed"]
        or not all(gate["checks"].values())
        or key(gate) != approval
        or gate["decision"] != VERSION
    ):
        raise ValueError("no matching bulk admission")


def run(root, registration):
    import fcntl

    with (root / "r119-worker.lock").open("a") as mutex:
        fcntl.flock(mutex, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return execute(root, registration)


def execute(root, registration):
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    if key(frozen) != registration:
        raise ValueError("wrong registration")
    if not (root / "quality-r119.json").exists():
        Policy(root, pro=True).refresh()
        process(root, p, frozen, "pilot", 0, write=True)
    gate = measure(root, p, frozen)
    checkpoint(root, "quality-r119", gate, True)
    print(now(), gate["checks"], gate["binary"]["all"], gate["reviews"], flush=True)
    if not gate["passed"]:
        return gate
    # Re-open every receipt and both model outputs before exposing any bulk capacity.
    require(measure(root, p, frozen), frozen, key(gate))
    p.stage = "initial"
    plan = {s: v for s, v in binary.remaining_plan(root).items() if s not in frozen["plan"]}
    if key(plan) != frozen["initial"]:
        raise ValueError("wrong bulk plan")
    remaining = frozen["blocks"]["initial"]
    extra = (
        sum(
            len(b) * frozen["quota"] // SIZE
            for j, b in enumerate(remaining)
            if not (root / f"r119-initial-{j}-final.json").exists()
        )
        * negative.maximum()
    )
    flash_run.remaining(p, {"initial": [x["jobs"] for x in plan.values()]}, extra)
    checkpoint(root, "r119-initial", dict(gate=key(gate), plan=key(plan)), True)
    for j in range(len(remaining)):
        if not (root / f"r119-initial-{j}-final.json").exists():
            Policy(root, pro=True).refresh()
        process(root, p, frozen, "initial", j, write=True)
        print(now(), "verified block", j + 1, len(remaining), flush=True)
    return gate
