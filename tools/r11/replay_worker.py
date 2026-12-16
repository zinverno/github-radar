"""Offline daily worker drill on a disposable copy. No network or new observation times."""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import tomllib
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from tools.r11 import decisions, rotation, worker
from tools.r11.acquire import Capture, save
from tools.r11.cohorts import connect
from tools.r11.plan import binding
from tools.r11.publish import key
from tools.r11.unseen import read


def drill(root, base, *, recorded_pool=False, single=False, revised=False):
    from tools.r11 import flash, flash_gate

    source = root / "replay-input"
    meta = read(source, "a/top")
    when = datetime.fromisoformat(meta["end"]).replace(tzinfo=UTC) + timedelta(days=1)
    tomorrow = when + timedelta(days=1)
    period = str(when.date())
    day = base / "days" / period
    day.parent.mkdir()
    shutil.copytree(source, day, copy_function=os.link)
    shutil.copytree(root / "models", base / "models", copy_function=os.link)
    shutil.copyfile(source / "core/fresh.json", base / "core.json")
    if (root / "claims-r113.json").exists():
        shutil.copyfile(root / "claims-r113.json", base / "claims-r113.json")
    save(
        base / "dense.json",
        dict(
            binding=flash_gate.binding() if single else binding(),
            decision=flash.VERSION if single else decisions.version(),
            dimensions=read(root, "probe")["dimensions"],
            **read(root, "thresholds"),
        ),
    )
    if revised:
        if not single:
            raise ValueError("use the Flash reader")
        for filename in ("dense.json", "private-review.json"):
            shutil.copyfile(root / "state" / filename, base / filename)
        folder = base / "local"
        folder.mkdir()
        multi = "passages" in read(root, "local-index")
        for name in (
            "mini.onnx",
            "tokenizer.json",
            *(("static.safetensors", "static.json") if multi else ()),
        ):
            os.link(root.parent / "local" / name, folder / name)
        for name in ("cache.db", "passages.db") if multi else ("cache.db",):
            with (
                closing(sqlite3.connect(root.parent / "local" / name)) as src,
                closing(sqlite3.connect(folder / name)) as dst,
            ):
                src.backup(dst)
    config = rotation.configuration(base, tomllib.loads(Path("config/r11.toml").read_text()))
    if recorded_pool:
        # A later database can expand the reserve with uncaptured documents.
        # Replay the recorded candidate checkpoint, never invent a snapshot.
        ids = {int(p.stem) for p in (source / "docs").glob("*.json")}
        rows = read(source, "b/reserve") + read(source, "union")
        known = {x["id"]: x for x in rows if x["id"] in ids}
        save(day / "candidates.json", dict(pool=list(known.values()), extras=[]))

    def refresh(client, rows, on_batch):
        # The refresh boundary is recorded, never a success claim for today's GitHub.
        if client.root.name == "reader":
            captured = []
            for row in rows:
                i = row["id"]
                if (source / f"docs/{i}.json").exists():
                    captured.append(dict(row, commit=read(source, f"docs/{i}")["commit"]))
                elif revised and (root / f"new/{i}.json").exists():
                    # A withdrawal can advance the star boundary. Keep the actual
                    # later observation date of its replacement during the drill.
                    d = read(root, f"flash-docs/{i}")
                    last = db.execute(
                        "select data from observation where id=? order by at desc", (i,)
                    )
                    match = next(
                        (x for (v,) in last if (x := json.loads(v)).get("commit") == d["commit"]),
                        None,
                    )
                    if not match or match.get("hidden") or match.get("node") != row["node"]:
                        raise ValueError("unverified replacement")
                    captured.append(match)
                    save(day / f"docs/{i}.json", d)
                else:
                    raise ValueError("historical snapshot required")
            rows = captured
        on_batch(rows)
        return rows

    with (
        closing(sqlite3.connect(root / "state/store.db")) as original,
        closing(connect(base / "store.db")) as db,
    ):
        original.backup(db)
        with db:
            db.execute("delete from job")
            db.execute("drop table if exists operation_queue")
        with (
            patch.dict(os.environ, {"RADAR_GITHUB_TOKEN": "offline"}),
            patch.object(Capture, "request", side_effect=AssertionError("network forbidden")),
            patch.object(Capture, "refresh", refresh),
            patch("tools.r11.router.perform", side_effect=AssertionError("billing forbidden")),
        ):
            try:
                with patch.object(rotation, "queue", side_effect=InterruptedError):
                    worker.daily(db, base, when, config)
            except InterruptedError:
                pass
            else:
                raise AssertionError("checkpoint not reached")
            assert worker.oldest_period(db, tomorrow) == when
            worker.daily(db, base, tomorrow, config)
            assert worker.oldest_period(db, tomorrow) == tomorrow

            def snapshot():
                return db.execute(
                    "select job,id,operation,state from operation_queue order by job"
                ).fetchall()

            first = snapshot()
            worker.daily(db, base, when, config)
            assert first and first == snapshot()
            selected = read(day, "selection")
            exited = set(read(day, "previous")) - set(selected["b"])
            reasons = Counter(selected["reasons"].get(str(i), "not-in-pool") for i in exited)
            assert reasons["reserve"] <= config["rotation"]
            members = set(selected["a"] + selected["b"])
            assert members.isdisjoint(read(root, "state/public/revoked"))
            assert not (base / "public/active.json").exists()
            state, cursor = db.execute(
                "select state,cursor from job where task='catalog' and period=?", (period,)
            ).fetchone()
            assert state == ("preview" if revised else "queued")
            if revised:
                from tools.r11.publish import read_projection

                data, _ = read_projection(base)
                assert data["summary"]["partial"]
                assert data["summary"]["textCoverage"] > 0
                if multi:
                    assert data["summary"]["passages"]["count"] >= data["summary"]["textCoverage"]
                assert data["summary"]["statistics"]["all"]["vectors"] > 0
                assert data["version"] == json.loads(cursor)["revision"]
            return dict(
                period=period,
                resumedAt=str(tomorrow.date()),
                state=state,
                pending=json.loads(cursor)["pending"],
                rows=len(first),
                queueHash=key(first),
                operations=db.execute(
                    "select operation,state,count(*) from operation_queue group by 1,2"
                ).fetchall(),
                members=len(members),
                added=len(set(selected["b"]) - set(read(day, "previous"))),
                exitReasons=dict(reasons),
                withdrawn=len(members.intersection(read(root, "state/public/revoked"))),
                replayed=True,
                recordedPool=recorded_pool,
                paid=0,
                published=False,
            )


if __name__ == "__main__":
    os.umask(0o077)
    root = Path(sys.argv[1])
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        result = drill(
            root,
            Path(tmp),
            recorded_pool="--recorded-pool" in sys.argv[2:],
            single="--flash" in sys.argv[2:],
            revised="--revised" in sys.argv[2:],
        )
    save(root / "worker-replay.json", result)
    print(result)
