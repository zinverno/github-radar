"""Reproduce the original baseline and select held-out documents before inference."""

import json
import os
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.r11.acquire import digest, save
from tools.r11.analysis import AI, FEATURE, PRODUCT, RX, content
from tools.r11.evidence import pilot
from tools.r11.publish import key, read_projection

SEED = "radar-r111/holdout/1"
PILOT = "dbdffe559a0759c7abb016ee4e725e5a58efc2e84a1962d6f804d028d61d291d"


def diagnose(old, raw, lang):
    # A priority partition of observable failure points, not ground truth.
    if raw["status"] != "verified":
        return "recapture_failed", None
    lines = content(old.get("lines", []))
    joined = " ".join(s for _, s in lines)
    position = next(
        (
            j + 1
            for j, (_, s) in enumerate(lines)
            if PRODUCT.search(s) or AI.search(s) or any(rx.search(s) for rx in RX.values())
        ),
        None,
    )
    if len(joined) < 100:
        return "short", position
    if not AI.search(joined) and any(AI.search(s) for n, s in raw["lines"]):
        return "lost_ai_cue", position
    if any(
        (AI.search(s) and j >= (18 if FEATURE.search(s) else 6))
        or (
            PRODUCT.search(s) and j >= 12 and not PRODUCT.search(" ".join(v for _, v in lines[:12]))
        )
        for j, (_, s) in enumerate(lines)
    ):
        return "late_cue", position
    if lang not in ("en", "und"):
        return "non_english", position
    if not PRODUCT.search(joined) or not any(rx.search(joined) for rx in RX.values()):
        return "dictionary", position
    return "rule_conflict", position


def heldout(rows, excluded, root, seed=SEED):
    pool = [
        r
        for r in rows
        if r["id"] not in excluded and r["status"] == "author" and r["new"] == "author"
    ]
    pool.sort(key=lambda r: key([seed, r["id"]]))
    chosen = {}

    def take(name, n, test):
        for r in pool:
            i = r["id"]
            if i not in chosen and test(r):
                chosen[i] = name
                n -= 1
                if n == 0:
                    break

    take("language", 8, lambda r: r["lang"] not in ("und", "en") and r["role"] == "unknown")
    take("short", 4, lambda r: r["size"] < 900 and r["role"] == "unknown")
    take("long", 4, lambda r: r["size"] > 22000 and r["role"] == "unknown")
    take("unresolved", 18, lambda r: r["role"] == "unknown")

    def cue(r):
        lines = json.loads((root / f"docs/{r['id']}.json").read_bytes())["lines"]
        return any(
            re.search(
                r"(?i)optional.{0,50}(?:AI\b|LLM|GPT)|AI.assist|AI.feature|AI.summary|AI.powered.{0,40}(?:feature|optional)|AI.plugin|AI.integration|AI.summar|AI.autocomplet",
                s,
            )
            for _, s in lines
        )

    take("mixed", 16, cue)
    take("ambiguous", 6, lambda r: r["role"] == "auxiliary")
    take("random", 8, lambda r: True)
    return dict(seed=seed, ids=sorted(chosen, key=lambda i: key([i, seed])), strata=chosen)


def freeze(original, root):
    data, _ = read_projection(original)
    if key(pilot(original)) != PILOT or digest((original / "pilot.json").read_bytes()) != PILOT:
        raise ValueError("pilot mismatch")
    ids = [r["id"] for r in json.loads((original / "pilot.json").read_bytes())["cases"]]
    state = root / "state"
    state.mkdir(mode=0o700, exist_ok=True)
    records = []
    with closing(
        sqlite3.connect((original / "store.db").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        if not (state / "store.db").exists():
            with closing(sqlite3.connect(state / "store.db")) as dst:
                db.backup(dst)
        for r in data["records"]:
            i = r["id"]
            detail = data["details"][str(i)]
            sha = detail["commit"]
            old = json.loads(
                db.execute(
                    "select data from document where id=? and source=? and sha=?",
                    (i, r["source"], sha or ""),
                ).fetchone()[0]
            )
            d = json.loads((root / f"docs/{i}.json").read_bytes())
            if d["id"] != i or d["commit"] != sha:
                raise ValueError("commit changed")
            row = {k: r[k] for k in ("id", "a", "b", "status", "source", "role", "tools", "tasks")}
            row.update(
                commit=sha,
                blob=detail.get("blob"),
                new=d["status"],
                input=d["source"],
                lang=d.get("language"),
                size=d.get("size", 0),
                hash=d.get("source_hash"),
                reason=d.get("reason"),
                method=d.get("method", "exact-commit"),
                partial=d.get("partial"),
            )
            if r["role"] == "unknown" and r["status"] == "author":
                raw = json.loads((root / f"pinned/{i}.json").read_bytes())
                row["proxy"], row["firstCue"] = diagnose(old, raw, detail["readmeLanguage"])
            records.append(row)
    if (
        len(records) != 5787
        or len({r["id"] for r in records}) != 5787
        or sum(bool(r["a"] and r["b"]) for r in records) != 213
    ):
        raise ValueError("control membership changed")
    panel = heldout(records, ids, root)
    for name, value in [
        ("control", records),
        ("heldout", panel),
        ("pilot", dict(original=PILOT, ids=ids, cases=[r for r in records if r["id"] in ids])),
    ]:
        p = root / (name + ".json")
        if p.exists() and digest(p.read_bytes()) != key(value):
            raise ValueError("immutable panel changed")
        save(p, value)
    print(Counter(r["new"] for r in records), Counter(r["proxy"] for r in records if "proxy" in r))
    print(Counter(r["new"] for r in records if r["id"] in ids), len(panel["ids"]))


if __name__ == "__main__":
    os.umask(0o077)
    freeze(Path(sys.argv[1]), Path(sys.argv[2]))
