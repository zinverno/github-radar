"""Synthesis service: cache-first, force, budget, fail-safe persistence."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from github_radar.ai.cache import MemoryArtifactStore
from github_radar.ai.errors import AIRequestLimitError, AIResponseValidationError
from github_radar.ai.models import (
    AIArtifact,
    EvidenceBundle,
    EvidenceItem,
    build_bundle,
)
from github_radar.ai.provider import ProviderResult, SchemaT
from github_radar.ai.service import RunBudget, SynthesisRequest, synthesize

REFERENCE_NOW = datetime(2024, 5, 8, tzinfo=UTC)


def _item(value: int) -> EvidenceItem:
    return EvidenceItem(
        id="",
        kind="measurement",
        source="test",
        payload=f"fact {value}",
        observed_at=REFERENCE_NOW,
    )


def _bundle(stars: int) -> EvidenceBundle:
    return build_bundle(
        entity_type="repository",
        entity_key="acme/widget",
        window_days=7,
        items=[_item(stars)],
    )


class FakeProvider:
    """Minimal protocol-compatible provider recording every call.

    Generic over the requested schema: it re-validates a fixed payload against
    ``schema``, mirroring the production ``AIProvider`` contract. Set
    ``failure`` to simulate a provider error after call recording.
    """

    calls = 0
    name = "fake"
    model = "fake-model"

    def __init__(
        self,
        tokens: tuple[int | None, int | None] = (12, 30),
        failure: Exception | None = None,
    ) -> None:
        self.calls = 0
        self._tokens = tokens
        self._failure = failure
        self.citation = "E1"
        self.summary = "The repository grew within the tracked dataset."

    async def generate_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
        budget: RunBudget,
    ) -> ProviderResult[SchemaT]:
        budget.consume()
        self.calls += 1
        if self._failure is not None:
            raise self._failure
        content = schema.model_validate(
            {
                "headline": "grew",
                "summary": self.summary,
                "key_points": [{"text": "covered by evidence", "evidence_ids": [self.citation]}],
                "unknowns": ["not measured"],
            }
        )
        return ProviderResult(
            content=content,
            input_tokens=self._tokens[0],
            output_tokens=self._tokens[1],
            model=self.model,
        )

    async def close(self) -> None:
        return None


class _RequestBuilder:
    def __init__(self) -> None:
        self.store = MemoryArtifactStore()

    def build(
        self,
        *,
        bundle: EvidenceBundle,
        provider: FakeProvider | None = None,
        budget: int | None = 10,
    ) -> SynthesisRequest:
        return SynthesisRequest(
            entity_type="repository",
            entity_key="acme/widget",
            artifact_type="repository-summary",
            window_days=7,
            bundle=bundle,
            confidence="HIGH",
            provider=provider or FakeProvider(),
            store=self.store,
            budget=RunBudget(total=budget),
            generated_at=REFERENCE_NOW,
            force=False,
        )


async def test_first_run_persists_and_second_run_is_cache_hit() -> None:
    b = _RequestBuilder()
    bundle = _bundle(stars=100)
    provider = FakeProvider()
    req1 = b.build(bundle=bundle, provider=provider)
    req2 = b.build(bundle=bundle, provider=FakeProvider())

    first = await synthesize(req1)
    second = await synthesize(req2)

    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.artifact.source_fingerprint == first.artifact.source_fingerprint
    assert provider.calls == 1  # the model was invoked exactly once
    assert (await b.store.stats()) == {"repository-summary": 1}
    await provider.close()


async def test_force_bypasses_cache() -> None:
    b = _RequestBuilder()
    bundle = _bundle(stars=100)
    first = await synthesize(b.build(bundle=bundle))
    req = b.build(bundle=bundle, provider=FakeProvider())
    forced = await synthesize(
        SynthesisRequest(
            entity_type=req.entity_type,
            entity_key=req.entity_key,
            artifact_type=req.artifact_type,
            window_days=req.window_days,
            bundle=req.bundle,
            confidence=req.confidence,
            provider=req.provider,
            store=req.store,
            budget=req.budget,
            generated_at=req.generated_at,
            force=True,
        )
    )
    assert forced.cache_hit is False
    assert forced.artifact.key_points == first.artifact.key_points
    assert len(b.store._artifacts) == 1


async def test_changed_evidence_changes_key_and_misses_cache() -> None:
    b = _RequestBuilder()
    old = await synthesize(b.build(bundle=_bundle(stars=100)))
    new = await synthesize(b.build(bundle=_bundle(stars=101)))
    assert new.cache_hit is False
    assert new.artifact.source_fingerprint != old.artifact.source_fingerprint
    assert len(b.store._artifacts) == 2


async def test_zero_budget_raises_without_calling_provider() -> None:
    b = _RequestBuilder()
    provider = FakeProvider()
    req = b.build(bundle=_bundle(stars=100), budget=0, provider=provider)
    with pytest.raises(AIRequestLimitError):
        await synthesize(req)
    assert provider.calls == 0
    assert (await b.store.stats()) == {}


async def test_unlimited_budget_never_raises() -> None:
    budget = RunBudget(total=None)
    for _ in range(50):
        budget.consume()
    assert budget.remaining is None


async def test_provider_failure_is_not_persisted_and_raises() -> None:
    b = _RequestBuilder()
    failing = FakeProvider(failure=RuntimeError("provider exploded"))
    req = b.build(bundle=_bundle(stars=100), provider=failing)
    with pytest.raises(RuntimeError):
        await synthesize(req)
    assert (await b.store.stats()) == {}
    assert (await b.store.get(req.cache_key())) is None


async def test_tokens_flow_into_artifact() -> None:
    b = _RequestBuilder()
    result = await synthesize(b.build(bundle=_bundle(stars=100)))
    assert result.artifact.input_tokens == 12
    assert result.artifact.output_tokens == 30


async def test_artifact_round_trips_via_json() -> None:
    b = _RequestBuilder()
    result = await synthesize(b.build(bundle=_bundle(stars=100)))
    restored = AIArtifact.model_validate_json(result.artifact.model_dump_json())
    assert restored == result.artifact


async def test_run_budget_rejects_negative_total() -> None:
    with pytest.raises(ValueError):
        RunBudget(total=-1)


@pytest.mark.parametrize("citation,summary", [("E99", "ok"), ("E1", "See [E99]"), ("E1 ", "ok")])
async def test_bad_reference_cannot_replace_previous_artifact(citation, summary) -> None:
    provider = FakeProvider()
    request = _RequestBuilder().build(bundle=_bundle(100), provider=provider)
    first = await synthesize(request)
    provider.citation, provider.summary = citation, summary
    with pytest.raises(AIResponseValidationError):
        await synthesize(replace(request, force=True))
    again = await synthesize(request)
    assert again.cache_hit and again.artifact == first.artifact
    assert provider.calls == 2 and request.budget.remaining == 8


async def test_truncation_changes_cache_and_persists_only_complete_evidence() -> None:
    provider = FakeProvider()
    bundle = build_bundle(
        entity_type="repository",
        entity_key="acme/widget",
        window_days=7,
        items=[_item(100), _item(200)],
    )
    full = _RequestBuilder().build(bundle=bundle, provider=provider)
    provider.citation = "E2"
    await synthesize(full)
    blocks = full.prompt.text[full.prompt.text.index("[E1]") :]
    short = replace(full, max_evidence_chars=len(blocks) - 1)
    assert full.cache_key() != short.cache_key()
    assert "[E2]" not in short.prompt.text
    with pytest.raises(AIResponseValidationError):
        await synthesize(short)
    assert await full.store.get(short.cache_key()) is None
    provider.citation = "E1"
    result = await synthesize(short)
    saved = await short.store.get(short.cache_key())
    assert saved is not None
    evidence = json.loads(saved.evidence_json)
    assert evidence["fingerprint"] == result.artifact.source_fingerprint
    assert [i["id"] for i in evidence["items"]] == ["E1"]
    assert "fact 200" not in saved.evidence_json
    assert (await synthesize(replace(short, budget=RunBudget(0)))).cache_hit


async def test_no_complete_evidence_never_spends() -> None:
    provider = FakeProvider()
    req = _RequestBuilder().build(bundle=_bundle(100), provider=provider)
    with pytest.raises(AIResponseValidationError):
        await synthesize(replace(req, max_evidence_chars=1))
    assert provider.calls == 0 and req.budget.remaining == 10
    assert (await req.store.stats()) == {}


async def test_real_adapter_spends_shared_budget_even_for_invalid_reference() -> None:
    import httpx

    from github_radar.ai.openai_compatible import OpenAICompatibleProvider

    sent = []
    summary = {
        "headline": "Claim",
        "summary": "Invalid reference",
        "key_points": [{"text": "Claim", "evidence_ids": ["E99"]}],
    }

    def respond(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        content = "broken" if len(sent) == 1 else json.dumps(summary)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3},
            },
        )

    async with OpenAICompatibleProvider(
        base_url="https://mock.invalid",
        api_key="offline",
        model="fixture",
        timeout_seconds=1,
        max_output_tokens=128,
        temperature=0,
        transport=httpx.MockTransport(respond),
    ) as provider:
        req = replace(_RequestBuilder().build(bundle=_bundle(100), budget=2), provider=provider)
        with pytest.raises(AIResponseValidationError, match="unsupported"):
            await synthesize(req)
        with pytest.raises(AIRequestLimitError):
            await synthesize(req)
    assert len(sent) == 2 and req.budget.remaining == 0
    assert [(a.input_tokens, a.output_tokens) for a in req.budget.attempts] == [(10, 3)] * 2
    assert await req.store.stats() == {}


async def test_different_observation_time_cannot_replay_stale_evidence() -> None:
    first = _RequestBuilder().build(bundle=_bundle(100))
    updated = replace(_item(100), observed_at=REFERENCE_NOW.replace(day=9))
    second = replace(first, bundle=replace(first.bundle, items=(replace(updated, id="E1"),)))
    assert first.cache_key() != second.cache_key()
    assert not (await synthesize(first)).cache_hit
    assert not (await synthesize(second)).cache_hit
