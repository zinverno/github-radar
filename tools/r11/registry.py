"""Private per-operation registry shared by the batch, worker and projection builder."""

import json
import re

from tools.r11 import router
from tools.r11.acquire import now
from tools.r11.publish import key


def witnesses(root):
    path = root / "witnesses.json"
    return json.loads(path.read_bytes()) if path.exists() else {}


def audits(root):
    path = root / "claims-r113.json"
    return json.loads(path.read_bytes()) if path.exists() else {}


def informative(quote):
    return bool(re.search(r"[^\W\d_]", re.sub(r"<[^>]*>", "", quote)))


def job_key(i, doc, op, config):
    body = router.payload(config, doc, op)
    dim = config["dimensions"] if op == "embedding" else None
    return router.identity(i, op, body, dim, doc)


def checked_value(doc, op, value, dimensions):
    if op == "analysis":
        return router.validate(json.dumps(value, ensure_ascii=False), doc["lines"])
    if op != "embedding":
        raise ValueError("invalid operation")
    return router.embeddings([dict(index=0, embedding=value)], 1, dimensions)[0]


def record(db, i, doc, op, config, value):
    cache = job_key(i, doc, op, config)
    dim = config["dimensions"] if op == "embedding" else 0
    value = checked_value(doc, op, value, dim)
    payload = dict(
        job=cache,
        source=doc["source"],
        kind=doc["status"],
        cleaner=doc["cleaner"],
        schema="unit-1" if dim else router.SCHEMA,
        prompt=None if dim else key(router.payload(config, doc, op)["messages"][0]),
        value=value,
        checksum=key(value),
    )
    with db:
        db.execute(
            "insert or ignore into document values(?,?,?,?)",
            (i, doc["source"], doc["commit"], json.dumps(doc, ensure_ascii=False)),
        )
        db.execute(
            "insert or ignore into artifact values(?,?,?,?,?,?,?)",
            (
                i,
                "router-" + op,
                cache,
                config[op],
                dim,
                json.dumps(payload, ensure_ascii=False),
                now(),
            ),
        )


def primary(db, i, doc, op, config):
    cache = job_key(i, doc, op, config)
    row = db.execute(
        "select data,created from artifact where id=? and operation=? and cache_key=? "
        "and model=? and dimensions=?",
        (i, "router-" + op, cache, config[op], config["dimensions"] if op == "embedding" else 0),
    ).fetchone()
    if not row:
        return None
    result = json.loads(row[0])
    if (
        result["job"] != cache
        or (op == "analysis" and result["source"] != doc["source"])
        or result["schema"] != ("unit-1" if op == "embedding" else router.SCHEMA)
        or result["kind"] != doc["status"]
        or result["cleaner"] != doc["cleaner"]
        or result["checksum"] != key(result["value"])
    ):
        raise ValueError("corrupt artifact")
    return checked_value(doc, op, result["value"], config["dimensions"]), row[1]


def review_key(i, doc, config):
    return key([job_key(i, doc, "analysis", config), router.REVIEW, doc.get("source_hash")])


def analysis_document(db, i, doc, config):
    if not doc.get("review"):
        ref = db.execute(
            """select data from artifact where id=? and operation='review'
            and cache_key=?""",
            (i, review_key(i, doc, config)),
        ).fetchone()
        if ref:
            alternate = json.loads(ref[0])
            if (
                not alternate["review"]
                or alternate.get("source_hash") != doc.get("source_hash")
                or alternate["status"] != doc["status"]
                or alternate["source"]
                != key([alternate["cleaner"], doc["status"], alternate["lines"]])
            ):
                raise ValueError("unbound second pass")
            return alternate
    return doc


def lookup(db, i, doc, op, config):
    target = analysis_document(db, i, doc, config) if op == "analysis" else doc
    hit = primary(db, i, target, op, config)
    if target is not doc and not hit:
        raise ValueError("missing reviewed result")
    return hit


def projected(db, i, d, cfg):
    if d.get("source") != key([d.get("cleaner"), d["status"], d.get("lines", [])]):
        raise ValueError("unverified prepared document")
    entry = None
    hit = None
    if d["lines"] and cfg.get("decision"):
        from tools.r11.review import final

        adjudicated = final(db, i, d, cfg)
        if adjudicated:
            entry, at = adjudicated
            if entry["value"]:
                hit = entry["value"], at
    elif d["lines"]:
        hit = lookup(db, i, d, "analysis", cfg)
    if not hit:
        failure = entry["status"] if entry else cfg.get("failures", {}).get(i, "missing")
        return dict(
            role="pending" if d["lines"] else "unavailable",
            tools={},
            tasks={},
            product=None,
            tech={},
            intro=None,
            evidence={},
            extra=dict(
                analysisStatus=failure if d["lines"] else d["status"], reasonCode=d.get("reason")
            ),
            quotes={},
        )
    a, at = hit
    valid = True
    if entry:
        from tools.r11.claims import filter_card

        record = cfg.get("audits", {}).get(str(i))
        a, valid, _ = filter_card(entry, record)
        if not valid:
            # Keep the original in the decision and the failed assertion in the
            # denominator. Never copy a changed card's unreviewed translations.
            if entry["audit"]["needsTranslationReview"] or "audits" in cfg:
                from tools.r11.claims import checked

                accepted = checked(entry, record) if record else set()
                if not {"ru", "en"} <= accepted:
                    a = dict(a, ru="", en="")
                if "product" not in accepted:
                    a = dict(a, product="")
                if "aiFeature" not in accepted:
                    a = dict(a, aiFeature=None)
    chosen = analysis_document(db, i, d, cfg)
    tasks = {c["label"]: c["line"] for c in a["tasks"]}
    evidence = {
        k: e["line"]
        for k, e in {
            "purpose": a["purpose"],
            "ai": a["roleEvidence"],
            **{k: a[k]["evidence"] for k in router.TOOLS},
        }.items()
        if e
    }
    quotes = {c["label"]: c["quote"] for c in a["tasks"]}
    interactions = {}
    # A model-selected line may exist but describe a different feature. Only
    # independently inspected source lines can turn a suggestion into a pair.
    approval = cfg.get("witnesses", {}).get(str(i))
    confirmed = bool(
        approval
        and not entry
        and d["status"] == "author"
        and approval["source"] == d["source"]
        and approval["analysis"] == chosen["source"]
    )
    if confirmed:
        parts = router.fragments(d["lines"] + chosen["lines"])

        def fragment(line):
            for e in parts.values():
                if e["line"] == line and informative(e["quote"]):
                    return e["quote"]
            raise ValueError("inspected line lacks evidence")

        tasks = approval["tasks"]
        if not tasks.keys() <= router.NAMES.keys():
            raise ValueError("invalid inspected task")
        quotes = {t: fragment(n) for t, n in tasks.items()}
        for pair, n in approval["links"].items():
            left, right = pair.split("/")
            if left >= right or not {left, right} <= tasks.keys():
                raise ValueError("invalid inspected interaction")
            interactions[pair] = dict(line=n, quote=fragment(n))
    else:
        tasks = {t: n for t, n in tasks.items() if informative(quotes[t])}
        quotes = {t: quotes[t] for t in tasks}
    extra = dict(
        analysisStatus="ok" if valid else "disputed",
        tasksChecked=confirmed or bool(entry and valid),
        analysisSource=chosen["source"],
        reviewed=chosen is not d or bool(entry and entry.get("question")),
        partialRead=chosen.get("partial", False),
        analyzed=at,
        reasonCode=a["reason"],
        descriptions=[a["ru"], a["en"]],
        directions=[v["label"] for v in a["directions"]],
        relations={k: a[k]["label"] for k in router.TOOLS},
        feature=a["aiFeature"],
    )
    if d["status"] == "author":
        if entry:
            interactions = {
                "/".join(sorted([c["left"], c["right"]])): dict(line=c["line"], quote=c["quote"])
                for c in a["interactions"]
            }
            extra.update(toolClaims=entry["claims"], decisionVersion=entry["version"])
        extra.update(
            taskQuotes=quotes,
            interactions=interactions,
            basis={
                k: e
                for k, e in {
                    "purpose": a["purpose"],
                    "ai": a["roleEvidence"],
                    **{k: a[k]["evidence"] for k in router.TOOLS},
                }.items()
                if e and informative(e["quote"])
            },
        )
    return dict(
        role=a["role"],
        tasks=tasks,
        tools={
            k: a[k]["label"]
            for k in router.TOOLS
            if a[k]["label"] in ("support", "comparison", "mention")
        },
        product=a["product"],
        tech={c["label"]: c["line"] for c in a["technology"]},
        intro=None,
        evidence=evidence,
        extra=extra,
        quotes=quotes,
    )


def build_index(root, db, docs, records, cfg):
    from pathlib import Path

    from tools.r11.dense import matrix, nearest

    def entries():
        for i in sorted(records):
            d = docs[i]
            if isinstance(d, Path):
                d = json.loads(d.read_bytes())
            if not d["lines"]:
                continue
            hit = lookup(db, i, d, "embedding", cfg)
            if hit:
                yield i, hit[0]

    ids, x, sha = matrix(Path(root) / "indexes", cfg["dimensions"], entries())
    scores = nearest(ids, x, cfg["threshold"], cfg["duplicate"])
    if not cfg.get("partial") and any(
        r["status"] in ("author", "synthetic") and (r["analysisStatus"] != "ok" or i not in scores)
        for i, r in records.items()
    ):
        raise ValueError("incomplete RouterAI coverage")
    return scores, sha
