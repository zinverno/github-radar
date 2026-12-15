"""Private, restartable GitHub capture. Never persist an API envelope or a token."""

import argparse
import hashlib
import json
import os
import re
import tempfile
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx

from github_radar.config.settings import GitHubRequestLimits
from github_radar.github.budget import RequestBudget

START = date(2026, 1, 1)
BANDS = ("0..99", "100..999", "1000..9999", ">=10000")
DOMAINS = (
    "systems-programming compiler database networking security docker rust web android "
    "developer-tools knowledge-management local-first game-development javascript "
    "scientific-computing graphics machine-learning linux kubernetes typescript python"
).split()
NODES = """query($ids:[ID!]!){nodes(ids:$ids){... on Repository{id databaseId nameWithOwner
 isArchived isDisabled isFork visibility stargazerCount createdAt pushedAt primaryLanguage{name}
 repositoryTopics(first:100){nodes{topic{name}}} defaultBranchRef{target{oid}}}}
 rateLimit{remaining cost}}"""


def now():
    return datetime.now(UTC).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(data, stream, separators=(",", ":"), sort_keys=True)
            stream.flush()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def valid_name(s):
    return re.fullmatch(r"[a-zA-Z0-9._-]+/[a-zA-Z0-9._-]+", s) and not {".", ".."}.intersection(
        s.split("/")
    )


def normalize(r, stamp):
    if (
        type(r["id"]) is not int
        or r["id"] <= 0
        or not valid_name(r["full_name"])
        or r["html_url"] != "https://github.com/" + r["full_name"]
        or r["private"] is not False
        or r["visibility"] != "public"
        or r["fork"] is not False
        or not r["node_id"]
        or type(r["stargazers_count"]) is not int
        or r["stargazers_count"] < 0
    ):
        raise ValueError("invalid public search identity")
    return dict(
        id=r["id"],
        node=r["node_id"],
        name=r["full_name"],
        stars=r["stargazers_count"],
        created=r["created_at"],
        pushed=r["pushed_at"],
        tags=r["topics"],
        language=r["language"],
        archived=r["archived"],
        disabled=r["disabled"],
        observed=stamp,
    )


class Capture:
    def __init__(self, root, search=300, reads=250, *, anonymous=False):
        self.anonymous = anonymous
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.last = 0
        self.gaps = []
        self.client = httpx.Client(
            base_url="https://api.github.com",
            timeout=40,
            trust_env=False,
            headers={
                **(
                    {}
                    if anonymous
                    else {"Authorization": "Bearer " + os.environ["RADAR_GITHUB_TOKEN"]}
                ),
                "User-Agent": "github-radar-r11",
                "Accept": "application/vnd.github+json",
            },
        )
        self.budget = RequestBudget(GitHubRequestLimits(total=search + reads, search=search))
        self.reads = reads
        self.journal = self.root / "calls.jsonl"
        if self.journal.exists():
            for line in self.journal.read_text().splitlines():
                entry = json.loads(line)
                if entry["event"] == "sent" and entry["time"][:10] == now()[:10]:
                    self.budget.consume(entry["path"])
                    if entry["path"] != "/search/repositories":
                        self.reads -= 1

    def log(self, **event):
        with self.journal.open("a") as f:
            print(json.dumps(dict(time=now(), **event)), file=f, flush=True)
            os.fsync(f.fileno())

    def request(self, path, **kwargs):
        if path.startswith("/search"):
            time.sleep(max(0, self.last + (6.5 if self.anonymous else 2.35) - time.monotonic()))
            self.last = time.monotonic()
        else:
            if self.reads <= 0:
                raise RuntimeError("read budget exhausted")
            self.reads -= 1
        self.budget.consume(path)
        self.log(event="sent", path=path)
        resp = self.client.request("POST" if "json" in kwargs else "GET", path, **kwargs)
        left = int(resp.headers.get("x-ratelimit-remaining", "-1"))
        self.log(
            event="received",
            status=resp.status_code,
            remaining=left,
            reset=resp.headers.get("x-ratelimit-reset"),
            hash=digest(resp.content),
        )
        if resp.status_code != 200:
            raise RuntimeError(f"GitHub {resp.status_code}")
        if left < 0 or (not path.startswith("/search") and left < (6 if self.anonymous else 150)):
            raise RuntimeError("quota reserve")
        if left < 3:
            time.sleep(max(1, int(resp.headers["x-ratelimit-reset"]) - time.time() + 2))
        return resp.json()

    def cached(self, key, fn):
        p = self.root / (digest(json.dumps(key, sort_keys=True).encode()) + ".json")
        if not p.exists():
            result = fn()
            save(
                p,
                dict(key=key, data=result, sha=digest(json.dumps(result, sort_keys=True).encode())),
            )
        item = json.loads(p.read_bytes())
        if digest(json.dumps(item["data"], sort_keys=True).encode()) != item["sha"]:
            raise ValueError("changed checkpoint")
        return item["data"]

    def search(self, phase, q, order="desc", sort="stars", size=100):
        def fetch():
            r = self.request(
                "/search/repositories",
                params=dict(q=q, order=order, per_page=size, **({"sort": sort} if sort else {})),
            )
            stamp = now()
            if type(r["incomplete_results"]) is not bool or not isinstance(r["total_count"], int):
                raise ValueError("malformed response")
            if phase in ("reserve", "overlap") and r["incomplete_results"]:
                # Unlike a recursive rank split these leaves must be retried, never cached.
                raise ValueError("partial candidate response")
            rows = [normalize(x, stamp) for x in r["items"]]
            print(stamp, phase, q, r["total_count"], len(rows), r["incomplete_results"], flush=True)
            return [r["total_count"], r["incomplete_results"], rows]

        return self.cached([phase, q, order, sort, size], fetch)

    def sweep(self, phase, end, floor, width, upper=None):
        data = []

        def block(lo_date, r, f, t):
            stars = f">={f}" if t is None else f"{f}..{t}"
            count, partial, rows = self.search(
                phase,
                f"is:public fork:false created:{lo_date}..{r} stars:{stars}",
                "asc" if phase == "B" else "desc",
            )
            if (
                partial
                or count > 100
                or count != len(rows)
                or len({x["id"] for x in rows}) != count
            ):
                if lo_date < r:
                    m = lo_date + (r - lo_date) // 2
                    block(lo_date, m, f, t)
                    block(m + timedelta(days=1), r, f, t)
                elif f < 100000000 and (t is None or t > f):
                    mid = (t + f) // 2 if t is not None else max(1, f * 2)
                    block(lo_date, r, f, mid)
                    block(lo_date, r, mid + 1, t)
                else:
                    pieces = []
                    for archive in ("true", "false"):
                        n, bad, part = self.search(
                            phase + "-check",
                            f"is:public fork:false created:{lo_date} stars:{f} archived:{archive}",
                        )
                        if bad or n != len(part):
                            self.gaps.append(
                                dict(
                                    phase=phase,
                                    day=str(lo_date),
                                    stars=f,
                                    archive=archive,
                                    reported=n,
                                    returned=len(part),
                                )
                            )
                            continue
                        pieces.extend(part)
                    if len(pieces) != count:
                        self.gaps.append(
                            dict(
                                phase=phase,
                                day=str(lo_date),
                                stars=f,
                                reported=count,
                                returned=len(pieces),
                            )
                        )
                    for x in pieces:
                        if x["created"][:10] != str(lo_date) or x["stars"] != f:
                            raise ValueError("bad witness")
                        if not x["disabled"]:
                            data.append(x)
                return
            for x in rows:
                if not (
                    lo_date <= date.fromisoformat(x["created"][:10]) <= r
                    and f <= x["stars"]
                    and (t is None or x["stars"] <= t)
                ):
                    raise ValueError("out-of-range result")
                if not x["disabled"]:
                    data.append(x)

        lo_date = START
        while lo_date <= end:
            r = min(end, lo_date + timedelta(days=width - 1))
            block(lo_date, r, floor, upper)
            lo_date = r + timedelta(days=1)
        if len(data) != len({r["id"] for r in data}) or len(data) != len(
            {r["name"].lower() for r in data}
        ):
            raise ValueError("duplicate leaf identity")
        return sorted(data, key=lambda x: (-x["stars"], x["id"]))

    def top(self, end, size):
        lo, hi = 0, 4096
        for _ in range(20):
            floor = (lo + hi) // 2
            n, partial, _ = self.search(
                "probe", f"is:public fork:false created:{START}..{end} stars:>={floor}", size=1
            )
            if not partial and size * 1.08 <= n <= size * 1.22:
                break
            if n > size * 1.22:
                lo = floor + 1
                if lo >= hi:
                    hi *= 2
            else:
                hi = floor - 1
            if hi < lo:
                break
        first = self.sweep("A", end, floor, max(1, 18000 // size))
        if len(first) <= size:
            raise ValueError("insufficient preliminary coverage")
        f = max(
            floor,
            min(
                first[size - 1]["stars"] * 98 // 100,
                first[min(len(first) - 1, size + 100)]["stars"],
            ),
        )
        final = self.sweep("B", end, f, max(1, 21000 // size))
        if len(final) <= size or final[size - 1]["stars"] <= f:
            raise ValueError("unproven cutoff")
        cut = final[size - 1]["stars"]
        witness = self.sweep("tie", end, cut, 400, cut)
        tied = [r["id"] for r in final if r["stars"] == cut]
        if tied != [r["id"] for r in witness]:
            raise ValueError("tie changed, recapture required")
        save(
            self.root / "top.json",
            dict(
                end=str(end),
                floor=f,
                cut=cut,
                tie=tied,
                size=size,
                rows=final,
                gaps=self.gaps,
                finished=now(),
            ),
        )

    def reserve(self, end):
        rows = {}
        for i, tag in enumerate(["", *DOMAINS]):
            for j, stars in enumerate(BANDS):
                q = (
                    f"topic:{tag} " if tag else ""
                ) + f"stars:{stars} pushed:{START}..{end} fork:false archived:false is:public"
                _, partial, items = self.search("reserve", q, sort="updated" if (i + j) % 2 else "")
                if partial:
                    raise ValueError("partial candidate response")
                for x in items:
                    rows[x["id"]] = x
        save(self.root / "reserve.json", list(rows.values()))

    def refresh(self, identities, on_batch=None):
        rows = []
        for i in range(0, len(identities), 40):
            batch = identities[i : i + 40]
            ids = [x["node"] for x in batch]

            def fetch():
                data = self.request("/graphql", json={"query": NODES, "variables": {"ids": ids}})
                if any(e.get("type") != "NOT_FOUND" for e in data.get("errors", [])):
                    raise ValueError("partial GitHub metadata")
                stamp = now()
                res = []
                for prev, r in zip(batch, data["data"]["nodes"], strict=True):
                    if not r or r["visibility"] != "PUBLIC" or r["isDisabled"] or r["isFork"]:
                        res.append(dict(id=prev["id"], hidden=True, observed=stamp))
                        continue
                    if (
                        r["id"] != prev["node"]
                        or r["databaseId"] != prev["id"]
                        or not valid_name(r["nameWithOwner"])
                    ):
                        raise ValueError("changed identity")
                    res.append(
                        dict(
                            id=r["databaseId"],
                            node=r["id"],
                            name=r["nameWithOwner"],
                            archived=r["isArchived"],
                            disabled=False,
                            stars=r["stargazerCount"],
                            pushed=r["pushedAt"],
                            created=r["createdAt"],
                            observed=stamp,
                            language=(r["primaryLanguage"] or {}).get("name"),
                            commit=((r["defaultBranchRef"] or {}).get("target") or {}).get("oid"),
                            tags=[t["topic"]["name"] for t in r["repositoryTopics"]["nodes"]],
                        )
                    )
                return res

            result = self.cached(["refresh", ids], fetch)
            if on_batch:
                on_batch(result)
            rows.extend(result)
        return rows


if __name__ == "__main__":
    os.umask(0o077)
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("operation", choices=["top", "reserve", "refresh"])
    p.add_argument("--size", default=3000, type=int)
    p.add_argument("--input", type=Path)
    args = p.parse_args()
    client = Capture(args.root)
    end = min(datetime.now(UTC).date() - timedelta(days=1), date(2026, 12, 31))
    if args.operation == "refresh":
        save(args.root / "fresh.json", client.refresh(json.loads(args.input.read_bytes())))
    elif args.operation == "top":
        client.top(end, args.size)
    else:
        client.reserve(end)
