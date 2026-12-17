"""Health, dataset status and the SPA landing-pad overview (explore)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from github_radar.analytics.topics import TopicAggregate
from github_radar.analytics.trends import rank_repositories
from github_radar.api.dataset import (
    TrackedRepository,
    collect_repositories,
    developer_dataset_and_reports,
    ecosystem_graph,
    freshness,
    topic_aggregates,
)
from github_radar.api.dataset import (
    trend_for as repository_trend_for,
)
from github_radar.api.deps import get_session, get_settings, reference_now
from github_radar.api.pagination import MAX_LIMIT
from github_radar.api.readiness import database_ready
from github_radar.api.reads import read_once
from github_radar.api.routes.catalog import configured
from github_radar.api.serializers import (
    graph_counts,
    iso,
    serialize_developer_bridge,
    serialize_emerging,
    serialize_topic_aggregate,
    serialize_trend,
)
from github_radar.api.window import parse_window_days
from github_radar.config import Settings
from github_radar.graph.bridges import developer_bridges
from github_radar.graph.metrics import NodeCentrality
from github_radar.graph.model import EcosystemGraph
from github_radar.graph.relationships import strongest_intersection
from github_radar.graph.reports import build_ecosystem_report
from github_radar.storage import repositories as storage
from github_radar.util import stale_days, utcnow

router = APIRouter()


@router.get("/health", summary="Liveness probe")
async def health() -> dict[str, str]:
    """Trivial liveness probe (no database access)."""
    return {"status": "ok"}


@router.get("/ready", summary="Database and schema readiness")
async def ready(request: Request) -> JSONResponse:
    available = await database_ready(
        request.app.state.session_factory,
        public=request.app.state.settings.deployment_mode == "public",
    )
    return JSONResponse({"status": "ready" if available else "not_ready"},
                        status_code=200 if available else 503,
                        headers={"Cache-Control": "no-store"})


@router.get("/capabilities", summary="Deployment capabilities without secrets")
async def capabilities(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    return {"mode": settings.deployment_mode, **({"catalog": "r14"} if configured() else {})}


def _ai_configured(settings: Settings) -> tuple[bool, str | None]:
    try:
        base_url = settings.require_ai_config()[0]
    except Exception:
        return False, None
    from urllib.parse import urlparse

    host = urlparse(base_url).hostname
    return True, host


@router.get("/status", summary="Dataset and configuration status")
async def status(
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    """How much history is stored, the reference instant, and what is enabled."""
    from github_radar.ai.cache import SqlArtifactStore

    stats = await storage.compute_stats(session)
    ai_configured, ai_host = _ai_configured(settings)
    public = settings.deployment_mode == "public"
    artifact_stats = {} if public else await SqlArtifactStore(session).stats()
    return {
        "reference_time": (await storage.newest_observation_at(session) or utcnow()).isoformat(),
        "freshness": await freshness(session),
        "dataset": {
            "repositories": stats.repositories,
            "developers": stats.developers,
            "topics": stats.topics,
            "snapshots": stats.snapshots,
            "oldest_snapshot_at": (
                stats.oldest_snapshot_at.isoformat() if stats.oldest_snapshot_at else None
            ),
            "newest_snapshot_at": (
                stats.newest_snapshot_at.isoformat() if stats.newest_snapshot_at else None
            ),
        },
        "ai": {
            "configured": ai_configured,
            "base_url_host": ai_host,
            "model": None if public else settings.ai_model or None,
            "per_run_request_cap": settings.ai_max_requests_per_run,
            "max_output_tokens": settings.ai_max_output_tokens,
            "max_evidence_chars": settings.ai_max_evidence_chars,
            "cached_artifacts": sum(artifact_stats.values()),
            "cached_by_type": dict(artifact_stats),
        },
    }


def _topic_hub(
    graph: EcosystemGraph, hubs: tuple[NodeCentrality, ...]
) -> dict[str, object] | None:
    """Keep the graph report's order. Only shared tags support an intersection."""
    if not hubs or not hubs[0].degree:
        return None
    hub = hubs[0]
    pair = strongest_intersection(graph, hub.node_id)
    intersection = None
    if pair:
        names = sorted(
            graph.repository_nodes[i].full_name for i in pair.repository_overlap.intersection
        )
        intersection = {
            "topic": pair.topic,
            "shared_repositories": len(names),
            "examples": names[:3],
        }
    return {
        "topic": hub.label,
        "degree": hub.degree,
        "repositories": len(graph.repositories_for_topic(hub.node_id)),
        "intersection": intersection,
    }


def _recent_push(
    tracked: list[TrackedRepository], reference: datetime, window_days: int
) -> dict[str, object] | None:
    """Use only pushes recorded in the latest snapshot, never a wall-clock guess."""
    start = reference - timedelta(days=window_days)
    known = 0
    recent = []
    for item in tracked:
        metrics = item.report.metrics
        pushed, captured = metrics.latest_pushed_at, metrics.latest_captured_at
        if pushed is None or captured is None or not pushed <= captured <= reference:
            continue
        known += 1
        if start <= pushed:
            recent.append((pushed, item.full_name, captured))
    if not recent:
        return None
    pushed, name, captured = max(recent)
    return {
        "full_name": name,
        "pushed_at": iso(pushed),
        "captured_at": iso(captured),
        "start": iso(start),
        "end": iso(reference),
        "known": known,
        "in_window": len(recent),
    }


@router.get(
    "/explore",
    summary="Dashboard overview: trending, topics, emerging, ecosystem, bridges",
)
async def explore(
    session: Annotated[AsyncSession, Depends(get_session)],
    window: Annotated[str, Query(pattern=r"^(1|7|30)d?$")] = "7d",
    limit: Annotated[int, Query(ge=1)] = 10,
) -> dict[str, object]:
    """One call the dashboard makes on load: the top signals in each dimension."""
    if limit > MAX_LIMIT:
        limit = MAX_LIMIT
    window_days = parse_window_days(window)
    reference = await reference_now(session)

    tracked = await collect_repositories(session)
    ranked = rank_repositories([item.report for item in tracked])
    by_full_name = {item.full_name: item for item in tracked}
    repo_rows = [
        {
            "full_name": row.full_name,
            "stars": row.stars,
            "score": row.score,
            "stars_growth_pct": row.stars_growth_pct,
            "forks_growth_pct": row.forks_growth_pct,
            "recency": row.recency,
            "confidence": row.confidence,
            "stale_days": stale_days(
                by_full_name[row.full_name].report.metrics.latest_captured_at
            ),
            **(
                {
                    "trend": serialize_trend(
                        repository_trend_for(by_full_name[row.full_name].report, reference)
                    )
                }
                if row.full_name in by_full_name
                else {}
            ),
        }
        for row in ranked[:limit]
    ]

    async def build_topics() -> list[TopicAggregate]:
        return topic_aggregates(tracked)

    aggregates = await read_once(session, "topic_aggregates", build_topics)
    topic_rows = [
        serialize_topic_aggregate(aggregate) for aggregate in aggregates[:limit]
    ]

    _dataset, reports = await developer_dataset_and_reports(
        session, window_days=window_days
    )
    emerging = [
        report
        for report in reports
        if report.emerging.label == "EMERGING"
    ]
    emerging_rows = [
        {
            "login": report.login,
            "name": report.name,
            "followers": report.followers,
            "associated_repositories": report.associations,
            "emerging": serialize_emerging(report.emerging),
        }
        for report in sorted(
            emerging, key=lambda r: r.emerging.score, reverse=True
        )[:limit]
    ]

    graph = await ecosystem_graph(session, reference)

    async def overview() -> tuple[dict[str, object] | None, dict[str, int]]:
        report = build_ecosystem_report(
            graph, reference_now=reference, window_days=window_days,
            centrality_limit=5, bridge_limit=5,
        )
        return _topic_hub(graph, report.top_topic_centrality), report.edge_counts

    hub, edges = await read_once(session, f"overview-{window_days}", overview)
    bridge_rows = [
        serialize_developer_bridge(bridge)
        for bridge in developer_bridges(
            graph,
            reference_now=reference,
            window_days=window_days,
            limit=limit,
        )
    ]

    return {
        "reference_time": reference.isoformat(),
        "freshness": await freshness(session),
        "window_days": window_days,
        "tracked_repositories": len(tracked),
        "repositories_with_momentum": len(ranked),
        "topic_hub": hub,
        "recent_push": _recent_push(tracked, reference, window_days),
        "repositories": repo_rows,
        "topics": topic_rows,
        "developers": {
            "tracked": len(reports),
            "emerging_count": len(emerging),
            "emerging": emerging_rows,
        },
        "ecosystem": {
            **graph_counts(graph),
            "edges": edges,
        },
        "bridges": bridge_rows,
    }


__all__ = ["router"]
