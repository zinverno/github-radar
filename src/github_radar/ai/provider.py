"""Provider abstraction for the AI synthesis layer.

A provider is a thin async adapter that turns a system/user prompt pair into a
Pydantic-validated structured result. Exactly one bounded repair attempt and
bounded retries (429 / 5xx / network only) live in the adapter; the service
layer never loops.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel

from github_radar.ai.errors import AIRequestLimitError

logger = logging.getLogger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


@dataclass
class AttemptUsage:
    """An unreported count remains unknown, even on a failed attempt."""

    input_tokens: int | None = None
    output_tokens: int | None = None


class RunBudget:
    """Tracks the per-run HTTP allowance and reported usage, including failures.

    ``total`` of ``None`` means unlimited (tests); a finite total is exhausted
    once all units are consumed, after which every further call raises
    :class:`AIRequestLimitError`.
    """

    def __init__(self, total: int | None) -> None:
        if total is not None and total < 0:
            raise ValueError("run budget must not be negative")
        self.attempts: list[AttemptUsage] = []
        self.total = total
        self.remaining: int | None = total

    def check_available(self) -> None:
        if self.remaining == 0:
            raise AIRequestLimitError(
                f"AI HTTP attempt allowance for this run is exhausted (limit {self.total})"
            )

    def consume(self) -> AttemptUsage:
        """Charge immediately before a send, even when no response arrives."""
        self.check_available()
        if self.remaining is not None:
            self.remaining -= 1
        attempt = AttemptUsage()
        self.attempts.append(attempt)
        return attempt


@dataclass(frozen=True)
class ProviderResult[SchemaT]:
    """A successful structured provider response.

    ``input_tokens``/``output_tokens`` are ``None`` when the provider did not
    report usage — the caller shows "unavailable" and never fabricates a value.
    """

    content: SchemaT
    input_tokens: int | None
    output_tokens: int | None
    model: str
    http_attempts: int | None = None
    usage_complete: bool | None = None


@runtime_checkable
class AIProvider(Protocol):
    """Async, OpenAI-compatible provider contract."""

    @property
    def name(self) -> str:
        """Stable provider identifier stored on artifacts (e.g. ``openai``)."""
        ...

    @property
    def model(self) -> str:
        """Model identifier stored on artifacts and used in the cache key."""
        ...

    async def generate_structured(
        self,
        schema: type[SchemaT],
        *,
        system_prompt: str,
        user_prompt: str,
        budget: RunBudget,
    ) -> ProviderResult[SchemaT]:
        """Return a validated ``schema`` instance, or raise an ``AIError``."""
        ...

    async def close(self) -> None:
        """Release any transport resources."""
        ...


__all__ = ["AIProvider", "AttemptUsage", "ProviderResult", "RunBudget"]