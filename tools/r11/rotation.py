"""Private dense path. Never invoke a provider from a public or recurring job."""

import json

from tools.r11.acquire import Capture, save
from tools.r11.cohorts import observe
from tools.r11.decisions import version as decision_version
from tools.r11.decisions import weak
from tools.r11.plan import binding
from tools.r11.pricing import CONFIG, FLASH
from tools.r11.publish import assemble, key, withdrawals
from tools.r11.reading import CLEAN, prepare, tokenizers
from tools.r11.registry import audits, witnesses
from tools.r11.repair import meaningful, repair
from tools.r11.sources import pinned
from tools.r11.worker import checkpoint, queue


def configuration(base, config):
    from tools.r11 import flash, flash_gate

    target = base / "dense.json"
    if not target.exists():
        if (base / "operation-mode").exists():
            raise ValueError("dense configuration missing")
        return config
    cfg = json.loads(target.read_bytes())
    single = cfg.get("decision") == flash.VERSION
    if (
        cfg["binding"] != (flash_gate.binding() if single else binding())
        or (not single and cfg.get("decision") != decision_version())
        or (
            single
            and (
                cfg["dimensions"] != 4096 or any(cfg[k] != v for k, v in flash_gate.LIMITS.items())
            )
        )
        or type(cfg["dimensions"]) is not int
        or cfg["dimensions"] <= 0
        or not 0 < cfg["threshold"] <= cfg["intersectionFloor"] < cfg["duplicate"] <= 1
        or not cfg["threshold"] <= cfg["cluster"] < cfg["duplicate"]
    ):
        raise ValueError("invalid index contract")
    save(base / "operation-mode", dict(method="router"))
    result = dict(
        config,
        method="router",
        rules="r11.4" if single else "r11.3",
        dense=dict(
            FLASH if single else CONFIG,
            decision=cfg["decision"],
            witnesses={} if single else witnesses(base),
            audits=flash_gate.audits(base) if single else audits(base),
            **(
                dict(
                    binding=cfg["binding"], schema=flash.VERSION, admitted=flash_gate.admitted(base)
                )
                if single
                else {}
            ),
            **{
                k: cfg[k]
                for k in ("dimensions", "threshold", "cluster", "intersectionFloor", "duplicate")
            },
        ),
    )
    if "privateReview" in cfg:
        from tools.r11 import binary, extended, referee, role

        review = json.loads((base / "private-review.json").read_bytes())
        if (
            not single
            or key(review) != cfg["privateReview"]
            or review["reviewedBy"]
            not in (referee.VERSION, role.VERSION, extended.VERSION, binary.VERSION)
            or (base / "automatic.json").exists()
        ):
            raise ValueError("unverified offline review or unexpected payment permit")
        result["rules"] = {
            binary.VERSION: "r11.8",
            extended.VERSION: "r11.7",
            role.VERSION: "r11.6",
            referee.VERSION: "r11.5",
        }[review["reviewedBy"]]
        if review["reviewedBy"] == binary.VERSION:
            result["dense"]["binaryPassed"] = review["binaryPassed"]
        result["dense"].update(
            {k: review[k] for k in ("arbitrations", "audits", "binding", "reviewedBy", "blocked")},
            partial=True,
            admitted=False,
        )
    return result


def dense_daily(db, base, root, period, rows, config, previous, withdraw):
    from tools.r11 import flash, registry

    reader = Capture(root / "reader", 0, config["reads"] - 150)
    docs = root / "docs"
    docs.mkdir(mode=0o700, exist_ok=True)
    originals = root / "pinned"
    originals.mkdir(mode=0o700, exist_ok=True)
    count = tokenizers(base / "models")["analysis"]
    flash_count = flash.tokenizer(base / "models") if registry.is_flash(config["dense"]) else None

    def reusable(d):
        from tools.r11.review import final

        if flash_count:
            if not d.get("lines") or d.get("analysis_lines"):
                return True
            source = originals / f"{d['id']}.json"
            if source.is_file():
                raw = json.loads(source.read_bytes())
                if all(raw.get(k) == d.get(k) for k in ("commit", "blob", "source_hash", "id")):
                    d.update(flash.prepare(d, raw["lines"], flash_count))
                    save(docs / f"{d['id']}.json", d)
                    return True
            return False
        if not config["dense"].get("decision"):
            return True
        if final(db, d["id"], d, config["dense"]):
            return True
        source = originals / f"{d['id']}.json"
        if not source.exists():
            return False
        raw = json.loads(source.read_bytes())
        return all(raw.get(k) == d.get(k) for k in ("commit", "blob", "source_hash"))

    def observe_fresh(batch):
        with db:
            observe(db, batch)
        if any(x.get("hidden") for x in batch):
            withdrawals(base / "public", db)

    fresh = reader.refresh(sorted(rows.values(), key=lambda x: x["id"]), on_batch=observe_fresh)
    missing = []
    cases = []
    files = {}
    for row in fresh:
        i = row["id"]
        if row.get("hidden") or not row.get("commit"):
            missing.append(i)
            continue
        path = docs / f"{i}.json"
        files[i] = path
        if path.exists():
            saved = json.loads(path.read_bytes())
            if (
                saved.get("cleaner") == CLEAN
                and saved["commit"] == row["commit"]
                and saved["id"] == i
                and reusable(saved)
            ):
                continue
        reused = False
        for (raw,) in db.execute(
            "select data from document where id=? and sha=?", (i, row["commit"])
        ):
            d = json.loads(raw)
            if (
                d.get("cleaner") == CLEAN
                and d.get("status") == "author"
                and not d.get("review")
                and reusable(d)
            ):
                save(path, d)
                reused = True
                break
        if not reused:
            cases.append({**row, "path": "README.md", "blob": None})
    for start in range(0, len(cases), 20):
        for d in pinned(reader, cases[start : start + 20]):
            i = d["id"]
            if d["status"] == "unavailable":
                withdraw(i)
                missing.append(i)
                continue
            if d["status"] != "verified" or not meaningful(d["lines"]) or weak(d["lines"]):
                result = repair(
                    reader,
                    i,
                    d["commit"],
                    other_readmes=d["blob"] if d["status"] == "verified" else None,
                )
                if result["status"] == "no_alternative":
                    result = dict(status="insufficient", reason="no_author_purpose", lines=[])
                if result["status"] not in ("verified", "synthetic", "insufficient"):
                    if result["status"] == "unavailable":
                        withdraw(i)
                    missing.append(i)
                    continue
                d = dict(result, id=i, commit=d["commit"])
            save(originals / f"{i}.json", d)
            prepared = prepare(d, count)
            if flash_count and prepared["lines"]:
                prepared = flash.prepare(prepared, d["lines"], flash_count)
            if prepared["status"] not in ("author", "synthetic", "insufficient"):
                missing.append(i)
                continue
            save(files[i], prepared)
    if missing:
        checkpoint(db, period, "catalog", "waiting", dict(pending=len(missing), ids=missing))
        return
    pending = queue(db, files, config["dense"])
    if "arbitrations" in config["dense"]:
        # A partial, local-only edition can advance while paid work stays queued.
        # No path from this branch to drain(), credentials or active.json.
        from tools.r11.local import build

        index = build(root, base / "local", files)
        private = dict(config, dense=dict(config["dense"], local=index))
        version = assemble(root, private, previous, base / "store.db")
        selected = json.loads((root / "selection.json").read_bytes())
        checkpoint(
            db,
            period,
            "catalog",
            "preview",
            dict(
                pending=pending,
                revision=version,
                coverage_gaps=bool(selected["summary"]["gaps"]),
                entered=sorted(set(selected["b"]) - set(previous)),
                exited=sorted(set(previous) - set(selected["b"])),
                approved=False,
                published=False,
            ),
        )
        return
    if pending and (base / "automatic.json").exists():
        from tools.r11.drain import drain

        checkpoint(db, period, "catalog", "queued", dict(pending=pending))
        drain(db, base, files, config["dense"])
        pending = queue(db, files, config["dense"])
    if pending:
        checkpoint(db, period, "catalog", "queued", dict(pending=pending))
        return
    version = assemble(root, config, previous, base / "store.db")
    selected = json.loads((root / "selection.json").read_bytes())
    gaps = bool(selected["summary"]["gaps"])
    checkpoint(
        db,
        period,
        "catalog",
        "coverage_gaps" if gaps else "done",
        dict(
            revision=version,
            coverage_gaps=gaps,
            entered=sorted(set(selected["b"]) - set(previous)),
            exited=sorted(set(previous) - set(selected["b"])),
            approved=False,
            published=False,
        ),
    )
