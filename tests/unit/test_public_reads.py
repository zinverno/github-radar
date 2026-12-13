"""Public projection retention and isolation, independent of PostgreSQL."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from github_radar.api.reads import MAX_PROJECTIONS, ReadCache, read_once


async def test_simultaneous_misses_share_one_success_only() -> None:
    cache = ReadCache()
    cache.revision = "a"
    info = {"public_reads": cache, "public_revision": "a"}
    async with AsyncSession(info=info) as one, AsyncSession(info=info) as two:
        build = AsyncMock(side_effect=RuntimeError)
        with pytest.raises(RuntimeError):
            await read_once(one, "graph", build)
        calls = 0

        async def projection() -> list[int]:
            nonlocal calls
            calls += 1
            await asyncio.sleep(0)
            return [42]

        first, second = await asyncio.gather(
            read_once(one, "graph", projection), read_once(two, "graph", projection)
        )
        assert first == second == [42]
        assert calls == 1
        cache.revision = "b"
        cache.entries.clear()
        assert await read_once(one, "graph", projection) == [42]
        assert not cache.entries


async def test_projection_limits_bypass_storage_without_truncation() -> None:
    cache = ReadCache()
    cache.remaining = 1024
    payload = [{"nested": "large" * 1024}]
    build = AsyncMock(return_value=payload)
    async with AsyncSession(info={"public_reads": cache, "public_revision": ""}) as session:
        for index in range(MAX_PROJECTIONS + 2):
            assert await read_once(session, str(index), build) == payload
        assert not cache.entries
        assert len(cache.locks) == MAX_PROJECTIONS
        assert cache.remaining == 1024
