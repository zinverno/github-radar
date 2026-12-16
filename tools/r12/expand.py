"""One private 5k + 5k capture. Never sends data to an inference provider."""

import argparse
import fcntl
import json
import os
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from tools.r11.acquire import START, Capture, digest, save
from tools.r11.cohorts import select

SIZE = 5_000
BASE = "f154feb8ae627bd3e38991d78f393e00657b816663ad1493cd7f31fc2e297bc6"
OUTPUTS = ("selection.json", "union.json", "delta.json", "hidden.json")


def read(path):
    return json.loads(path.read_bytes())


def identity(rows):
    by_id = {}
    for row in rows:
        i = row["id"]
        if type(i) is not int or i <= 0 or not row.get("node"):
            raise ValueError("invalid GitHub identity")
        if i in by_id and row["node"] != by_id[i]["node"]:
            raise ValueError("inconsistent GitHub node")
        by_id[i] = row
    if len({r["node"] for r in by_id.values()}) != len(by_id):
        raise ValueError("node maps to multiple repositories")
    return by_id


def baseline(root):
    # Use final visible membership, including the post-control Radar refill.
    from tools.r11.publish import read_projection, revoked

    data, _ = read_projection(root / "reranked")
    if data["version"] != BASE or data["summary"]["rules"] != "r11.9":
        raise ValueError("unexpected baseline")
    old = {}
    for cohort in ("a", "b"):
        pairs = sorted((r[cohort], r["id"]) for r in data["records"] if r[cohort])
        if [rank for rank, _ in pairs] != list(range(1, 3001)):
            raise ValueError("incomplete previous ranks")
        old[cohort] = [i for _, i in pairs]
    ids = set(old["a"]) | set(old["b"])
    if (
        any(len(set(group)) != 3000 for group in old.values())
        or len(ids) != len(data["records"])
        or len(ids) != 5785
    ):
        raise ValueError("wrong baseline identity set")
    # Keep denied ids out even if rediscovered by search in a later snapshot.
    denied = revoked(root / "state/public/revoked.json")
    denied |= revoked(root / "reranked/public/revoked.json")
    rows = identity(read(root / "replacement/union.json"))
    return old, [rows[i] for i in old["b"] if i not in denied], denied


def leaders(rank, fresh, denied):
    rows = rank["rows"]
    if (
        rank["size"] != SIZE
        or len(rows) <= SIZE
        or len(identity(rows)) != len(rows)
        or rows != sorted(rows, key=lambda r: (-r["stars"], r["id"]))
        or rank["cut"] != rows[SIZE - 1]["stars"]
        or rank["cut"] <= rank["floor"]
        or [r["id"] for r in rows if r["stars"] == rank["cut"]] != rank["tie"]
        or any(not str(START) <= r["created"][:10] <= rank["end"] for r in rows)
    ):
        raise ValueError("invalid or incomplete 2026 ranking")
    result = []
    for r in rows:
        i = r["id"]
        if i in denied:
            continue
        current = fresh[i]
        if current.get("hidden") or current.get("disabled"):
            continue
        if current["node"] != r["node"]:
            raise ValueError("ranking identity changed")
        # Preserve the frozen star count. The current commit is for README retrieval.
        result.append(dict(r, name=current["name"], commit=current.get("commit")))
    if len(result) <= SIZE or result[SIZE - 1]["stars"] <= rank["floor"]:
        raise ValueError("not enough verified leaders including rank 5001")
    return result


def build(old, rank, fresh, denied, witness):
    order = leaders(rank, fresh, denied)
    cut = order[SIZE - 1]["stars"]
    if [r["id"] for r in order if r["stars"] == cut] != witness:
        raise ValueError("cutoff tie changed")
    a = {r["id"]: r for r in order[:SIZE]}
    core = [fresh[i] for i in old["b"] if i not in denied]
    pool = [r for i, r in fresh.items() if i not in denied]
    # The current Radar is the protected core. R09 quotas apply to additions only.
    b, reasons = select(core, pool, set(a), SIZE, rank["end"])
    neutral, _ = select(core, pool, set(a), SIZE, rank["end"], prefer=False)
    if len(b) != SIZE or len(neutral) != SIZE:
        raise ValueError("not enough eligible Radar repositories")
    union = b | a
    if (
        denied.intersection(union)
        or len(union) != 2 * SIZE - len(a.keys() & b.keys())
        or len({r["name"].casefold() for r in union.values()}) != len(union)
    ):
        raise ValueError("unsafe merged membership")
    summary = dict(
        a=len(a),
        b=len(b),
        both=len(a.keys() & b.keys()),
        union=len(union),
        core=sum(reasons[i] == "core" for i in b),
        baseline=len(a.keys() & neutral.keys()),
        changed=len(b.keys() - neutral.keys()),
        end=rank["end"],
        cut=cut,
        next=order[SIZE]["stars"],
        witness=witness,
        gaps=rank.get("gaps", []),
    )
    selection = dict(summary=summary, a=list(a), b=list(b), baseline=list(neutral), reasons=reasons)
    previous = set(old["a"]) | set(old["b"])
    delta = {
        group: dict(
            entered=sorted(set(selection[group]) - set(old[group])),
            exited=sorted(set(old[group]) - set(selection[group])),
        )
        for group in ("a", "b")
    }
    # ID membership alone is not proof of reusable input. Check source/operation
    # hashes in the private ledger before queuing any analysis or embedding.
    delta.update(
        newIds=sorted(union.keys() - previous),
        retainedIds=sorted(union.keys() & previous),
        departedIds=sorted(previous - union.keys()),
    )
    return selection, list(union.values()), delta


@contextmanager
def client(path, search=0, reads=0):
    capture = Capture(path, search=search, reads=reads)
    with capture.client:
        yield capture


def write_once(path, data):
    if path.exists():
        if read(path) != json.loads(json.dumps(data)):
            raise ValueError(f"mismatched checkpoint: {path.name}")
    else:
        save(path, data)


def run(source, out, end, reuse=()):
    from tools.r11.publish import revoked

    old, radar, denied = baseline(source)
    write_once(out / "capture.json", dict(size=SIZE, end=str(end), base=BASE))
    rank_path = out / "a/top.json"
    if not rank_path.exists():
        with client(out / "a", search=408) as api:
            api.top(end, SIZE)
    rank = read(rank_path)
    if rank["end"] != str(end) or rank["size"] != SIZE:
        raise ValueError("wrong size or cutoff for this directory")
    reserve_path = out / "b/reserve.json"
    if not reserve_path.exists():
        with client(out / "b", search=88) as api:
            api.reserve(end)
    pool = identity([*radar, *read(reserve_path), *rank["rows"]])
    candidates = [pool[i] for i in sorted(pool.keys() - denied)]
    if reuse:
        from tools.r12.checkpoints import refresh

        rows = refresh(out, candidates, reuse)
    else:
        with client(out / "visibility", reads=600) as api:
            rows = api.refresh(candidates)
    if [r["id"] for r in rows] != [r["id"] for r in candidates]:
        raise ValueError("truncated visibility response")
    denied |= {r["id"] for r in rows if r.get("hidden") or r.get("disabled")}
    denied |= revoked(source / "state/public/revoked.json")
    denied |= revoked(source / "reranked/public/revoked.json")
    fresh = identity(r for r in rows if r["id"] not in denied)
    order = leaders(rank, fresh, denied)
    cut = order[SIZE - 1]["stars"]
    witness = [i for i in rank["tie"] if i not in denied]
    if cut != rank["cut"]:
        with client(out / "cutoff", search=4) as api:
            tied = api.sweep("tie", end, cut, 400, cut)
            if api.gaps:
                raise ValueError("incomplete new cutoff witness")
            witness = [r["id"] for r in tied if r["id"] not in denied]
    selection, union, delta = build(old, rank, fresh, denied, witness)
    write_once(out / "hidden.json", sorted(denied))
    write_once(out / "selection.json", selection)
    write_once(out / "union.json", union)
    write_once(out / "delta.json", delta)
    files = ("capture.json", "a/top.json", "b/reserve.json", *OUTPUTS)
    sums = {p: digest((out / p).read_bytes()) for p in files}
    write_once(out / "membership.json", dict(base=BASE, sha256=sums, size=SIZE))
    print(json.dumps(dict(**selection["summary"], newIds=len(delta["newIds"]))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("build/r119/data"))
    parser.add_argument("--out", type=Path, default=Path("build/r12/capture"))
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--reuse", nargs="+", default=(), help="Same-run refresh directories")
    args = parser.parse_args()
    source, out = args.source.resolve(), args.out.resolve()
    if source.is_relative_to(out) or out.is_relative_to(source):
        parser.error("keep R11.9 and R12 in separate directories")
    os.umask(0o077)
    out.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        last = min(datetime.now(UTC).date() - timedelta(days=1), date(2026, 12, 31))
        pin = out / "capture.json"
        end = args.end or (date.fromisoformat(read(pin)["end"]) if pin.exists() else last)
        if not START <= end <= last:
            parser.error("use a completed UTC day in 2026")
        run(source, out, end, args.reuse)


if __name__ == "__main__":
    main()
