"""One preregistered primary-only Flash study. Never send grades to the worker."""

import sqlite3
from collections import Counter
from contextlib import closing

from tools.r11 import assessment, flash_run, study, unseen
from tools.r11.acquire import now
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.unseen import lock, read

SEED = "github-radar/r117/one-draw"
SIZE = 150
VERSION = "primary-only-1"


def select(pool):
    """Enrich two feature signals and include truncated and full inputs."""
    chosen = {}
    for name, count, match in (
        ("prior-auxiliary", 22, lambda r, partial, extra: r["role"] == "auxiliary"),
        ("feature-long", 6, lambda r, partial, extra: extra and partial),
        ("feature", 18, lambda r, partial, extra: extra and not partial),
        ("unknown-long", 10, lambda r, partial, extra: partial and r["role"] == "unknown"),
        ("localized", 12, lambda r, partial, extra: r["lang"] not in ("en", "und")),
        ("unknown", 32, lambda r, partial, extra: r["role"] == "unknown"),
        ("mixed", 50, lambda r, partial, extra: True),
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
    seen.update(read(root, "r116-panel")["ids"])
    seen.update(read(root, "r117-exposed"))
    blocked = set()
    for i in seen:
        if (root / f"flash-docs/{i}.json").exists():
            doc = study.source(root, i)
            if doc["lines"]:
                blocked.add(key([s for _, s in doc["analysis_lines"]]))
                blocked.update(unseen.fingerprints(study.full(root, doc)))
    pool = []
    for r, _, raw, prints in sorted(unseen.pool(root, seen), key=lambda v: key([SEED, v[0]["id"]])):
        text = "\n".join(s for _, s in raw)
        if not 350 <= len(text) <= 48_000:
            continue
        doc = study.source(root, r["id"])
        prints.add(key([s for _, s in doc["analysis_lines"]]))
        if prints & blocked or doc["full_hash"] != key(raw):
            continue
        blocked.update(prints)
        pool.append((r, doc["analysis_partial"], bool(unseen.EXTRA.search(text))))
    chosen = select(pool)
    ids = sorted(chosen, key=lambda i: key(["display", SEED, i]))
    if len(ids) != SIZE or set(ids) & seen:
        raise ValueError("invalid study membership")
    return dict(
        at=at,
        seed=SEED,
        ids=ids,
        excluded=key(sorted(seen)),
        strata=dict(Counter(chosen.values())),
        method=key(chosen),
        sources=[study.source(root, i)["full_hash"] for i in ids],
    )


def draw(root):
    if (root / "r117-panel.json").exists():
        raise ValueError("only one draw")
    p = Policy(root, revised=True)
    with closing(sqlite3.connect(p.path)) as money:
        data = panel(root, money, now())
    lock(root, "r117-panel", data)
    plan = assessment.primary_plan(root, data["ids"])
    return (
        key(data),
        data["strata"],
        flash_run.remaining(p, {"control": [x["jobs"] for x in plan.values()]}),
    )


def binding(root):
    from pathlib import Path

    files = ("extended", "rotation", "batch", "credential", "sources")
    return key(
        [
            assessment.binding(root),
            {n: key(Path(__file__).with_name(n + ".py").read_text()) for n in files},
            {
                n: key(read(root, n))
                for n in (
                    "r117-exposed",
                    "r116-notes",
                    "r116-freeze",
                    "quality-r116",
                    "r116-control-jobs",
                    "r117-panel",
                    "replacement/selection",
                )
            },
        ]
    )


def validate_labels(root, data, labels):
    from tools.r11.quality import CLASSES

    if (
        len(data["ids"]) != SIZE
        or len(set(data["ids"])) != SIZE
        or labels["panel"] != key(data)
        or not labels["reviewer"]
        or not set(CLASSES) <= {x["role"] for x in labels["cases"]}
        or not data["at"] < labels["at"]
    ):
        raise ValueError("unbound labels")
    for i, case in zip(data["ids"], labels["cases"], strict=True):
        doc = study.source(root, i)
        lines = dict(study.full(root, doc))
        if (
            case["id"] != i
            or doc["status"] != "author"
            or case["source"] != doc["full_hash"]
            or not case["cites"]
            or case["role"] not in (*CLASSES, "unknown")
            or any(not c["quote"] or c["quote"] != lines[c["line"]][:320] for c in case["cites"])
        ):
            raise ValueError("changed reference")


def freeze(root, p, *, create=False):
    from tools.r11 import review

    data = read(root, "r117-panel")
    labels = read(root, "r117-labels")
    validate_labels(root, data, labels)
    plan = assessment.primary_plan(root, data["ids"])
    with closing(sqlite3.connect(p.path)) as money:
        if data != panel(root, money, data["at"]):
            raise ValueError("changed selection")
        for i in data["ids"]:
            d = flash_run.prepare(root, i, p.count["analysis"])
            op = plan[str(i)]["jobs"]["analysis"]
            if d != study.source(root, i) or op != flash_run.jobs(p, i, d)["analysis"]:
                raise ValueError("changed Flash input or ceiling")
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
    bound = dict(
        labels=key(labels),
        panel=key(data),
        binding=binding(root),
        development=key([dev, positions]),
        plan=plan,
    )
    if create:
        flash_run.remaining(p, {"control": [x["jobs"] for x in plan.values()]})
        lock(root, "r117-freeze", dict(bound, at=now()))
    frozen = read(root, "r117-freeze")
    if frozen != dict(bound, at=frozen["at"]) or frozen["at"] <= labels["at"]:
        raise ValueError("changed registration")
    return frozen


def _execute(root, p, plan):
    if p.cfg != study.REVISED or p.stage not in ("pilot", "initial"):
        raise ValueError("unapproved Flash policy")
    if not plan or any(set(row["jobs"]) != {"analysis"} for row in plan.values()):
        raise ValueError("primary analysis only")
    for s, row in plan.items():
        doc = study.source(root, int(s))
        if row["jobs"]["analysis"] != flash_run.jobs(p, int(s), doc)["analysis"]:
            raise ValueError("unverified analysis job")
    p.refresh()
    print(flash_run.remaining(p, {p.stage: [r["jobs"] for r in plan.values()]}), flush=True)
    return flash_run._execute(root, root / "replacement", p, plan)


def control(root, digest):
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    if key(frozen) != digest:
        raise ValueError("unapproved registration")
    return _execute(root, p, frozen["plan"])


def experiment(root, p, frozen):
    data, positions = assessment.development(root, p, primary=True)
    data["control"] = assessment.results(
        root, p, map(int, frozen["plan"]), frozen["at"], primary=True
    )
    return data, positions


def strict(gate):
    # This study requires strictly more than 90%, without rounding.
    gate["checks"]["roles"] = gate["score"]["final"]["accuracy"] > study.RULES["accuracy"]
    gate["passed"] = all(gate["checks"].values())
    return gate


def measure(root):
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    data, positions = experiment(root, p, frozen)
    return strict(assessment.summarize(root, p, frozen, data, positions, "r117", VERSION))


def remaining_plan(root):
    used = read(root, "r117-freeze")["plan"]
    return {s: v for s, v in assessment.remaining_plan(root).items() if s not in used}


def initial(root, approval):
    from tools.r11.quality import require

    gate = require(root, approval)
    if gate["decision"] != VERSION or gate != read(root, "quality-r117"):
        raise ValueError("unapproved primary run")
    p = Policy(root, revised=True)
    p.stage = "initial"
    plan = remaining_plan(root)
    manifest = dict(gate=approval, plan=key(plan))
    if not (root / "r117-initial.json").exists():
        lock(root, "r117-initial", manifest)
    if manifest != read(root, "r117-initial"):
        raise ValueError("different initial manifest")
    return _execute(root, p, plan)


def finish(root):
    """Recheck the sealed evidence before spending. A failed gate still permits local views."""
    gate = measure(root)
    if not (root / "r117-notes.json").exists():
        raise ValueError("incomplete audit")
    if not (root / "quality-r117.json").exists():
        lock(root, "quality-r117", gate)
    if read(root, "quality-r117") != gate:
        raise ValueError("changed gate")
    print(key(gate), gate["checks"], flush=True)
    if gate["passed"]:
        initial(root, key(gate))
    return gate


def projection(root, p):
    """Preserve already audited cards exactly, even when the new gate rejects bulk."""
    from tools.r11.quality import require

    previous = read(root, "r116-freeze")
    saved, positions = assessment.experiment(root, p, previous)
    notes = read(root, "r116-notes")
    assessment.inspect_fields(saved, notes["cases"])
    historical = read(root, "quality-r116")
    if (
        key(historical) != "46647beb8db08ae9afe0e6fd6d6760594b7642990f455f23c19b9c989fcac11a"
        or key([previous, saved, positions, notes]) != historical["proof"]
    ):
        raise ValueError("changed historical proof")
    frozen = freeze(root, p)
    data, _ = experiment(root, p, frozen)
    if (root / "r117-notes.json").exists():
        notes = read(root, "r117-notes")
        if notes["freeze"] != key(frozen):
            raise ValueError("stale audit")
        assessment.inspect_fields(data, notes["cases"])
    saved["extended"] = data["control"]
    if (root / "r117-initial.json").exists():
        plan = remaining_plan(root)
        approval = key(read(root, "quality-r117"))
        require(root, approval)
        if read(root, "r117-initial") != dict(gate=approval, plan=key(plan)):
            raise ValueError("unbound initial")
        saved["initial"] = assessment.results(root, p, map(int, plan), primary=True)
    return saved
