"""Offline contract tests. No credentials or live usernames."""

import asyncio
import time
from datetime import date, timedelta
from unittest.mock import AsyncMock

import collector
import httpx
import pytest
from collector import Collector, Unavailable
from service import ENDPOINT, Gateway, application

ORIGIN = "http://127.0.0.1:8000"
DUMMY = "github_pat_" + "x" * 24


def repo(key):
    return dict(
        databaseId=key,
        nameWithOwner=f"demo/p{key}",
        visibility="PUBLIC",
        primaryLanguage={"name": "Python"},
        repositoryTopics={"nodes": [], "pageInfo": {"hasNextPage": False}},
    )


def example(kind, params):
    name = params["login"]
    user = dict(id="demo", login=name, createdAt="2022-01-03T00:00:00Z")
    if kind in ("owned", "repos"):
        second = kind == "owned"
        start = 21 if second else 1
        user["owned"] = dict(
            totalCount=45,
            nodes=[repo(x) for x in range(start, start + 20)],
            pageInfo={"hasNextPage": True, "endCursor": "page3" if second else "page2"},
        )
        if second:
            assert params["cursor"] == "page2"
            return user
    for label, a, b in [("current", "from", "to"), ("previous", "a", "b")]:
        if a not in params:
            continue
        lo, hi = params[a], params[b]
        first = date.fromisoformat(lo[:10])
        days = [
            first + timedelta(days=i) for i in range((date.fromisoformat(hi[:10]) - first).days + 1)
        ]
        rows = [dict(date=str(d), contributionCount=1) for d in days]
        amount = len(days)
        w = dict(
            startedAt=lo,
            endedAt=hi,
            commits=amount,
            pulls=0,
            reviews=0,
            issues=0,
            restricted=0,
            totalRepos=1,
            contributionCalendar=dict(
                totalContributions=amount, weeks=[dict(contributionDays=rows)]
            ),
        )
        if kind == "check":
            for key in ["pullRequest", "issue", "pullRequestReview"]:
                w[key + "Contributions"] = {"totalCount": 0}
        if label == "current":
            records = dict(
                totalCount=amount,
                pageInfo={"hasNextPage": amount > 100},
                nodes=[dict(occurredAt=str(d) + "T00:00:00Z", commitCount=1) for d in days[:100]],
            )
            w["commitContributionsByRepository"] = [dict(repository=repo(1), contributions=records)]
        user[label] = w
    return user


async def test_cold_single_flight_cancel_cache_expiry_eviction_and_throttle(monkeypatch):
    sender = AsyncMock(side_effect=example)
    c = Collector(sender)
    results = await asyncio.gather(*(c.read("DEMO-user") for _ in range(5)))
    assert sender.await_count == 8 and len(c.cache) == 1
    r = results[0]
    assert r["verification"]["checked"] and r["verification"]["recovered"] == 1
    assert r["projects"][0]["commits"] == 346
    assert r["moreOwned"] and len(r["owned"]) == 40
    r["current"]["days"].clear()
    assert await c.read("demo-user") == results[1]
    assert sender.await_count == 8
    for n in range(4):
        await c.read(f"demo-{n}")
    assert len(c.cache) == 4 and (collector.VERSION, "demo-user") not in c.cache
    c.cache[(collector.VERSION, "demo-3")] = (0, None)
    await c.read("demo-3")
    monkeypatch.setattr(collector, "VERSION", ("test", 2026, "12-13"))
    await c.read("demo-3")
    assert sender.await_count == 56
    with pytest.raises(Unavailable, match="busy"):
        await c.read("demo-3")


async def test_queue_and_cancel():
    block = asyncio.Event()
    entered = asyncio.Event()

    async def send(kind, p):
        entered.set()
        await block.wait()
        return example(kind, p)

    c = Collector(send)
    first = asyncio.create_task(c.read("demo-a"))
    await entered.wait()
    waiting = [asyncio.create_task(c.read(n)) for n in ["demo-b", "demo-c", "demo-a"]]
    await asyncio.sleep(0)
    with pytest.raises(Unavailable, match="busy"):
        await c.read("demo-d")
    first.cancel()
    block.set()
    with pytest.raises(asyncio.CancelledError):
        await first
    assert all(r["verification"]["checked"] for r in await asyncio.gather(*waiting))
    assert not c.pending


@pytest.mark.parametrize(
    "reason",
    [
        "changed",
        "bad_date",
        "unknown",
        "null",
        "own",
        "split",
        "clipped",
        "identity",
        "timeout",
        "private",
        "duplicate",
        "language",
    ],
)
async def test_keep_only_supported_facts(reason):
    async def send(kind, p):
        u = example(kind, p)
        w = u.get("current", {})
        if kind == "check":
            if reason == "bad_date":
                w["startedAt"] = "2026-01-02T00:00:00Z"
            if reason == "changed":
                cal = w["contributionCalendar"]
                cal["weeks"][0]["contributionDays"][33]["contributionCount"] = 2
                cal["totalContributions"] += 1
            if reason == "null":
                w["reviews"] = None
        if kind == "stats" and reason == "unknown":
            return None
        if kind == "owned" and reason == "own":
            u["owned"]["nodes"][0] = repo(1)
        if kind == "repos":
            if reason == "private":
                u["owned"]["nodes"][0]["visibility"] = "PRIVATE"
            if reason == "identity":
                u["id"] = "different"
            if reason == "timeout":
                raise TimeoutError
            if reason == "duplicate":
                nodes = w["commitContributionsByRepository"][0]["contributions"]["nodes"]
                nodes[1] = nodes[0]
        if kind == "split":
            if reason == "split":
                w["reviews"] = 2
                cal = w["contributionCalendar"]
                cal["weeks"][0]["contributionDays"][0]["contributionCount"] += 2
                cal["totalContributions"] += 2
            if reason == "clipped":
                w["totalRepos"] = 101
        if reason == "language" and "commitContributionsByRepository" in w:
            w["commitContributionsByRepository"][0]["repository"]["primaryLanguage"] = None
        return u

    c = Collector(send)
    if reason in ("bad_date", "unknown", "identity", "private"):
        with pytest.raises(Unavailable):
            await c.read("demo-test")
        assert not c.cache
        return
    r = await c.read("demo-test")
    assert r["previous"]["days"] == [1] * 346 and r["current"]["commits"] == 346
    if reason == "changed":
        assert r["current"]["days"] == []
    if reason == "split":
        assert r["current"]["days"] == [1] * 346 and r["current"]["reviews"] == 0
        assert "2026_split_reviews" in r["verification"]["issues"]
    if reason == "null":
        assert r["current"]["reviews"] is None
    if reason == "clipped":
        assert r["projects"][0]["commits"] is None
    if reason == "language":
        assert r["projects"][0]["language"] is None
    if reason in ("own", "timeout", "duplicate"):
        assert r["problem"] == "incomplete" and not c.cache
    if reason not in ("own", "language"):
        assert not r["verification"]["checked"]


@pytest.mark.parametrize(
    "status,case",
    [
        (302, "redirect"),
        (401, "auth"),
        (429, "limited"),
        (200, "large"),
        (200, "points"),
        (200, "missing"),
        (200, "graphql"),
        (200, "unknown"),
        (200, "quota"),
        (200, "timeout"),
    ],
)
async def test_transport_stop_and_recovery(tmp_path, monkeypatch, status, case):
    g = Gateway(DUMMY, tmp_path)
    calls = []

    async def fake(client, request, **kwargs):
        assert str(request.url) == "https://api.github.com/graphql" and request.method == "POST"
        assert not client.trust_env and not client.follow_redirects
        assert DUMMY not in str(request.content)
        calls.append(True)
        quota = dict(cost=1, resetAt="2026-12-15T00:00:00Z", remaining=900)
        payload = dict(data=dict(rateLimit=quota, user={"login": "demo"}))
        if len(calls) == 1:
            if case == "timeout":
                raise httpx.ReadTimeout("secret")
            if case == "large":
                return httpx.Response(200, stream=httpx.ByteStream(b"x" * 1048577))
            if case == "points":
                quota["cost"] = 3
            if case == "missing":
                quota.pop("cost")
            if case == "quota":
                quota["remaining"] = 30
            if case in ("graphql", "unknown"):
                payload["errors"] = [
                    dict(type="NOT_FOUND" if case == "unknown" else "OTHER", message="secret")
                ]
                payload["data"]["user"] = None
        import json

        return httpx.Response(
            status if len(calls) == 1 else 200,
            stream=httpx.ByteStream(json.dumps(payload).encode()),
        )

    monkeypatch.setattr(httpx.AsyncClient, "send", fake)
    with pytest.raises(Unavailable) as error:
        await g.send("stats", {})
    assert "secret" not in str(error.value)
    if case == "unknown":
        assert str(error.value) == "missing_user"
    if case not in ("unknown", "graphql"):
        with pytest.raises(Unavailable, match="busy"):
            await g.send("stats", {})
    assert len(calls) == len(g.entries) == 1
    assert DUMMY not in g.file.read_text() and "secret" not in g.file.read_text()
    monkeypatch.setattr(time, "time", lambda: g.entries[0]["at"] + 3700)
    assert (await g.send("stats", {}))["login"] == "demo"


@pytest.mark.parametrize("calls,points", [(1, 100), (10, 2)])
async def test_persistent_budget_and_one_worker(tmp_path, calls, points):
    g = Gateway(DUMMY, tmp_path, max_calls=calls, max_points=points)
    with pytest.raises(BlockingIOError):
        Gateway(DUMMY, tmp_path)

    async def post(query, params, receipt):
        assert g.file.exists() and not receipt["reported"]
        return {"data": {"user": {}, "rateLimit": {"cost": 1, "remaining": 400, "resetAt": "time"}}}

    g.post = post
    await g.send("stats", {})
    g.lock.close()
    new = Gateway(DUMMY, tmp_path, max_calls=calls, max_points=points)
    with pytest.raises(Unavailable, match="busy"):
        await new.send("stats", {})


async def test_endpoint_boundary_and_isolation():
    fake = AsyncMock(side_effect=example)
    app = application(Collector(fake), ORIGIN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
        for path in ["/2026", "/api/v1/explore", "/api/v1/ai", "/docs", "/openapi.json"]:
            assert (await client.get(path)).status_code == 404
        assert (await client.get(ENDPOINT)).status_code == 405
        data = {"login": "demo"}
        assert (await client.post(ENDPOINT, json=data)).status_code == 403
        client.headers["origin"] = ORIGIN
        for bad in ["-demo", "a--b", "a/b", "x" * 40, "name\n", 1, None, ""]:
            assert (await client.post(ENDPOINT, json={"login": bad})).status_code == 400
        assert (await client.post(ENDPOINT, json=data | {"query": "ignored"})).status_code == 400
        assert (
            await client.post(
                ENDPOINT, content=b"X" * 1000, headers={"content-type": "application/json"}
            )
        ).status_code == 400
        assert not fake.await_count
        result = await client.post(ENDPOINT, json=data)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert result.json()["login"] == "demo"
        assert not result.json()["synthetic"]
        assert (await client.post("/", json=data)).json() == result.json()
        assert fake.await_count == 8
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application(None, ORIGIN)),
        base_url=ORIGIN,
        headers={"origin": ORIGIN},
    ) as client:
        assert (await client.post(ENDPOINT, json=data)).status_code == 503
