"""Fill withdrawals on a private copy without modifying either historical cohort."""

from contextlib import closing

from tools.r11 import flash, flash_run, reading
from tools.r11.acquire import Capture, save
from tools.r11.cohorts import connect, observe, select
from tools.r11.pricing import Policy
from tools.r11.publish import withdrawals
from tools.r11.repair import meaningful, repair
from tools.r11.sources import pinned
from tools.r11.unseen import read


def refill(root, original):
    base = root / "replacement"
    base.mkdir(exist_ok=True, mode=0o700)
    (base / "public").mkdir(exist_ok=True, mode=0o700)
    selection = read(original, "selection")
    current = read(root, "flash-corpus")
    if (root / "current-corpus.json").exists():
        current.update(read(root, "current-corpus"))
    old_b = selection["b"]
    rank = read(root, "rank/top")
    size = rank["size"]
    old = {r["id"]: r for r in read(original, "union")}
    reserve = read(original, "b/reserve")
    client = Capture(base / "checks", 0, 160)
    with closing(connect(root / "state/store.db")) as db:
        denied = withdrawals(root / "state/public", db) | set(read(original, "public/revoked"))
        top = {r["id"]: r for r in rank["rows"] if r["id"] not in denied}
        top = dict(list(top.items())[:size])
        retained = [old[i] for i in old_b if i not in denied]
        pool = [
            r
            for r in reserve + list(top.values())
            if r["id"] not in denied and r["id"] not in old_b
        ]
        chosen, reasons = select(retained, pool, top, size, rank["end"])
        if len(chosen) != size or len(top) != size:
            raise ValueError("insufficient public reserve")
        union = chosen | top
        new = [r for i, r in union.items() if str(i) not in current]
        fresh = client.refresh(new)
        if any(x.get("hidden") or not x.get("commit") for x in fresh):
            raise ValueError("reserve unavailable")
        with db:
            observe(db, fresh)
    counts = reading.tokenizers(root / "models")
    p = Policy(root, revised=True)
    for result in pinned(client, [dict(x, path="README.md", blob=None) for x in fresh]):
        i = result["id"]
        if result["status"] != "verified" or not meaningful(result["lines"]):
            fallback = repair(
                client,
                i,
                result["commit"],
                other_readmes=result.get("blob") if result["status"] == "verified" else None,
            )
            if fallback["status"] == "no_alternative":
                fallback = dict(status="insufficient", reason="no_author_purpose", lines=[])
            if fallback["status"] not in ("verified", "synthetic", "insufficient"):
                raise ValueError("unavailable reserve source")
            result = dict(fallback, id=i, commit=result["commit"])
        d = reading.prepare(result, counts["analysis"])
        save(root / f"new/raw-{i}.json", result)
        save(root / f"new/{i}.json", d)
        if d["lines"]:
            d = flash.prepare(d, result["lines"], p.count["analysis"])
        save(root / f"flash-docs/{i}.json", d)
        current[str(i)] = flash_run.document_jobs(p, i, d)
    reasons = {
        str(i): selection["reasons"][str(i)] if i in old_b else "withdrawal/" + reasons[i]
        for i in chosen
    }
    selection.update(a=list(top), b=list(chosen), reasons=reasons)
    selection["summary"].update(
        core=sum(v == "core" for v in reasons.values()),
        a=len(top),
        b=len(chosen),
        both=len(top.keys() & chosen.keys()),
        union=len(union),
    )
    save(base / "selection.json", selection)
    save(base / "public/revoked.json", sorted(denied))
    save(base / "union.json", list(union.values()))
    save(root / "current-corpus.json", {str(i): current[str(i)] for i in union})
    print(len(union), len(top.keys() & chosen.keys()), len(new), len(chosen.keys() - set(old_b)))
    return base
