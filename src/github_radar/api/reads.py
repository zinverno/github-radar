"""One worker-local generation of derived, read-only public data."""

from __future__ import annotations

import asyncio
import hashlib
import sys
from collections.abc import Awaitable, Callable
from typing import cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from github_radar.storage import repositories as storage

# Leave space for the interpreter, transient ORM rows, responses and a replacement.
MAX_BYTES = 128 * 1024 * 1024
MAX_PROJECTIONS = 16


def _size(value: object, remaining: int) -> int:
    """Count shared objects once within each projection, stopping at the budget."""
    seen: set[int] = set()
    stack = [value]
    size = 0
    while stack and size <= remaining:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        size += sys.getsizeof(item)
        if isinstance(item, dict):
            stack.extend(item.keys())
            stack.extend(item.values())
        elif isinstance(item, (list, tuple, set, frozenset)):
            stack.extend(item)
        elif hasattr(item, "__dict__") and not isinstance(item, type):
            stack.append(vars(item))
    return size


class ReadCache:
    """Only derived values are shared. Never cache sessions, ORM rows or responses."""

    def __init__(self) -> None:
        self.revision = ""
        self.entries: dict[str, object] = {}
        self.remaining = MAX_BYTES
        self.locks: dict[str, asyncio.Lock] = {}

    async def attach(self, session: AsyncSession) -> None:
        # The key and every subsequent read must see the same committed data.
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        snapshot = (
            await session.execute(
                text(
                    "SELECT pg_postmaster_start_time()::text || '/' || pg_current_snapshot()::text"
                )
            )
        ).scalar_one()
        revision = hashlib.sha256(snapshot.encode()).hexdigest()
        if self.revision != revision:
            self.entries.clear()
            self.remaining = MAX_BYTES
            self.revision = revision
        session.info["public_revision"] = revision
        # No observations means a wall-clock anchor. Never retain those calculations.
        if self.entries or await storage.newest_observation_at(session) is not None:
            session.info["public_reads"] = self


async def read_once[T](
    session: AsyncSession,
    key: str,
    build: Callable[[], Awaitable[T]],
) -> T:
    """Coalesce misses by fixed projection name. Old requests cannot refill a new revision."""
    cache: ReadCache | None = session.info.get("public_reads")
    if cache is None:
        return await build()
    if key not in cache.locks and len(cache.locks) >= MAX_PROJECTIONS:
        return await build()
    revision = session.info["public_revision"]
    async with cache.locks.setdefault(key, asyncio.Lock()):
        if revision == cache.revision and key in cache.entries:
            return cast(T, cache.entries[key])
        value = await build()
        if revision == cache.revision:
            cost = _size(value, cache.remaining)
            if cost <= cache.remaining:
                cache.entries[key] = value
                cache.remaining -= cost
        return value
