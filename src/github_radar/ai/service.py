"""Synthesis orchestration: evidence → cache lookup → model call → persist.

The service enforces the Phase 5 guarantees:

* **cache-first** — a stored artifact whose cache key (evidence fingerprint,
  prompt version, model, ...) still matches is served without a model call;
  ``force`` skips the lookup;
* **bounded spend** — each model HTTP attempt consumes one unit of a per-run
  :class:`RunBudget`; when exhausted the run stops with ``AIRequestLimitError``;
* **fail-safe persistence** — only a *validated* artifact is ever stored; a
  provider failure, a validation failure or a repair failure leaves the store
  untouched and raises so the CLI can say exactly what went wrong.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from github_radar.ai.cache import ArtifactStore
from github_radar.ai.errors import AIResponseValidationError
from github_radar.ai.models import (
    AIArtifact,
    ArtifactKey,
    ArtifactType,
    ConfidenceLevel,
    EntityType,
    EvidenceBundle,
    LLMSummary,
)
from github_radar.ai.prompts import (
    PROMPT_VERSIONS,
    RenderedPrompt,
    build_system_prompt,
    render_prompt,
)
from github_radar.ai.provider import AIProvider, ProviderResult, RunBudget
from github_radar.ai.safety import evidence_ids_in_text
from github_radar.storage.ai_artifacts import serialize_evidence

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SynthesisRequest:
    """Everything needed to produce and persist one artifact."""

    entity_type: EntityType
    entity_key: str
    artifact_type: ArtifactType
    window_days: int
    bundle: EvidenceBundle
    confidence: ConfidenceLevel
    provider: AIProvider
    store: ArtifactStore
    budget: RunBudget
    generated_at: datetime
    force: bool = False
    max_evidence_chars: int = 12_000

    @cached_property
    def prompt(self) -> RenderedPrompt:
        return render_prompt(
            self.bundle, self.artifact_type, max_evidence_chars=self.max_evidence_chars
        )

    def cache_key(self) -> ArtifactKey:
        """The store identity of this artifact (data-sensitive)."""
        version = PROMPT_VERSIONS.get(self.artifact_type)
        if version is None:
            raise ValueError(f"No prompt version registered for {self.artifact_type}")
        return ArtifactKey(
            entity_type=self.entity_type,
            entity_key=self.entity_key,
            artifact_type=self.artifact_type,
            window_days=self.window_days,
            source_fingerprint=self.prompt.evidence.fingerprint,
            prompt_version=version,
            model=self.provider.model,
            provider=self.provider.name,
        )


@dataclass(frozen=True)
class SynthesisResult:
    """The produced (or replayed) artifact plus how it was obtained."""

    artifact: AIArtifact
    cache_hit: bool


async def synthesize(request: SynthesisRequest) -> SynthesisResult:
    """Produce (or replay) the artifact described by ``request``."""
    key = request.cache_key()
    if not request.force:
        stored = await request.store.get(key)
        if stored is not None:
            _validate_references(stored.artifact, request.prompt.evidence)
            logger.debug(
                "AI cache hit for %s %s", request.entity_type, request.entity_key
            )
            return SynthesisResult(stored.artifact, cache_hit=True)

    result = await request.provider.generate_structured(
        LLMSummary,
        system_prompt=build_system_prompt(),
        user_prompt=request.prompt.text,
        budget=request.budget,
    )
    _validate_references(result.content, request.prompt.evidence)
    artifact = _artifact_from(request, key, result)
    await request.store.save(key, artifact, serialize_evidence(request.prompt.evidence))
    logger.info(
        "AI synthesis stored for %s %s (prompt %s, model %s)",
        request.entity_type,
        request.entity_key,
        key.prompt_version,
        key.model,
    )
    return SynthesisResult(artifact, cache_hit=False)


def _validate_references(summary: LLMSummary | AIArtifact, evidence: EvidenceBundle) -> None:
    """Check ID membership only. A valid citation cannot prove a prose claim."""
    allowed = evidence.item_ids
    for point in summary.key_points:
        cited = set(point.evidence_ids)
        if not cited <= allowed or not cited.issuperset(evidence_ids_in_text(point.text)):
            raise AIResponseValidationError("Key point has an unsupported evidence reference.")
    for text in (summary.headline, summary.summary, *summary.unknowns):
        if not allowed.issuperset(evidence_ids_in_text(text)):
            raise AIResponseValidationError("Unsupported inline evidence reference.")


def _artifact_from(
    request: SynthesisRequest,
    key: ArtifactKey,
    result: ProviderResult[LLMSummary],
) -> AIArtifact:
    summary = result.content
    return AIArtifact(
        entity_type=request.entity_type,
        entity_key=request.entity_key,
        artifact_type=request.artifact_type,
        window_days=request.window_days,
        prompt_version=key.prompt_version,
        provider=key.provider,
        model=key.model,
        generated_at=request.generated_at,
        source_fingerprint=key.source_fingerprint,
        headline=summary.headline,
        summary=summary.summary,
        key_points=summary.key_points,
        unknowns=summary.unknowns,
        confidence=request.confidence,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        http_attempts=result.http_attempts,
        usage_complete=result.usage_complete,
    )


__all__ = [
    "RunBudget",
    "SynthesisRequest",
    "SynthesisResult",
    "synthesize",
]