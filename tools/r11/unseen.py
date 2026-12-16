"""One deterministic, enriched draw. Eligibility never depends on model output."""

import json
import re
from collections import Counter

from tools.r11.acquire import now
from tools.r11.plan import read_doc
from tools.r11.publish import key

SEED = "radar-r113/untouched/1"
PANEL = "blind-r113"
LABELS = PANEL + "-labels"
EXTRA = re.compile(
    r"(?i)\b(?:optional (?:ai|llm)|(?:ai|llm)[ -](?:assistant|features?|"
    r"powered (?:summar\w*|search|suggest\w*|auto\w*))|"
    r"built.in (?:ai|copilot)|(?:ai|llm) integration|"
    r"with (?:an? )?(?:ai|llm) (?:assistant|support)|"
    r"ai.assisted)\b|智能助手|AI 功能|ИИ-помощник"
)


def read(root, name):
    return json.loads((root / (name + ".json")).read_bytes())


def lock(root, name, data):
    with (root / (name + ".json")).open("xb") as f:
        f.write(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def full(root, doc):
    i = doc["id"]
    folder = "repairs" if (root / f"repairs/{i}.json").exists() else "pinned"
    raw = read(root, f"{folder}/{i}")
    if any(raw.get(k) != doc.get(k) for k in ("commit", "blob", "source_hash", "id")):
        raise ValueError("unbound original")
    return raw["lines"]


def fingerprints(lines):
    body = [s for _, s in lines if not s.startswith(("#", "![", "[!"))]
    text = re.sub(r"[\W_]+", "", " ".join(body).casefold())
    return {key(lines), key(text)} if text else {key(lines)}


def exclusions(root):
    seen = set(read(root, "exclusions")["ids"])
    for stage in ("pilot", "heldout", "fresh", "challenges", "unseen"):
        seen.update(read(root, stage)["ids"])
    seen.update(map(int, read(root, "witnesses")))
    for q, pool in read(root, "blind")["pool"].items():
        seen.update([int(q), *pool])
    seen.update(read(root, "state/public/revoked"))
    seen.update(read(root, "excluded-r113")["ids"])
    return seen


def pool(root, seen):
    rows = read(root, "control")
    blocked = set()
    for r in rows:
        if r["id"] in seen or r["new"] != "author":
            d = read_doc(root, r["id"])
            blocked.update([d["source"], d.get("source_hash")])
            blocked.update(fingerprints(d["lines"]))
            if d["lines"]:
                blocked.update(fingerprints(full(root, d)))
    for r in rows:
        i = r["id"]
        if i in seen or r["new"] != "author" or r["status"] != "author":
            continue
        d = read_doc(root, i)
        if (d["source"], d["commit"], d["status"]) != (r["input"], r["commit"], "author"):
            raise ValueError("changed input")
        raw = full(root, d)
        prints = {d["source"], d["source_hash"]} | fingerprints(d["lines"]) | fingerprints(raw)
        if prints & blocked:
            continue
        yield r, d, raw, prints


def draw(root):
    from tools.r11.quality import preflight

    preflight(root)
    return select(root, exclusions(root), SEED)


def select(root, seen, seed):
    rows = read(root, "control")
    candidates = []
    blocked = set()
    for r, d, raw, prints in sorted(pool(root, seen), key=lambda v: key([seed, v[0]["id"]])):
        if blocked & prints:
            continue
        blocked.update(prints)
        candidates.append((r, bool(EXTRA.search(" ".join(s for _, s in raw)))))
    selected = {}
    for name, n, test in [
        ("feature", 24, lambda r, x: x),
        ("short", 5, lambda r, x: r["size"] < 2300 and r["role"] == "unknown"),
        ("localized", 6, lambda r, x: r["lang"] not in ("en", "und") and r["role"] == "unknown"),
        ("long", 5, lambda r, x: r["partial"] and r["role"] == "unknown"),
        ("unknown", 34, lambda r, x: r["role"] == "unknown"),
        ("other", 6, lambda r, x: r["role"] == "other"),
        ("mixed", 64, lambda r, x: True),
    ]:
        if name == "unknown":
            n -= sum(r["id"] in selected and r["role"] == "unknown" for r, _ in candidates)
        if name == "mixed":
            n -= len(selected)
        for r, x in candidates:
            if n <= 0:
                break
            if r["id"] not in selected and test(r, x):
                selected[r["id"]] = name
                n -= 1
    ids = sorted(selected, key=lambda i: key(["display", seed, i]))
    if len(ids) != 64 or sum(r["id"] in selected and r["role"] == "unknown" for r in rows) < 30:
        raise ValueError("insufficient coverage")
    return dict(
        seed=seed,
        ids=ids,
        excluded=key(sorted(seen)),
        corpus=key(rows),
        strata=dict(Counter(selected.values())),
        method=key(selected),
    )


def annotate(root, refs):
    panel = read(root, PANEL)
    if panel != draw(root):
        raise ValueError("unbound selection")
    result = []
    for i, entry in zip(panel["ids"], refs, strict=True):
        d = read_doc(root, i)
        lines = dict(full(root, d))
        role = {"P": "primary", "A": "auxiliary", "O": "other", "U": "unknown"}[entry[0]]
        cites = [dict(line=int(n), quote=lines[int(n)][:350]) for n in entry[1:].split(",")]
        result.append(dict(id=i, source=d["source"], role=role, cites=cites))
    lock(root, LABELS, dict(at=now(), panel=key(panel), reviewer="Codex", cases=result))
