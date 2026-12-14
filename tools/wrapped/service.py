"""Standalone Personal Wrapped worker. No Radar settings, database or public Web imports."""

import asyncio
import fcntl
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from collector import QUERIES, Collector, Unavailable, count
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ENDPOINT = "/api/wrapped/personal"
LIMIT = 1024 * 1024
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


class Gateway:
    """One worker per credential. Persist reservations before each POST, including failures."""

    def __init__(self, token, folder, *, max_calls=240, max_points=480):
        if not re.fullmatch(r"github_pat_[a-zA-Z0-9_]{20,}", token):
            raise ValueError("Dedicated public-only fine-grained credential required")
        self.token = token
        self.lock = (folder / "worker.lock").open("a")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.file = folder / "budget.json"
        state = json.loads(self.file.read_bytes()) if self.file.exists() else {}
        self.entries = state.get("entries", [])
        self.blocked = state.get("blocked", 0)
        self.max_calls = max_calls
        self.max_points = max_points

    def save(self):
        path = self.file.with_suffix(".tmp")
        with path.open("w") as f:
            json.dump(dict(entries=self.entries, blocked=self.blocked), f)
            f.flush()
            os.fsync(f.fileno())
        path.replace(self.file)

    async def send(self, name, params):
        return await self.request(QUERIES[name], params)

    async def request(self, query, params):
        now = time.time()
        self.entries = [r for r in self.entries if r["at"] > now - 3600]
        if (
            self.blocked > now
            or len(self.entries) >= self.max_calls
            or sum(r["points"] for r in self.entries) + 2 > self.max_points
        ):
            raise Unavailable("busy")
        receipt = {"at": now, "points": 2, "reported": False}
        self.entries.append(receipt)
        self.save()
        try:
            async with asyncio.timeout(10):
                answer = await self.post(query, params, receipt)
            data = answer["data"]
            quota = data["rateLimit"]
            cost = count(quota["cost"])
            receipt.update(
                points=cost,
                reported=True,
                remaining=count(quota["remaining"]),
                reset=quota["resetAt"],
            )
            if not 1 <= cost <= 2:
                self.blocked = now + 3600
                raise Unavailable("unexpected_cost")
            if min(receipt.get("left", quota["remaining"]), quota["remaining"]) < 100:
                self.blocked = max(now + 3600, receipt.get("resetEpoch", 0))
                raise Unavailable("busy")
            errors = answer.get("errors")
            if errors:
                if data.get("user") is None and all(e.get("type") == "NOT_FOUND" for e in errors):
                    raise Unavailable("missing_user")
                if any(e.get("type") == "RATE_LIMITED" for e in errors):
                    self.blocked = max(now + 3600, receipt.get("resetEpoch", 0))
                raise Unavailable("graphql_error")
            return data.get("user")
        except (httpx.HTTPError, TimeoutError, KeyError, AttributeError, TypeError, ValueError):
            raise Unavailable("upstream_error") from None
        finally:
            # Unknown cost keeps the whole reservation. No automatic retries.
            if not receipt["reported"]:
                self.blocked = max(self.blocked, time.time() + 60)
            self.save()

    async def post(self, query, params, receipt):
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=9) as client:
            async with client.stream(
                "POST",
                "https://api.github.com/graphql",
                headers={"Authorization": "Bearer " + self.token, "Accept-Encoding": "identity"},
                json={"query": query, "variables": params},
            ) as response:
                h = response.headers
                receipt["status"] = response.status_code
                if "x-ratelimit-remaining" in h:
                    receipt["left"] = int(h["x-ratelimit-remaining"])
                if "x-ratelimit-reset" in h:
                    receipt["resetEpoch"] = int(h["x-ratelimit-reset"])
                if (
                    response.status_code in {401, 403, 429}
                    or "retry-after" in h
                    or receipt.get("left") == 0
                ):
                    # Never shorten a provider cooldown.
                    self.blocked = max(
                        time.time() + 3600,
                        receipt.get("resetEpoch", 0),
                        time.time() + int(h.get("retry-after", 0)),
                    )
                    raise Unavailable("busy")
                if (
                    response.status_code != 200
                    or h.get("content-encoding", "identity") != "identity"
                    or h.get("x-oauth-scopes")
                    or h.get("x-ratelimit-resource", "graphql") != "graphql"
                ):
                    raise Unavailable("upstream_error")
                raw = bytearray()
                async for part in response.aiter_raw():
                    if len(raw) + len(part) > LIMIT:
                        raise Unavailable("response_too_large")
                    raw.extend(part)
                return json.loads(raw)


def application(reader, origin):
    url = urlsplit(origin)
    if (
        url.scheme not in ("https", "http")
        or not url.hostname
        or url.username
        or (url.scheme == "http" and url.hostname != "127.0.0.1")
        or origin != f"{url.scheme}://{url.netloc}"
    ):
        raise ValueError("Expected one HTTPS origin or loopback")
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)

    def error(code, status=503):
        return JSONResponse({"error": code}, status_code=status, headers=HEADERS)

    # A path mounted by Funnel may arrive stripped. This worker has no other handlers.
    @app.post("/")
    @app.post(ENDPOINT)
    async def profile(request: Request):
        if (
            request.headers.getlist("origin") != [origin]
            or request.url.query
            or request.headers.get("content-type") != "application/json"
            or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        ):
            return error("forbidden", 403)
        if reader is None:
            return error("disabled")
        try:
            async with asyncio.timeout(2):
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 96:
                        return error("invalid_login", 400)
                    body.extend(chunk)
                args = json.loads(body)
                if type(args) is not dict or set(args) != {"login"}:
                    return error("invalid_login", 400)
        except (TimeoutError, ValueError, UnicodeError):
            return error("invalid_login", 400)
        try:
            result = await reader.read(args["login"])
            return JSONResponse(result, headers=HEADERS)
        except Unavailable as e:
            code = str(e)
            status = {
                "invalid_login": 400,
                "missing_user": 404,
                "busy": 429,
                "after_cutoff": 422,
            }.get(code)
            return error(code, status) if status else error("unavailable")
        except (TimeoutError, ValueError, KeyError, TypeError, AttributeError, OSError):
            return error("unavailable")

    return app


if __name__ == "__main__":
    os.umask(0o077)
    github = Gateway(Path("/run/secrets/personal").read_text().strip(), Path("/state"))
    uvicorn.run(
        application(Collector(github.send), os.environ["PERSONAL_ORIGIN"]),
        host="0.0.0.0",
        port=8080,
        workers=1,
        access_log=False,
        proxy_headers=False,
        server_header=False,
        timeout_keep_alive=2,
        limit_concurrency=16,
    )
