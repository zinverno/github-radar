"""Private operator summary. Timers, completed jobs and published editions are distinct."""

import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path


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
        rev = db.execute("select rev,created from edition order by created desc limit 1").fetchone()
        stamp = datetime.now(UTC)
        ages = {}
        if rev:
            latest = db.execute(
                """select max(o.at) from member m left join observation o on m.id=o.id
                   where m.rev=? group by m.id""",
                (rev[0],),
            ).fetchall()
            dates = [datetime.fromisoformat(x) for (x,) in latest if x]
            ages = dict(
                total=len(latest),
                missing=len(latest) - len(dates),
                oldest=min(dates).isoformat() if dates else None,
                newest=max(dates).isoformat() if dates else None,
                overdue_week=sum(stamp - t > timedelta(days=7) for t in dates),
            )
        active = root / "public/active.json"
        spending = None
        if db.execute(
            "select 1 from sqlite_master where type='table' and name='charges'"
        ).fetchone():
            cost, held = db.execute(
                """select coalesce(sum(cost),0),coalesce(sum(case when cost is null
                   then held else 0 end),0) from charges"""
            ).fetchone()
            spending = dict(charged_micro_rub=cost, held_micro_rub=held)
        return dict(
            last_success=tasks,
            unfinished=pending,
            latest_build=rev,
            observations=ages,
            active_pointer=json.loads(active.read_bytes())["version"] if active.exists() else None,
            ledger=spending,
        )


if __name__ == "__main__":
    print(json.dumps(report(sys.argv[1]), indent=2))
