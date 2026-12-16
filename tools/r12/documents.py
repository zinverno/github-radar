"""Private source refresh using the pinned R11 readers. No model or billing calls."""

import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import httpx
from tools.r11 import decisions, flash, reading, repair, sources, study
from tools.r11.acquire import Capture, now, save
from tools.r11.publish import key
from tools.r11.unseen import read


def retry(fn, *args, **kwargs):
    for attempt in range(4):
        try:
            return fn(*args, **kwargs)
        except (RuntimeError, httpx.TransportError) as err:
            if attempt == 3 or (
                isinstance(err, RuntimeError)
                and str(err) not in ("GitHub 502", "GitHub 503", "GitHub 504", "GitHub 429")
            ):
                raise
            time.sleep(3 * 2**attempt)


def cached(root, row):
    i = row["id"]
    for folder, name in (("new", f"raw-{i}"), ("flash-docs", str(i))):
        path = root / folder
        if (path / f"{name}.json").exists():
            doc = read(path, name)
            if doc["id"] != i:
                raise ValueError("wrong pinned ID")
            if doc["commit"] == row["commit"]:
                return True
    return False


def alternative(client, i, sha, skip):
    try:
        return repair.repair(client, i, sha, other_readmes=skip)
    except RuntimeError as err:
        if str(err) != "GitHub 404":
            raise
        # GitHub can return 404 for a valid commit with the canonical empty tree.
        obj = client.request(f"/repositories/{i}/git/commits/{sha}")
        if obj["sha"] != sha or obj["tree"]["sha"] != "4b825dc642cb6eb9a060e54bf8d69288fbee4904":
            raise
        return dict(status="insufficient", reason="empty_tree", lines=[])


def fetch(root, rows, label="documents", workers=3):
    pending = [row for row in rows if not cached(root, row)]
    if not pending:
        return
    print(now(), label, len(pending), "pins to read", flush=True)

    def part(j):
        client = Capture(root.parent / label / str(j), search=0, reads=1300)
        counts = Counter()
        items = pending[j::workers]
        with client.client:
            for start in range(0, len(items), 24):
                cases = []
                for item in items[start : start + 24]:
                    i = item["id"]
                    if not item["commit"]:
                        save(
                            root / f"new/raw-{i}.json",
                            dict(
                                id=i,
                                commit=None,
                                lines=[],
                                status="insufficient",
                                reason="empty_repository",
                            ),
                        )
                        continue
                    cases.append(dict(item, path="README.md", blob=None))
                if not cases:
                    continue
                batch = retry(lambda: list(sources.pinned(client, cases)))
                if len(batch) != len(cases):
                    raise ValueError("incomplete pinned fetch")
                for raw in batch:
                    i, sha = raw["id"], raw["commit"]
                    if raw["status"] == "unavailable":
                        raise ValueError("visibility changed")
                    if (
                        raw["status"] != "verified"
                        or not repair.meaningful(raw["lines"])
                        or decisions.weak(raw["lines"])
                    ):
                        alt = retry(
                            alternative,
                            client,
                            i,
                            sha,
                            raw.get("blob") if raw["status"] == "verified" else None,
                        )
                        if alt["status"] == "no_alternative":
                            alt = dict(status="insufficient", reason="no_author_purpose", lines=[])
                        if alt["status"] == "unavailable":
                            raise ValueError("visibility changed")
                        raw = dict(alt, id=i, commit=sha, observed=now())
                    raw.setdefault("lines", [])
                    counts[raw["status"]] += 1
                    save(root / f"new/raw-{i}.json", raw)
                if start % 240 == 0:
                    print(now(), label, j, start, dict(counts), flush=True)
        return counts

    with ThreadPoolExecutor(workers) as pool:
        print(now(), label, sum(pool.map(part, range(workers)), Counter()), flush=True)


def prepare(root, rows):
    count = reading.tokenizers(root / "models")["analysis"]
    flash_count = flash.tokenizer(root / "models")
    totals = Counter()
    for row in rows:
        i = row["id"]
        path = root / f"flash-docs/{i}.json"
        before = study.source(root, i) if path.is_file() else None
        if before and before["commit"] == row["commit"]:
            totals["same_commit"] += 1
            continue
        raw = read(root, f"new/raw-{i}")
        if (raw["id"], raw["commit"]) != (i, row["commit"]):
            raise ValueError("wrong pin")
        if before and raw.get("blob") and raw["blob"] == before.get("blob"):
            if raw.get("source_hash") != before.get("source_hash") or key(
                raw["lines"]
            ) != before.get("full_hash"):
                raise ValueError("same blob, different source")
            totals["same_blob"] += 1
        else:
            totals["changed" if before else "entered"] += 1
        simple = reading.prepare(raw, count)
        if simple["status"] not in ("author", "synthetic", "limited", "insufficient", "unreadable"):
            raise ValueError("unresolved document")
        save(root / f"new/{i}.json", simple)
        # Only the R12 copy changes. R11's reader dispatches by the presence of docs/<id>.
        legacy = root / f"docs/{i}.json"
        if legacy.exists():
            (root / "prior-docs").mkdir(exist_ok=True, mode=0o700)
            legacy.rename(root / "prior-docs" / legacy.name)
        doc = flash.prepare(simple, raw["lines"], flash_count) if simple["lines"] else simple
        save(path, doc)
    return dict(totals)
