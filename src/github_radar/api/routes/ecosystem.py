"""Ecosystem graph report, and raw node/edge projections for visualization."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from github_radar.api.dataset import ecosystem_graph
from github_radar.api.deps import get_session, reference_now
from github_radar.api.pagination import parse_pagination
from github_radar.api.reads import read_once
from github_radar.api.serializers import (
    serialize_ecosystem_report,
    serialize_graph_edges,
    serialize_graph_nodes,
)
from github_radar.api.window import parse_window_days
from github_radar.graph.metrics import (
    developer_centrality,
    repository_centrality,
    topic_centrality,
)
from github_radar.graph.model import EcosystemGraph, GraphEdge, GraphNode
from github_radar.graph.reports import build_ecosystem_report

router = APIRouter()
GRAPH_PAGE_SIZE = 1000


def _versioned(session: AsyncSession, page: dict[str, object]) -> dict[str, object]:
    revision = session.info.get("public_revision")
    return {**page, "revision": revision} if revision else page


def _centrality_scores(
    graph: EcosystemGraph,
) -> dict[tuple[str, int], tuple[int, float]]:
    """``(node_type, node_id) → (degree, weighted_degree)`` for every node."""
    scores: dict[tuple[str, int], tuple[int, float]] = {}
    for series in (
        developer_centrality(graph),
        repository_centrality(graph),
        topic_centrality(graph),
    ):
        for row in series:
            scores[(row.node_type, row.node_id)] = (row.degree, row.weighted_degree)
    return scores


@router.get("/ecosystem", summary="Aggregate ecosystem graph report")
async def ecosystem_report(
    session: Annotated[AsyncSession, Depends(get_session)],
    window: Annotated[str, Query(pattern=r"^(1|7|30)d?$")] = "7d",
    centrality_limit: Annotated[int, Query(ge=1)] = 8,
    bridge_limit: Annotated[int, Query(ge=1)] = 5,
) -> dict[str, object]:
    """Sizes, edge counts, connected components, hubs and top bridges."""
    window_days = parse_window_days(window)

    async def build() -> dict[str, object]:
        reference = await reference_now(session)
        graph = await ecosystem_graph(session, reference)
        report = build_ecosystem_report(
            graph,
            reference_now=reference,
            window_days=window_days,
            centrality_limit=centrality_limit,
            bridge_limit=bridge_limit,
        )
        return serialize_ecosystem_report(report)

    if centrality_limit == 8 and bridge_limit == 5:
        report = await read_once(session, f"ecosystem-{window_days}", build)
    else:
        report = await build()
    return _versioned(session, report)


@router.get("/ecosystem/nodes", summary="Project the graph nodes (paged)")
async def ecosystem_nodes(
    session: Annotated[AsyncSession, Depends(get_session)],
    node_type: Annotated[
        str | None, Query(pattern=r"^(DEVELOPER|REPOSITORY|TOPIC)$")
    ] = None,
    limit: Annotated[int | None, Query()] = None,
    offset: Annotated[int | None, Query()] = None,
) -> dict[str, object]:
    """Every graph node with its type, label and centrality, paginated.

    Filtered nodes are ordered by the deterministic centrality scores
    (weighted degree descending, then degree, then label), so a view can
    prioritise the most-connected nodes without extra computation.
    """
    parsed_limit, parsed_offset = parse_pagination(limit, offset, maximum=GRAPH_PAGE_SIZE)

    async def build() -> tuple[list[GraphNode], dict[tuple[str, int], tuple[int, float]]]:
        graph = await ecosystem_graph(session, await reference_now(session))
        return graph.nodes(), _centrality_scores(graph)

    nodes, scores = await read_once(session, "graph_nodes", build)
    if node_type is None:
        return _versioned(session, serialize_graph_nodes(
            nodes, limit=parsed_limit, offset=parsed_offset, scores=scores,
        ))

    grouped = _filtered_nodes(nodes, node_type, scores=scores)
    total = len(grouped)
    selected = grouped[parsed_offset : parsed_offset + parsed_limit]
    return {
        "items": [
            {
                "node_type": node_type,
                "node_id": node_id,
                "label": label,
                "degree": degree,
                "weighted_degree": weighted_degree,
            }
            for node_type, node_id, label, degree, weighted_degree in selected
        ],
        "limit": parsed_limit,
        "offset": parsed_offset,
        "total": total,
        "returned": len(selected),
        "truncated": parsed_offset + len(selected) < total,
        "node_type": node_type,
    }


def _filtered_nodes(
    nodes: list[GraphNode], node_type: str, *, scores: dict[tuple[str, int], tuple[int, float]]
) -> list[tuple[str, int, str, int, float]]:
    rows: list[tuple[str, int, str, int, float]] = []
    for node in nodes:
        if node.node_type == node_type:
            degree, weighted_degree = scores.get(
                (node.node_type, node.node_id), (0, 0.0)
            )
            rows.append((node.node_type, node.node_id, node.label, degree, weighted_degree))
    rows.sort(key=lambda row: (-row[4], -row[3], row[2].lower()))
    return rows


@router.get("/ecosystem/edges", summary="Project the graph edges (paged)")
async def ecosystem_edges(
    session: Annotated[AsyncSession, Depends(get_session)],
    edge_type: Annotated[
        str | None, Query(pattern=r"^(owns|contributes_to|tagged_with)$")
    ] = None,
    limit: Annotated[int | None, Query()] = None,
    offset: Annotated[int | None, Query()] = None,
) -> dict[str, object]:
    """Every graph edge, paginated; contribution edges carry their counts."""
    parsed_limit, parsed_offset = parse_pagination(limit, offset, maximum=GRAPH_PAGE_SIZE)

    async def build() -> list[GraphEdge]:
        graph = await ecosystem_graph(session, await reference_now(session))
        return graph.edges()

    edges = await read_once(session, "graph_edges", build)
    _EDGE_TYPE_TOKENS = {
        "owns": "OWNS",
        "contributes_to": "CONTRIBUTES_TO",
        "tagged_with": "TAGGED_WITH",
    }

    if edge_type is None:
        return _versioned(session, serialize_graph_edges(
            edges, limit=parsed_limit, offset=parsed_offset,
        ))

    wanted = _EDGE_TYPE_TOKENS[edge_type]
    filtered = [edge for edge in edges if edge.edge_type == wanted]
    total = len(filtered)
    selected = filtered[parsed_offset : parsed_offset + parsed_limit]
    rows = [
        {
            "edge_type": edge_type,
            "source": list(edge.source),
            "target": list(edge.target),
        }
        for edge in selected
    ]
    return {
        "items": rows,
        "limit": parsed_limit,
        "offset": parsed_offset,
        "total": total,
        "returned": len(selected),
        "truncated": parsed_offset + len(selected) < total,
        "edge_type": edge_type,
    }


__all__ = ["router"]