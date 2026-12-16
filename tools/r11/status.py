"""Private operator summary. Timers, completed jobs and published editions are distinct."""

import json
import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tools.r11.publish import read_projection


def projection(root, name):
    target = root / "public"
    pointer = target / (name + ".json")
    if not pointer.exists():
        return None
    try:
        data, manifest = read_projection(root, name)
        return dict(
            revision=manifest["version"],
            sha256=manifest["sha256"],
            index=data["summary"]["index"],
            sources=dict(Counter(r["status"] for r in data["records"])),
            vectors=sum(r["vector"] for r in data["records"]),
            coverage_gaps=bool(data["summary"]["gaps"]),
        )
    except (OSError, KeyError, ValueError, TypeError):
        return {"error": "projection unavailable"}


def report(root):
    root = Path(root)
    with closing(
        sqlite3.connect((root / "store.db").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        tasks = {}
        for task, finished, cursor in db.execute(
            "select task,finished,cursor from job where state='done' order by finished desc"
        ):
            if task not in tasks:
                tasks[task] = dict(finished=finished, result=json.loads(cursor))
        pending = db.execute(
            "select period,task,state from job where state!='done' order by period desc"
        ).fetchall()
        queue = [
            dict(period=p, task=t, **json.loads(cursor))
            for p, t, cursor in db.execute(
                "select period,task,cursor from job "
                "where state in ('waiting','queued','preview') order by period desc"
            )
        ]
        rev = db.execute("select rev,created from edition order by created desc limit 1").fetchone()
        stamp = datetime.now(UTC)
        ages = {}
        if rev:
            latest = db.execute(
                """select max(o.at) from member m left join observation o on m.id=o.id
                   where m.rev=? group by m.id""",
                (rev[0],),
            ).fetchall()
            parsed = (datetime.fromisoformat(x) for (x,) in latest if x)
            # A timestamp without an offset cannot establish freshness against the UTC schedule.
            dates = [t.astimezone(UTC) for t in parsed if t.tzinfo is not None]
            ages = dict(
                total=len(latest),
                missing=len(latest) - len(dates),
                oldest=min(dates).isoformat() if dates else None,
                newest=max(dates).isoformat() if dates else None,
                overdue_week=sum(stamp - t > timedelta(days=7) for t in dates),
            )
        active = projection(root, "active")
        spending = None
        if db.execute(
            "select 1 from sqlite_master where type='table' and name='charges'"
        ).fetchone():
            cost, held = db.execute(
                """select coalesce(sum(cost),0),coalesce(sum(case when cost is null
                   then held else 0 end),0) from charges"""
            ).fetchone()
            spending = dict(charged_micro_rub=cost, held_micro_rub=held)
        operations = {}
        if db.execute("select 1 from sqlite_master where name='operation_queue'").fetchone():
            operations = dict(
                db.execute("select state,count(*) from operation_queue group by state")
            )
        return dict(
            operations=operations,
            last_success=tasks,
            unfinished=pending,
            queue=queue,
            latest_build=rev,
            observations=ages,
            active_pointer=active.get("revision") if active else None,
            active=active,
            preview=projection(root, "preview"),
            ledger=spending,
        )


if __name__ == "__main__":
    print(json.dumps(report(sys.argv[1]), indent=2))
