"""Read one immutable projection per request. No worker, provider or private DB imports."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query

from github_radar.api.errors import APIError
from github_radar.local_search import MODEL
from github_radar.local_search import scores as local_scores

router = APIRouter()
Group = Literal["all", "a", "b", "both"]
Classification = Literal[
    "", "ai", "non-ai", "unknown", "disputed", "pending", "failed", "unavailable"
]
Record = dict[str, Any]


def configured() -> bool:
    return bool(os.environ.get("RADAR_CATALOG_POINTER"))


@lru_cache(maxsize=1)
def _load(path: Path, version: str, checksum: str) -> Record:
    raw = (path / (version + ".json")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError("projection checksum mismatch")
    data: Record = json.loads(raw)
    if data["version"] != version:
        raise ValueError("wrong generation")
    # Older projections store all missing cards as pending. Match the report's
    # failure bucket in filters, exports, neighborhoods and individual cards.
    for row in data["records"]:
        if row.get("role") == "pending" and row.get("analysisStatus") in (
            "invalid",
            "http-error",
            "rate-limit",
            "uncertain",
        ):
            row["role"] = "failed"
        detail = data.get("details", {}).get(str(row["id"]), {})
        row["_terms"] = "\n".join(
            text.casefold()
            for text in (
                row["name"],
                detail.get("product"),
                row.get("basis", {}).get("purpose", {}).get("quote"),
                *row.get("technologies", []),
                *row.get("descriptions", []),
                *row.get("directions", []),
                *(label for task in row["tasks"] for label in data["titles"].get(task, ())),
            )
            if text
        )
    data["lookup"] = {r["id"]: r for r in data["records"]}
    if "textIds" in data:
        ids = data["textIds"]
        bound = hashlib.sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest()
        if bound != data["summary"]["textIds"] or ids != sorted(set(ids)):
            raise ValueError("unbound query index")
    for group, page in data["pages"].items():
        add_examples(page, [r for r in data["records"] if member(r, group)])
    return data


def add_examples(page: Record, rows: list[Record]) -> None:
    for field, key in (("pairs", "examples"), ("automaticPairs", "automaticExamples")):
        if field not in page:
            continue
        wanted = {k for k, _ in page[field][:8]}
        page[key] = {}
        for r in rows:
            if not wanted:
                break
            for pair in wanted.intersection(r[field]):
                page[key][pair] = r["name"]
                wanted.remove(pair)


def current(rev: str | None = None) -> Record:
    if not configured():
        raise APIError(404, "unavailable", "No published catalog.")
    pointer = Path(os.environ["RADAR_CATALOG_POINTER"])
    try:
        manifest = json.loads(pointer.read_bytes())
        version = manifest["version"]
        if not re.fullmatch("[a-f0-9]{64}", version):
            raise ValueError()
        if rev and rev != version:
            raise APIError(409, "changed", "Catalog changed. Reload the overview.")
        data = _load(pointer.parent, version, manifest["sha256"])
        if data["summary"]["preview"] is not (pointer.name == "preview.json"):
            raise ValueError()
        # Revocations also cover warm caches and rollbacks to older projections.
        revoked = json.loads((pointer.parent / "revoked.json").read_bytes())
        if guard := os.environ.get("RADAR_CATALOG_WITHDRAWALS"):
            updates = json.loads(Path(guard).read_bytes())
            if not isinstance(updates, list):
                raise ValueError()
            revoked = revoked + updates
        if (
            not isinstance(revoked, list)
            or any(type(i) is not int or i <= 0 for i in revoked)
            or not data["lookup"].keys().isdisjoint(revoked)
        ):
            raise ValueError()
        return data
    except (OSError, ValueError, TypeError, KeyError):
        raise APIError(503, "unavailable", "Catalog unavailable.") from None


def member(r: Record, group: Group, classification: Classification = "") -> bool:
    if classification and classification != r.get("classification"):
        return False
    return group == "all" or bool((r["a"] and r["b"]) if group == "both" else r[group])


def card(data: Record, row: Record, *, detail: bool = False) -> Record:
    r = {
        k: row[k]
        for k in ("id", "name", "stars", "language", "a", "b", "status", "role", "intro", "area")
    }
    for k in (
        "descriptions",
        "classification",
        "classificationSource",
        "binaryReview",
        "technologies",
        "analysisStatus",
        "analyzed",
        "reasonCode",
        "partialRead",
        "reviewed",
        "technical",
        "suggested",
        "roleOrigin",
        "automaticFields",
        "verifiedFields",
        "disputedFields",
    ):
        if k in row:
            r[k] = row[k]
    r["tasks"] = list(row["tasks"])
    r["indexed"] = bool(row.get("vector"))
    if detail:
        fields = data["details"][str(row["id"])]
        for k in (
            "taskQuotes",
            "basis",
            "directions",
            "relations",
            "feature",
            "interactions",
            "toolClaims",
            "decisionVersion",
        ):
            if k in row:
                r[k] = row[k]
        r.update(
            {
                k: fields[k]
                for k in (
                    "commit",
                    "path",
                    "blob",
                    "readmeLanguage",
                    "observed",
                    "created",
                    "evidence",
                    "product",
                    "tech",
                    "lines",
                    "reason",
                )
                if k in fields
            },
            tasks=row["tasks"],
            tags=row["tags"],
            tools=row["tools"],
        )
    return r


@router.get("/catalog")
def overview(group: Group = "all", classification: Classification = "") -> Record:
    data = current()
    page = data["pages"][group]
    if classification:
        rows = [r for r in data["records"] if member(r, group, classification)]
        page = dict(
            positions=page["positions"],
            areas=Counter(k for r in rows for k in (r["tasks"] or [r["area"]])).most_common(),
            pairs=Counter(p for r in rows for p in r["pairs"]).most_common(24),
            automaticPairs=Counter(
                p for r in rows for p in r.get("automaticPairs", [])
            ).most_common(24),
            filtered=len(rows),
        )
        add_examples(page, rows)
    return dict(
        revision=data["version"],
        textSearch=bool(
            os.getenv("RADAR_LOCAL_SEARCH") and data["summary"].get("textModel") == MODEL
        ),
        titles=data["titles"],
        summary={k: v for k, v in data["summary"].items() if k not in ("statistics", "gaps")},
        **page,
    )


@router.get("/catalog/report")
def report(rev: str, export: bool = False) -> Record:
    data = current(rev)
    response: Record = dict(revision=rev, summary=data["summary"])
    if export:
        response["members"] = [
            {
                k: x[k]
                for k in (
                    "id",
                    "a",
                    "b",
                    "stars",
                    "language",
                    "status",
                    "role",
                    "classification",
                    "classificationSource",
                    "binaryReview",
                    "technologies",
                    "tagAI",
                    "tools",
                    "vector",
                    "analysisStatus",
                    "technical",
                    "verifiedFields",
                    "roleOrigin",
                    "automaticFields",
                    "disputedFields",
                    "analysisSource",
                    "partialRead",
                    "reviewed",
                    "analyzed",
                    "reasonCode",
                    "source",
                )
                if k in x
            }
            for x in data["records"]
        ]
    return response


@router.get("/catalog/ids")
def ids() -> Record:
    data = current()
    return dict(
        revision=data["version"], members=[[r["id"], r["a"], r["b"]] for r in data["records"]]
    )


def semantic_scores(
    data: Record, query: str, lines: dict[int, int] | None = None
) -> dict[int, float]:
    try:
        if data["summary"]["textModel"] != MODEL:
            raise ValueError()
        folder = Path(os.environ["RADAR_LOCAL_SEARCH"])
        ids = data["textIds"]
        index = data["summary"]["textIndex"]
        parts = data["summary"].get("passages")
        if not parts:
            return local_scores(folder, index, ids, query)
        from github_radar import passages

        if parts["model"] != passages.VERSION:
            raise ValueError("wrong passage model")
        intro = local_scores(folder, index, ids, query, minimum=-2)
        best = passages.rank(folder, parts["digest"], ids, query)
        result = {}
        for i, (score, line) in best.items():
            combined = (score + intro[i]) / 2
            if combined >= 0.30:
                result[i] = combined
                if lines is not None:
                    lines[i] = line
        return result
    except (OSError, ImportError, ValueError, RuntimeError, KeyError):
        raise APIError(503, "unavailable", "Local text index unavailable.") from None


@router.get("/catalog/projects")
def projects(
    rev: str,
    group: Group = "all",
    q: str = Query("", max_length=100),
    area: str = Query("", max_length=64),
    cluster: int | None = None,
    topic: str = Query("", max_length=80),
    offset: int = Query(0, ge=0),
    language: str = Query("", max_length=64),
    ceiling: int = Query(2147483647, ge=0),
    similarTo: int | None = None,
    indexed: bool = False,
    semantic: bool = False,
    origin: Literal["", "automatic", "checked", "disputed"] = "",
    role: Literal[
        "",
        "primary",
        "auxiliary",
        "ai-only",
        "other",
        "unknown",
        "disputed",
        "pending",
        "failed",
        "unavailable",
    ] = "",
    classification: Classification = "",
    technology: Annotated[str, Query(max_length=100)] = "",
    support: Literal["", "claude", "codex", "both"] = "",
) -> Record:
    data = current(rev)
    needle = q.strip().casefold()
    tech = technology.strip().casefold()
    tools = ("claude", "codex") if support == "both" else (support,)
    seed = None
    scores: dict[int, float] = {}
    semantic = semantic and bool(q.strip())
    if semantic and similarTo is not None:
        raise APIError(422, "different", "Choose a text query or a seed project.")
    lines: dict[int, int] = {}
    if semantic:
        scores = semantic_scores(data, q.strip(), lines)
    elif similarTo is not None:
        seed = data["lookup"].get(similarTo)
        if not seed or not member(seed, group):
            raise APIError(404, "not_found", "Unknown project in slice.")
        scores = {i: s for i, s in seed["similar"] if i != similarTo}
    found = [
        r
        for r in data["records"]
        if member(r, group, classification)
        and (not role or r["role"] == role)
        and (not tech or any(t.casefold() == tech for t in r.get("technologies", ())))
        and (not support or all(r["tools"].get(k) == "support" for k in tools))
        and (not origin or r.get("roleOrigin") == origin)
        and (not indexed or r.get("vector"))
        and (not (semantic or seed) or r["id"] in scores)
        and r["stars"] <= ceiling
        and (not area or area in r["tasks"] or area == r["area"])
        and (not topic or topic in r["tags"])
        and (not language or language == r["language"])
        and (semantic or not needle or needle in r["_terms"])
    ]
    found.sort(key=lambda r: (-scores[r["id"]] if semantic or seed else -r["stars"], r["id"]))
    grouped = Counter(r["cluster"] for r in found if r["cluster"])
    if cluster is not None:
        found = [r for r in found if r["cluster"] == cluster]

    def item(r: Record) -> Record:
        result = card(data, r)
        i = r["id"]
        if semantic or seed:
            result["score"] = round(scores[i], 4)
        if i in lines and r["status"] == "author":
            detail = data["details"][str(i)]
            result.update(matchLine=lines[i], commit=detail["commit"], path=detail["path"])
        return result

    return dict(
        revision=rev,
        total=len(found),
        clusters=[[i, data["lookup"][i]["name"], n] for i, n in grouped.most_common(8) if n > 1],
        seed=card(data, seed) if seed else None,
        semantic=semantic,
        items=[item(r) for r in found[offset : offset + 20]],
        groups=Counter(t for r in found for t in r["tasks"] if t != area).most_common(10),
    )


@router.get("/catalog/project")
def project(
    rev: str,
    id: int,
    group: Group = "all",
    different: bool = False,
    rare: bool = False,
    layer: Literal["text", "tags"] = "text",
    classification: Classification = "",
) -> Record:
    data = current(rev)
    row = data["lookup"].get(id)
    if not row or not member(row, group, classification):
        raise APIError(404, "not_found", "Unknown project in slice.")

    def matches(other: Record) -> bool:
        return bool(
            member(other, group, classification)
            and (
                not different
                or (row["language"] and other["language"] and other["language"] != row["language"])
            )
            and (not rare or other["stars"] < 1000)
        )

    if layer == "tags":
        tags = set(row["tags"])
        scores = sorted(
            [
                (r["id"], len(tags.intersection(r["tags"])) / len(tags.union(r["tags"])))
                for r in data["records"]
                if r["id"] != id and matches(r) and tags.intersection(r["tags"])
            ],
            key=lambda v: (-v[1], v[0]),
        )
    else:
        scores = [(i, s) for i, s in row["similar"] if matches(data["lookup"][i])]
    return dict(
        revision=rev,
        focus=card(data, row, detail=True),
        items=[
            dict(**card(data, data["lookup"][i], detail=True), score=round(s, 4))
            for i, s in scores[:12]
        ],
    )


@router.get("/catalog/intersections")
def intersections(
    rev: str,
    left: str = Query(max_length=64),
    right: str = Query(max_length=64),
    group: Group = "all",
    offset: int = Query(0, ge=0),
    inferred: bool = False,
    automatic: bool = False,
    classification: Classification = "",
) -> Record:
    data = current(rev)
    found = []
    if left == right:
        raise APIError(422, "different", "Choose two distinct tasks or projects.")
    hypothetical = left.isdecimal() and right.isdecimal()
    if automatic and (inferred or hypothetical):
        raise APIError(422, "different", "Choose a single evidence level.")
    comparisons: dict[int, list[float]] = {}
    floor = data["summary"].get("intersectionFloor", 0.2)
    if hypothetical:
        if int(left) == int(right):
            raise APIError(422, "different", "Choose two distinct projects.")
        seeds = [data["lookup"].get(int(k)) for k in (left, right)]
        if any(not s or not member(s, group) for s in seeds):
            raise APIError(404, "not_found", "Unknown project.")
        a, b = [dict(s["similar"]) for s in seeds if s]
        for i in a.keys() & b.keys():
            score = min(a[i], b[i])
            if score >= floor and member(data["lookup"][i], group, classification):
                comparisons[i] = [a[i], b[i]]
                found.append((score, i))
    else:
        pair = "/".join(sorted((left, right)))
        if inferred:
            if any(k not in data["titles"] or k == "unclassified" for k in (left, right)):
                raise APIError(422, "invalid", "Choose two known tasks.")
            a, b = [semantic_scores(data, " / ".join(data["titles"][k])) for k in (left, right)]
            floor = 0.35
        for r in data["records"]:
            if not member(r, group, classification):
                continue
            model_pairs = r.get("automaticPairs", [])
            if inferred:
                i = r["id"]
                sides = [a.get(i, 0.0), b.get(i, 0.0)]
                if pair not in r["pairs"] and pair not in model_pairs and min(sides) >= floor:
                    comparisons[i] = sides
                    found.append((min(sides), i))
            elif pair in (model_pairs if automatic else r["pairs"]):
                # Rank explicit witnesses by the later line, never by one strong side.
                direct = int(pair in r.get("interactions", {}))
                found.append((direct + 1 / (1 + max(r["tasks"][left], r["tasks"][right])), r["id"]))
    found.sort(key=lambda x: (-x[0], x[1]))
    return dict(
        revision=rev,
        total=len(found),
        hypothetical=hypothetical or inferred,
        automatic=automatic,
        floor=floor if hypothetical or inferred else None,
        items=[
            dict(**card(data, data["lookup"][i], detail=True), score=s, sides=comparisons.get(i))
            for s, i in found[offset : offset + 12]
        ],
    )
