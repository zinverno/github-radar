"""Private two-tick acceptance. No production DB, secrets, active pointer or paid client."""

import base64
import json
import os
from contextlib import closing

from tools.r11.acquire import Capture, normalize, now, save
from tools.r11.cohorts import connect, observe
from tools.r11.publish import publish, read_projection, withdrawals
from tools.r11.reading import prepare, tokenizers
from tools.r11.sources import verified

from github_radar.api.routes.catalog import overview, project


def tick(base, checkpoint, queue):
    seed = json.loads((base / "stand.json").read_bytes())
    if (
        any(os.getenv(k) for k in ("RADAR_GITHUB_TOKEN", "RADAR_ROUTERAI_KEY", "DATABASE_URL"))
        or (base / "public/active.json").exists()
        or len(seed["cases"]) > 4
    ):
        raise RuntimeError("stand must be isolated")
    with closing(connect(base / "store.db")) as db:
        invocation = os.environ["INVOCATION_ID"]
        attempts = db.execute("select count(*) from job where task='timer'").fetchone()[0]
        if attempts >= 2:
            return
        started = now()
        checkpoint(db, invocation, "timer", "running")
        api = Capture(base / invocation, search=1, reads=12, anonymous=True)
        total, bad, items = api.search(
            "overlap",
            "is:public fork:false archived:false created:2026-12-01..2026-12-14 stars:>=10",
            size=5,
        )
        if bad or total < len(items):
            raise ValueError("partial discovery")
        new = [
            r["id"]
            for r in items
            if not db.execute("select id from project where id=?", (r["id"],)).fetchone()
        ]
        with db:
            observe(db, items)
        checkpoint(db, invocation, "discovery", "done", dict(found=len(items), new=new))
        docs = {}
        rows = {}
        count = tokenizers(base / "models")["analysis"]
        for case in seed["cases"]:
            i = case["id"]
            prefix = f"/repositories/{i}"
            row = normalize(api.request(prefix), now())
            if i != row["id"] or row["disabled"]:
                raise ValueError("withdrawn")
            rows[i] = row
            with db:
                observe(db, [row])
            content = api.request(prefix + "/readme", params=dict(ref=case["commit"]))
            if content["sha"] != case["blob"]:
                raise ValueError("wrong source")
            d = prepare(
                dict(
                    id=i,
                    commit=case["commit"],
                    **verified(
                        base64.b64decode(content["content"]), content["sha"], content["path"]
                    ),
                ),
                count,
            )
            if d["source"] != case["source"]:
                raise ValueError("different source")
            docs[i] = d
        with db:
            db.executemany(
                "insert or ignore into artifact values(?,?,?,?,?,?,?)", seed["artifacts"]
            )
        # Real discoveries without precomputed results must remain in the queue.
        if items:
            r = items[0]
            i = r["id"]
            if i not in rows:
                history = api.request(f"/repositories/{i}/commits", params=dict(per_page=1))
                commit = history[0]["sha"]
                response = api.request(f"/repositories/{i}/readme", params=dict(ref=commit))
                docs[i] = prepare(
                    dict(
                        id=i,
                        commit=commit,
                        **verified(
                            base64.b64decode(response["content"]), response["sha"], response["path"]
                        ),
                    ),
                    count,
                )
                rows[i] = r
        checkpoint(db, invocation, "observations", "done", dict(ids=sorted(rows)))
        cfg = seed["config"]
        pending = queue(db, docs, cfg["dense"])
        before = read_projection(base)[1]["version"] if attempts else None
        if not withdrawals(base / "public", db).isdisjoint(rows):
            raise ValueError("withdrawn")
        ids = sorted(rows, key=lambda i: (-rows[i]["stars"], i))
        selection = dict(
            a=[],
            b=ids,
            reasons={i: "stand observation" for i in ids},
            summary=dict(
                gaps=["stand only"], a=0, b=len(ids), both=0, union=len(ids), end=started[:10]
            ),
        )
        version = publish(base, db, selection, rows, docs, cfg)
        os.environ["RADAR_CATALOG_POINTER"] = str(base / "public/preview.json")
        response = overview("all")
        if response["revision"] != version or version == before:
            raise ValueError("stale read")
        for case in seed["cases"]:
            if project(version, case["id"])["focus"]["analysisStatus"] != "ok":
                raise ValueError("missing analysis")
        if before and read_projection(base, "preview.previous")[1]["version"] != before:
            raise ValueError("missing prior projection")
        receipt = dict(
            start=started,
            end=now(),
            invocation=invocation,
            revision=version,
            previous=before,
            found=len(items),
            new=new,
            observed=sorted(rows),
            queue=pending,
            ready=len(seed["cases"]),
            index=response["summary"]["index"],
            active=False,
            paid=0,
        )
        checkpoint(db, invocation, "timer", "done", receipt)
        save(base / f"tick{attempts + 1}.json", receipt)
        print(json.dumps(receipt), flush=True)
