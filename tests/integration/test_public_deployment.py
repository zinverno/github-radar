"""Public connections cannot write; an owner connection fails the private-data readiness check."""

import os

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from github_radar.api.readiness import database_ready
from github_radar.storage.db import make_engine, make_session_factory
from tests.integration.test_bounded_collection import database as database

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="test URL unset"),
]


async def test_public_connection_is_readonly_and_owner_not_ready(database):
    engine = make_engine(os.environ["TEST_DATABASE_URL"], public=True)
    try:
        async with engine.connect() as conn:
            assert await conn.scalar(text("SHOW transaction_read_only")) == "on"
            with pytest.raises(DBAPIError, match="read-only"):
                await conn.execute(text("DELETE FROM repositories"))
        # Fixtures use the table owner: it must not be accepted for public serving.
        assert not await database_ready(make_session_factory(engine), public=True)
    finally:
        await engine.dispose()


async def test_public_cache_tracks_commits_even_without_new_observations(database):
    from github_radar.api.reads import ReadCache
    from github_radar.api.routes.ecosystem import ecosystem_edges, ecosystem_nodes, ecosystem_report
    from github_radar.api.routes.topics import list_topics
    from github_radar.domain import RepositorySnapshot
    from github_radar.storage import repositories
    from github_radar.util import utcnow
    from tests.integration.test_postgres_flow import repo_domain

    cache = ReadCache()
    engine = make_engine(os.environ["TEST_DATABASE_URL"], public=True)
    reader = make_session_factory(engine)
    try:
        async with reader() as empty:
            await cache.attach(empty)
            await ecosystem_report(empty)
            assert not cache.entries

        async with make_session_factory(database)() as writer:
            now = utcnow()
            repo = repo_domain(github_id=9, name="one", stars=0)
            row, _ = await repositories.upsert_repository(writer, repo, now=now)
            await repositories.set_repository_topics(writer, row, ["before"])
            await repositories.insert_snapshot_if_changed(
                writer, row.id, RepositorySnapshot.from_repository(repo, captured_at=now)
            )
            await writer.commit()

            async with reader() as old:
                await cache.attach(old)
                assert await old.scalar(text("SHOW transaction_read_only")) == "on"
                assert await old.scalar(text("SHOW transaction_isolation")) == "repeatable read"
                before = await list_topics(old)
                assert before["items"] == [{"name": "before", "repository_count": 1}]
                assert "topics" in cache.entries
                revision = (await ecosystem_report(old))["revision"]
                assert (await ecosystem_nodes(old))["revision"] == revision
                assert (await ecosystem_edges(old))["revision"] == revision
                await writer.execute(text("UPDATE topics SET name = 'after'"))
                await writer.commit()

                async with reader() as new:
                    await cache.attach(new)
                    assert not cache.entries and cache.revision != revision
                    after = await list_topics(new)
                    assert after["items"] == [{"name": "after", "repository_count": 1}]
                    assert await list_topics(old) == before
                    assert await list_topics(new) == after
                    assert (await ecosystem_nodes(new))["revision"] == cache.revision
            async with reader() as current:
                await writer.execute(text("DELETE FROM repository_topics"))
                await writer.commit()
                await cache.attach(current)
                assert (await ecosystem_edges(current))["total"] == 0
    finally:
        await engine.dispose()
