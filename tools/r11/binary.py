"""One private binary control. Labels never enter Flash requests or the projection."""

import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.r11 import assessment, extended, flash, flash_run, study, unseen
from tools.r11.acquire import now
from tools.r11.binary_metrics import breakdown, criteria
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.unseen import lock, read

VERSION = "binary-flash-1"
SEED = "github-radar/r118/binary/one-draw"
SIZE = 150


def select(pool):
    chosen = {}
    for name, count, match in (
        ("previous-feature", 8, lambda r, p, f: r["role"] == "auxiliary"),
        ("feature", 18, lambda r, p, f: f),
        ("long", 18, lambda r, p, f: p),
        ("localized", 20, lambda r, p, f: r["lang"] not in ("en", "und")),
        ("unknown", 32, lambda r, p, f: r["role"] == "unknown"),
        ("ordinary", 20, lambda r, p, f: r["role"] == "other" and not f),
        ("mixed", 34, lambda r, p, f: True),
    ):
        for row, partial, extra in pool:
            if row["id"] not in chosen and match(row, partial, extra):
                chosen[row["id"]] = name
                count -= 1
                if not count:
                    break
        if count:
            raise ValueError("insufficient eligible documents")
    return chosen


def panel(root, money, at):
    seen = assessment.exclusions(root, money, at)
    for tag in ("r116", "r117"):
        seen.update(read(root, tag + "-panel")["ids"])
    for tag in ("r117", "r118"):
        seen.update(read(root, tag + "-exposed"))
    active = set(map(int, extended.remaining_plan(root)))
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
    chosen = select(eligible)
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
    if (root / "r118-panel.json").exists():
        raise ValueError("only one draw")
    p = Policy(root, revised=True)
    with closing(sqlite3.connect(p.path)) as money:
        data = panel(root, money, now())
    lock(root, "r118-panel", data)
    plan = assessment.primary_plan(root, data["ids"])
    return (
        key(data),
        data["eligible"],
        data["strata"],
        flash_run.remaining(p, {"control": [x["jobs"] for x in plan.values()]}),
    )


def binding(root):
    return key(
        [
            extended.binding(root),
            {
                name: key(Path(__file__).with_name(name + ".py").read_text())
                for name in ("binary", "binary_metrics", "worker")
            },
            {
                name: key(read(root, name))
                for name in (
                    "r118-exposed",
                    "r117-freeze",
                    "r117-notes",
                    "quality-r117",
                    "r117-verified",
                    "rank/top",
                    "replacement/union",
                )
            },
        ]
    )


def freeze(root, p, *, create=False):
    from tools.r11 import review

    data = read(root, "r118-panel")
    labels = read(root, "r118-labels")
    extended.validate_labels(root, data, labels)
    plan = assessment.primary_plan(root, data["ids"])
    with closing(sqlite3.connect(p.path)) as money:
        if data != panel(root, money, data["at"]):
            raise ValueError("changed selection")
        for i in data["ids"]:
            d = flash_run.prepare(root, i, p.count["analysis"])
            op = plan[str(i)]["jobs"]["analysis"]
            if d != study.source(root, i) or op != flash_run.jobs(p, i, d)["analysis"]:
                raise ValueError("changed input or upper bound")
            if create and review.payment(money, op["job"]):
                raise ValueError("previous response")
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
        raise ValueError("failed preconditions")
    bulk = remaining_plan(root)
    bound = dict(
        labels=key(labels),
        panel=key(data),
        binding=binding(root),
        development=key([dev, positions]),
        plan=plan,
        model=p.cfg,
        version=VERSION,
        prompt=flash.VERSION,
        schema=key(flash.SCHEMA),
        initial=key(bulk),
        maximum={
            k: sum(item["jobs"]["analysis"]["maximum"] for item in group.values())
            for k, group in (("pilot", plan), ("initial", bulk))
        },
    )
    if create:
        p.refresh()
        pilot = flash_run.remaining(p, {"control": [x["jobs"] for x in plan.values()]})
        if pilot["maximum"] != bound["maximum"]["pilot"]:
            raise ValueError("unexpected control cache")
        lock(root, "r118-freeze", dict(bound, at=now()))
    frozen = read(root, "r118-freeze")
    if frozen != dict(bound, at=frozen["at"]) or frozen["at"] <= labels["at"]:
        raise ValueError("changed registration")
    return frozen


def remaining_plan(root):
    used = set(map(str, read(root, "r118-panel")["ids"]))
    return {s: v for s, v in extended.remaining_plan(root).items() if s not in used}


def verify_fields(root, groups):
    """Check lineage and redaction, never certify the semantics of automated fields."""
    from tools.r11 import claims

    counts = Counter()
    for rows in groups.values():
        for s, row in rows.items():
            if not row["technical"]:
                counts["failed"] += 1
                continue
            doc = study.source(root, int(s))
            lines = set(map(tuple, doc["analysis_lines"]))
            entry = row["entry"]
            allowed = study.reviewed(row, None)
            inventory = claims.inventory(entry)
            if row["role"] != row["first"] or entry["fullText"] != doc["full_hash"]:
                raise ValueError("unbound primary")
            for k in allowed:
                refs = inventory[k]["evidence"]
                if not refs and not k.endswith(".absent"):
                    raise ValueError("missing reference")
                if any((e["line"], e["quote"]) not in lines for e in refs):
                    raise ValueError("changed reference")
            claims.redact(entry, allowed)
            counts["validated"] += 1
            counts["visible"] += len(allowed)
            counts["masked"] += len(inventory) - len(allowed)
    return dict(counts)


def scores(root, results):
    old = {x["id"]: x["role"] for x in read(root, "control")}
    return [
        [
            x["role"],
            results[str(x["id"])]["first"],
            old[x["id"]] == "unknown",
            study.source(root, x["id"])["analysis_partial"],
        ]
        for x in read(root, "r118-labels")["cases"]
    ]


def measure(root):
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    data, positions = extended.experiment(root, p, frozen)
    fields = verify_fields(root, data)
    result = assessment.summarize(root, p, frozen, data, positions, "r118", VERSION)
    result["binary"] = breakdown(scores(root, data["control"]))
    result["fields"] = fields
    checks = result["checks"]
    # Preserve the three-way diagnostics. Only binary role metrics govern this gate.
    checks.pop("roles")
    checks.update(criteria(result["binary"]))
    checks["grounding"] = fields.get("validated") == sum(x[0] for x in result["technical"].values())
    result["passed"] = all(checks.values())
    return result


def control(root, digest):
    p = Policy(root, revised=True)
    registration = freeze(root, p)
    if key(registration) != digest:
        raise ValueError("unapproved registration")
    return extended._execute(root, p, registration["plan"])


def initial(root, approval):
    from tools.r11.quality import require

    gate = require(root, approval)
    if gate["decision"] != VERSION or gate != read(root, "quality-r118"):
        raise ValueError("unapproved binary run")
    p = Policy(root, revised=True)
    p.stage = "initial"
    plan = remaining_plan(root)
    manifest = dict(gate=approval, plan=key(plan))
    if manifest["plan"] != read(root, "r118-freeze")["initial"]:
        raise ValueError("changed bulk membership")
    if not (root / "r118-initial.json").exists():
        lock(root, "r118-initial", manifest)
    if manifest != read(root, "r118-initial"):
        raise ValueError("changed initial manifest")
    return extended._execute(root, p, plan)


def finish(root):
    gate = measure(root)
    if not (root / "quality-r118.json").exists():
        lock(root, "quality-r118", gate)
    if gate != read(root, "quality-r118"):
        raise ValueError("changed gate")
    print(key(gate), gate["checks"], gate["binary"]["all"], flush=True)
    if gate["passed"]:
        initial(root, key(gate))
    return gate


def projection(root):
    """Preserve old review masks. The reference roles never modify an answer."""
    gate = measure(root)
    if gate != read(root, "quality-r118"):
        raise ValueError("changed assessment")
    p = Policy(root, revised=True)
    saved = read(root, "r117-verified")
    if key(saved) != "a803f00ed33a43992fd71aa72b1d166e4f2b62ab42e818b339fa2dac1ccad96c":
        raise ValueError("unbound previous projection")
    entries = saved["arbitrations"]
    frozen = read(root, "r118-freeze")
    plans = [(frozen["plan"], frozen["at"])]
    if (root / "r118-initial.json").exists():
        plan = remaining_plan(root)
        if not gate["passed"] or read(root, "r118-initial") != dict(gate=key(gate), plan=key(plan)):
            raise ValueError("unapproved initial")
        plans.append((plan, frozen["at"]))
    for jobs, after in plans:
        results = assessment.results(root, p, map(int, jobs), after, primary=True)
        verify_fields(root, {"results": results})
        if entries.keys() & results.keys():
            raise ValueError("duplicate membership")
        entries.update({s: v for s, v in results.items() if v["technical"]})
    return dict(
        arbitrations=entries,
        audits=saved["audits"],
        binding=gate["binding"],
        reviewedBy=VERSION,
        local=read(root, "local-index"),
        binaryPassed=gate["passed"],
    )
