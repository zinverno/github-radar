"""Reconcile both APIs over the original singleton and its neighbours."""

import os
import sys
from datetime import date, timedelta
from pathlib import Path

from tools.r11.acquire import Capture, now, save


def run(root):
    client = Capture(root, 20, 20)
    output = []
    for d, stars in [("2026-10-29", 3259), ("2026-12-01", 1935)]:
        day = date.fromisoformat(d)
        for days, span in ((0, 0), (0, 1), (1, 0), (1, 10), (0, 100), (1, 100)):
            bounds = f"{day - timedelta(days=days)}..{day + timedelta(days=days)}"
            q = f"is:public fork:false created:{bounds} stars:{stars - span}..{stars + span}"
            count, bad, rows = client.search("R111", q)
            result = client.request(
                "/graphql",
                json=dict(
                    query="""query($q:String!){
               search(query:$q,type:REPOSITORY,first:100){repositoryCount pageInfo{hasNextPage}
               nodes{... on Repository{databaseId stargazerCount}}}}""",
                    variables={"q": q},
                ),
            )
            if result.get("errors"):
                raise ValueError("partial response")
            data = result["data"]["search"]
            if data["pageInfo"]["hasNextPage"]:
                raise ValueError("narrow window")
            output.append(
                dict(
                    query=q,
                    time=now(),
                    rest=count,
                    partial=bad,
                    graphql=data["repositoryCount"],
                    restIds=sorted((r["id"], r["stars"]) for r in rows),
                    graphIds=sorted((r["databaseId"], r["stargazerCount"]) for r in data["nodes"]),
                )
            )
            save(root / "evidence.json", output)


if __name__ == "__main__":
    os.umask(0o077)
    run(Path(sys.argv[1]))
