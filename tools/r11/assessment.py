"""One final blind panel. A prior vector is not a classification or an annotation."""

import re
import sqlite3
from collections import Counter
from contextlib import closing

from tools.r11 import flash_run, review, study, unseen
from tools.r11.acquire import now
from tools.r11.pricing import Policy
from tools.r11.publish import key
from tools.r11.unseen import lock, read

SEED = "github-radar/r116/only"
OPTION = re.compile(
    r"(?i)\b(?:optional(?:ly)?|integrated|built.in|also supports?|plugin|assistant|"
    r"auto.complete|copilot|transcri(?:be|ption)|summari[zs]\w*|smart|recognition|"
    r"enhancement|semantic search|mcp server)\b|智能|助手|可选|集成|识别|插件|"
    r"ассистент|распознав|опционал"
)
AI = re.compile(
    r"(?i)\b(?:ai|rag|llms?|gpt|openai|gemini|claude|ollama|whisper|mcp|neural|"
    r"ml|machine learning|deep learning|transformers?|embeddings?|models?|ии)\b|"
    r"智能|模型|机器学习|深度学习|нейросет"
)


def exclusions(root, money, at):
    seen = unseen.exclusions(root) | set(read(root, "r115-panel")["ids"])
    seen.update(read(root, "r115-start")["excluded"])
    seen.update(read(root, "r116-exposed"))
    seen.update(
        i
        for (i,) in money.execute(
            "select distinct repo from usage join charges using(job) "
            "where stamp<=? and operation='analysis'",
            (at,),
        )
    )
    active = set(map(int, read(root, "current-corpus")))
    seen.update(x["id"] for x in read(root, "control") if x["id"] not in active)
    return seen


def panel(root, money, at):
    seen = exclusions(root, money, at)
    blocked = set()
    for i in seen:
        if (root / f"flash-docs/{i}.json").exists():
            doc = study.source(root, i)
            if doc["lines"]:
                blocked.add(key([s for _, s in doc["analysis_lines"]]))
                blocked.update(unseen.fingerprints(study.full(root, doc)))
    pool = []
    for r, d, raw, prints in sorted(unseen.pool(root, seen), key=lambda v: key([SEED, v[0]["id"]])):
        text = "\n".join(s for _, s in raw)
        if not 350 <= len(text) <= 4600:
            continue
        doc = study.source(root, r["id"])
        prints.add(key([s for _, s in doc["analysis_lines"]]))
        if prints & blocked or doc["full_hash"] != key(raw):
            continue
        blocked.update(prints)
        pool.append((r, len(text), bool(OPTION.search(text) and AI.search(text))))
    chosen = {}
    # Cap reading volume before the draw, so every retained source can be read end to end.
    for name, n, match in (
        ("feature", 18, lambda r, size, f: f and size <= 2600),
        ("long", 5, lambda r, size, f: size >= 3000 and r["role"] == "unknown"),
        (
            "localized",
            7,
            lambda r, size, f: (
                r["lang"] not in ("en", "und") and size <= 1800 and r["role"] == "unknown"
            ),
        ),
        ("unknown", 34, lambda r, size, f: size <= 1500 and r["role"] == "unknown"),
        ("mixed", 64, lambda r, size, f: size <= 1600),
    ):
        if name == "unknown":
            n -= sum(r["id"] in chosen and r["role"] == "unknown" for r, _, _ in pool)
        if name == "mixed":
            n -= len(chosen)
        for r, size, f in pool:
            if n <= 0:
                break
            if r["id"] not in chosen and match(r, size, f):
                chosen[r["id"]] = name
                n -= 1
    ids = sorted(chosen, key=lambda i: key(["display", SEED, i]))
    if (
        len(ids) != 64
        or set(ids) & seen
        or sum(r["id"] in chosen and r["role"] == "unknown" for r, _, _ in pool) < 30
    ):
        raise ValueError("ineligible panel")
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
    if (root / "r116-panel.json").exists():
        raise ValueError("only one draw")
    with closing(sqlite3.connect(Policy(root, revised=True).path)) as money:
        data = panel(root, money, now())
    lock(root, "r116-panel", data)
    return key(data), data["strata"]


def annotate(root, refs, *, version="r116"):
    data = read(root, version + "-panel")
    cases = []
    for i, marks in zip(data["ids"], refs, strict=True):
        doc = study.source(root, i)
        lines = dict(study.full(root, doc))
        cases.append(
            dict(
                id=i,
                source=doc["full_hash"],
                role=dict(P="primary", A="auxiliary", O="other", U="unknown")[marks[0]],
                cites=[dict(line=int(n), quote=lines[int(n)][:320]) for n in marks[1:].split(",")],
            )
        )
    result = dict(panel=key(data), reviewer="Codex", at=now(), cases=cases)
    lock(root, version + "-labels", result)
    return key(result), Counter(x["role"] for x in cases)


def primary_plan(root, ids):
    source = read(root, "current-corpus")
    return {
        str(i): dict(source[str(i)], jobs={"analysis": source[str(i)]["jobs"]["analysis"]})
        for i in ids
        if source[str(i)]["jobs"]
    }


def position_inputs(money, policy, root):
    rows = read(root, "flash-plan")["examples"][1:]
    for j, (doc, row) in enumerate(
        zip(flash_run.positions(policy.count["analysis"]), rows, strict=True)
    ):
        if flash_run.jobs(policy, 0, doc) != row:
            raise ValueError("changed positions")
        answer, proof = study.paid(money, 0, doc, policy.cfg)
        if not answer or not proof:
            raise ValueError("missing position")
        yield -(j + 1), doc, answer, proof


def referrals(root, policy, ids, positions=False):
    from tools.r11 import role

    items = {}
    with closing(sqlite3.connect(policy.path)) as money:

        def add(i, doc, first, raw):
            q = role.question(doc, raw, first, policy.count["analysis"])
            if q:
                row = review.estimate(max(i, 0), q, policy.settings())
                items[str(i)] = dict(row, allowed=True)

        for i in ids:
            doc = study.source(root, i)
            first, proof = study.paid(money, i, doc, policy.cfg)
            if not proof:
                raise ValueError("missing primary request")
            if first:
                add(i, doc, first, study.full(root, doc))
        if positions:
            for i, doc, first, _ in position_inputs(money, policy, root):
                add(i, doc, first, doc["lines"])
    return items


def execute_roles(root, policy, items):
    from concurrent.futures import ThreadPoolExecutor

    from tools.r11 import registry, role, router
    from tools.r11.vectors import visible

    policy.refresh()
    study.authorize(policy, items)
    cfg = policy.settings(flash_run.DIM)
    original = root / "replacement"
    rows = {r["id"]: r for r in read(original, "union") + read(root, "rank/top")["rows"]}
    with closing(sqlite3.connect(policy.path)) as money:
        todo = [int(i) for i, x in items.items() if not review.payment(money, x["job"])]
        positions = (
            {i: (doc, first) for i, doc, first, _ in position_inputs(money, policy, root)}
            if min(todo, default=0) < 0
            else {}
        )
    policy.approved = {items[str(i)]["job"] for i in todo}

    def send(i):
        if i < 0:
            doc, first = positions[i]
            raw = doc["lines"]
        else:
            doc = study.source(root, i)
            raw = study.full(root, doc)
            with closing(sqlite3.connect(policy.path, timeout=60)) as money:
                first, _ = study.paid(money, i, doc, policy.cfg)
        q = role.question(doc, raw, first, policy.count["analysis"])
        if not q or registry.job_key(max(0, i), q, "analysis", cfg) != items[str(i)]["job"]:
            raise ValueError("role input drift")
        try:
            if i < 0:
                router._request(policy.path, cfg, "pilot", 0, q, "analysis")
            else:
                router.perform(policy.path, cfg, policy.stage, i, q, "analysis")
            return "ready"
        except RuntimeError as err:
            if "requires review" not in str(err) and "review previous" not in str(err):
                raise
            return "failed"

    totals = Counter()
    with (
        closing(sqlite3.connect(root / "state/store.db", timeout=60)) as db,
        ThreadPoolExecutor(5) as pool,
    ):
        for j in range(0, len(todo), 20):
            part = todo[j : j + 20]
            ids = {i for i in part if i > 0}
            if ids and visible(root, original, db, [rows[i] for i in sorted(ids)]) != ids:
                raise ValueError("withdrawn")
            totals.update(pool.map(send, part))
            print(dict(totals), flush=True)
            if totals["failed"] > max(3, totals["ready"]):
                raise ValueError("role provider failed")
    return dict(totals)


def project(entry, first, proof, job, unresolved, prior=None, notes=None):
    """Reuse an inspection only for the identical claim and its original evidence."""
    from tools.r11 import claims

    checks = {}
    if prior and notes:
        study.reviewed(prior, notes)
        before = claims.evidence(prior["entry"])["fields"]
        for name, digest in claims.evidence(entry)["fields"].items():
            if before.get(name) == digest:
                checks[name] = notes["fields"][name]
    masks = claims.visibility(entry, checks, unresolved)
    return dict(
        entry=entry,
        primary=key(first),
        technical=True,
        job=job,
        proof=proof,
        checks=checks,
        first=first["role"],
        role="error" if "role" in unresolved else entry["value"]["role"],
        unresolved=unresolved,
        visibility=masks,
        seal=key([proof, masks, entry]),
    )


def resolve(
    root,
    money,
    policy,
    i,
    doc,
    first,
    payment,
    prior=None,
    notes=None,
    after=None,
    *,
    primary=False,
):
    from tools.r11 import flash, referee, registry, role

    if first is None:
        return dict(first="error", role="error", proof=payment, technical=False, entry=None)
    raw = doc["lines"] if i < 0 else study.full(root, doc)
    entry = flash.expand(first, doc)
    q = None if primary else role.question(doc, raw, first, policy.count["analysis"])
    conflicts = referee.reasons(doc, first, raw)
    conflicts.pop("role", None)
    receipt = None
    if q:
        response, receipt = study.paid(money, max(0, i), q, policy.cfg, after)
        if not receipt:
            raise ValueError("unattempted required role")
        if response:
            entry = role.apply(entry, q, response)
        else:
            conflicts["role"] = "role request failed"
    return project(
        entry,
        first,
        key([payment, receipt, entry]),
        registry.job_key(max(0, i), doc, "analysis", policy.cfg),
        conflicts,
        prior,
        notes,
    )


def prior_reviews(root):
    previous = read(root, "outcomes")
    rows = {i: row for g in previous.values() for i, row in g.items()}
    notes = read(root, "r115-notes")["cases"]
    return rows, notes


def results(root, policy, ids, after=None, *, primary=False):
    from tools.r11 import registry

    prior, notes = prior_reviews(root)
    out = {}
    with (
        closing(sqlite3.connect(policy.path)) as money,
        closing(sqlite3.connect(root / "state/store.db")) as db,
    ):
        for i in ids:
            doc = study.source(root, i)
            first, payment = study.paid(money, i, doc, policy.cfg, after)
            hit = registry.primary(db, i, doc, "analysis", policy.settings(flash_run.DIM))
            if (
                not payment
                or first != (hit[0] if hit else None)
                or db.execute("select hidden from project where id=?", (i,)).fetchone() != (0,)
            ):
                raise ValueError("unverified settlement or hidden input")
            out[str(i)] = resolve(
                root,
                money,
                policy,
                i,
                doc,
                first,
                payment,
                prior.get(str(i)),
                notes.get(str(i)),
                after,
                primary=primary,
            )
    return out


def development(root, policy, *, primary=False):
    from tools.r11.cases import CASES

    groups = study.groups(root)
    data = {name: results(root, policy, ids, primary=primary) for name, ids in groups.items()}
    positions = []
    with closing(sqlite3.connect(policy.path)) as money:
        for i, doc, first, proof in position_inputs(money, policy, root):
            j = (-i - 1) // 4
            row = resolve(root, money, policy, i, doc, first, proof, primary=primary)
            expected = {5: ("mention", ""), 6: ("comparison", "comparison")}.get(j, ("", ""))
            tools = sum(
                set(row["entry"]["claims"][k]) == set(s.split()) and k not in row["unresolved"]
                for k, s in zip(("claude", "codex"), expected, strict=True)
            )
            positions.append(dict(proof=row["proof"], role=row["role"] == CASES[j][1], tools=tools))
    return data, positions


def blind_budget(root, policy, old):
    from tools.r11.role import LIMIT, OUTPUT

    plan = primary_plan(root, read(root, "r116-panel")["ids"])
    return flash_run.remaining(
        policy,
        {
            "primary": [r["jobs"] for r in plan.values()],
            "pilot-review": [{"analysis": v} for v in old.values()],
        },
        len(plan) * (LIMIT * 132 // 10 + OUTPUT * 24 + 1000),
    )


def binding(root):
    from pathlib import Path

    files = {
        n: key(Path(__file__).with_name(n + ".py").read_text())
        for n in ("assessment", "role", "publish", "stage", "cases", "acquire", "dense")
    }
    return key(
        [
            study.contract(root),
            files,
            study.RULES,
            SEED,
            study.REVISED,
            {
                name: key(read(root, name))
                for name in (
                    "r115-panel",
                    "r115-notes",
                    "outcomes",
                    "r116-exposed",
                    "current-corpus",
                    "r116-roles",
                    "r116-panel",
                )
            },
        ]
    )


def freeze(root, policy, create=False):
    from tools.r11.quality import CLASSES

    data = read(root, "r116-panel")
    labels = read(root, "r116-labels")
    old = read(root, "r116-roles")
    with closing(sqlite3.connect(policy.path)) as money:
        if (
            data != panel(root, money, data["at"])
            or labels["panel"] != key(data)
            or not labels["reviewer"]
        ):
            raise ValueError("unbound selection")
        plan = primary_plan(root, data["ids"])
        if not set(CLASSES) <= {v["role"] for v in labels["cases"]}:
            raise ValueError("incomplete classes")
        for i, case in zip(data["ids"], labels["cases"], strict=True):
            doc = study.source(root, i)
            raw = dict(study.full(root, doc))
            if (
                case["id"] != i
                or plan[str(i)]["jobs"]["analysis"] != flash_run.jobs(policy, i, doc)["analysis"]
                or doc["full_hash"] != case["source"]
                or not case["cites"]
                or case["role"] not in (*CLASSES, "unknown")
                or any(not x["quote"] or x["quote"] != raw[x["line"]][:320] for x in case["cites"])
            ):
                raise ValueError("changed reference")
            if create and review.payment(money, plan[str(i)]["jobs"]["analysis"]["job"]):
                raise ValueError("previous response")
    if referrals(root, policy, sum(study.groups(root).values(), []), True) != old:
        raise ValueError("unbound pilot requests")
    dev, positions = development(root, policy)
    if not all(x["role"] and x["tools"] == 2 for x in positions) or not all(
        sum(x["technical"] for x in g.values()) >= len(g) * study.RULES["technical"]
        for g in dev.values()
    ):
        raise ValueError("preconditions failed")
    bound = dict(
        labels=key(labels),
        panel=key(data),
        binding=binding(root),
        development=key([dev, positions]),
        plan=plan,
    )
    if create:
        blind_budget(root, policy, old)
        lock(root, "r116-freeze", dict(bound, at=now()))
    frozen = read(root, "r116-freeze")
    if frozen != dict(bound, at=frozen["at"]) or not data["at"] < labels["at"] < frozen["at"]:
        raise ValueError("invalid registration")
    return frozen


def process(root, policy, plan, name):
    if any(set(r["jobs"]) != {"analysis"} for r in plan.values()):
        raise ValueError("analysis only")
    from tools.r11.role import LIMIT, OUTPUT

    policy.refresh()
    print(
        flash_run.remaining(
            policy,
            {name: [r["jobs"] for r in plan.values()]},
            len(plan) * (LIMIT * 132 // 10 + OUTPUT * 24 + 1000),
        ),
        flush=True,
    )
    flash_run._execute(root, root / "replacement", policy, plan)
    items = referrals(root, policy, map(int, plan))
    if not (root / (name + "-jobs.json")).exists():
        lock(root, name + "-jobs", items)
    if items != read(root, name + "-jobs"):
        raise ValueError("changed referrals")
    print(study.authorize(policy, items), flush=True)
    execute_roles(root, policy, items)


def control(root, digest):
    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    if key(frozen) != digest:
        raise ValueError("unapproved registration")
    process(root, p, frozen["plan"], "r116-control")


def experiment(root, p, frozen):
    data, positions = development(root, p)
    ids = list(map(int, frozen["plan"]))
    if referrals(root, p, ids) != read(root, "r116-control-jobs"):
        raise ValueError("unbound referrals")
    data["control"] = results(root, p, ids, frozen["at"])
    return data, positions


def inspect_fields(data, notes):
    """Review is separate from the scored role. A veto can hide but never fix a prediction."""
    from tools.r11 import claims

    rows = {s: r for group in data.values() for s, r in group.items() if r["technical"]}
    if rows.keys() != notes.keys():
        raise ValueError("incomplete audit")
    for s, row in rows.items():
        record = notes[s]
        if record["operation"] != row["proof"]:
            raise ValueError("unbound inspection")
        accepted = claims.checked(row["entry"], record)
        # Existing rejections and structural contradictions cannot be waived here.
        before = study.reviewed(row, None)
        decisions = dict(row["checks"])
        decisions.update({f: record["fields"][f] for f in before})
        masks = claims.visibility(row["entry"], decisions, row["unresolved"])
        row.update(
            visibility=masks, checks=decisions, seal=key([row["proof"], masks, row["entry"]])
        )
        visible = study.reviewed(row, None)
        if (
            visible != before & accepted
            or key(claims.redact(row["entry"], visible)) != record["published"]
        ):
            raise ValueError("changed publication")


def measure(root):
    from tools.r11 import role

    p = Policy(root, revised=True)
    frozen = freeze(root, p)
    data, positions = experiment(root, p, frozen)
    return summarize(root, p, frozen, data, positions, "r116", role.VERSION)


def summarize(root, p, frozen, data, positions, version, decision):
    from tools.r11 import flash_gate

    old = {x["id"]: x["role"] for x in read(root, "control")}
    score = study.scores(read(root, version + "-labels")["cases"], data["control"], old)
    technical = {k: [sum(r["technical"] for r in g.values()), len(g)] for k, g in data.items()}
    notes = None
    if (root / (version + "-notes.json")).exists():
        notes = read(root, version + "-notes")
        if notes["freeze"] != key(frozen):
            raise ValueError("stale audit")
        inspect_fields(data, notes["cases"])
    with closing(sqlite3.connect(p.path)) as money:
        total, over = money.execute(
            "select sum(coalesce(cost,held)),max(cost>held) from charges"
        ).fetchone()
        pilot, pending = money.execute(
            "select sum(coalesce(cost,held)),sum(status='pending') from charges where phase='pilot'"
        ).fetchone()
    evaluation = flash_gate.evaluate(
        root, read(root, "grades"), flash_gate.LIMITS["threshold"], flash_gate.LIMITS["duplicate"]
    )
    ranking = {k: v["ndcg"] for k, v in evaluation.items()}
    checks = dict(
        positions=sum(v["role"] for v in positions) == 40,
        tools=sum(v["tools"] for v in positions) == 80,
        budget=not over and not pending and pilot <= study.PILOT_LIMIT and total <= 1_000_000_000,
        retrieval=ranking["dense"] >= max(ranking["sparse"], ranking["tags"])
        and evaluation["dense"]["comparable"] + evaluation["dense"]["noMatch"] >= 30
        and read(root, "thresholds") == flash_gate.LIMITS,
        technical=all(n >= study.RULES["technical"] * m for n, m in technical.values()),
        roles=score["final"]["accuracy"] >= study.RULES["accuracy"],
        macro=score["final"]["macroF1"] >= study.RULES["macro"],
        resolved=score["previous"]["accuracy"] >= study.RULES["previous"],
        grounding=bool(notes),
    )
    return dict(
        checks=checks,
        passed=all(checks.values()),
        technical=technical,
        proof=key([frozen, data, positions, notes]),
        score=score,
        ranking=ranking,
        binding=frozen["binding"],
        decision=decision,
        dimensions=flash_run.DIM,
        thresholds=flash_gate.LIMITS,
        pilot=pilot,
    )


def remaining_plan(root):
    known = set(read(root, "r115-notes")["cases"]) | set(read(root, "r116-freeze")["plan"])
    return primary_plan(root, [int(s) for s in read(root, "current-corpus") if s not in known])


def initial(root, original, approval):
    from tools.r11.quality import require

    if original.resolve() != (root / "replacement").resolve():
        raise ValueError("different corpus")
    if (root / "r118-panel.json").exists():
        from tools.r11 import binary

        return binary.initial(root, approval)
    if (root / "r117-panel.json").exists():
        from tools.r11 import extended

        return extended.initial(root, approval)
    require(root, approval)
    p = Policy(root, revised=True)
    p.stage = "initial"
    plan = remaining_plan(root)
    process(root, p, plan, "r116-initial")


def projection(root):
    """Local preview includes ungraded results. Never approves a release or a payment."""
    from tools.r11 import role

    if (root / "r118-freeze.json").exists():
        from tools.r11 import binary

        return binary.projection(root)
    p = Policy(root, revised=True)
    previous = study.outcomes(root, Policy(root, pro=True), read(root, "r115-freeze"))
    if previous != read(root, "outcomes"):
        raise ValueError("changed previous decisions")
    # Keep the older panel as originally reviewed. It is not a new experiment.
    historical = previous["control"]
    audits = read(root, "r115-notes")["cases"]
    review_version = role.VERSION
    contract = binding(root)
    if (root / "r117-freeze.json").exists():
        from tools.r11 import extended

        data = extended.projection(root, p)
        review_version = extended.VERSION
        contract = extended.binding(root)
    elif (root / "r116-control-jobs.json").exists():
        frozen = read(root, "r116-freeze")
        if frozen["binding"] != binding(root):
            raise ValueError("changed classifier")
        data, _ = experiment(root, p, frozen)
        if (root / "r116-notes.json").exists():
            notes = read(root, "r116-notes")
            if notes["freeze"] != key(frozen):
                raise ValueError("unbound publication")
            inspect_fields(data, notes["cases"])
        if (root / "r116-initial-jobs.json").exists():
            from tools.r11.quality import require

            require(root, key(read(root, "quality-r116")))
            ids = list(map(int, remaining_plan(root)))
            if referrals(root, p, ids) != read(root, "r116-initial-jobs"):
                raise ValueError("changed initial referrals")
            data["initial"] = results(root, p, ids)
    else:
        data, _ = development(root, p)
    for s, row in historical.items():
        if row["technical"]:
            study.reviewed(row, audits[s])
    data["previous"] = historical
    entries = {s: r for g in data.values() for s, r in g.items() if r["technical"]}
    return dict(
        binding=contract,
        reviewedBy=review_version,
        arbitrations=entries,
        audits=audits,
        local=read(root, "local-index"),
    )
