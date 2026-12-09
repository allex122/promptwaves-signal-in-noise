"""LLM adapter interface (stub).

The working pipeline in app/pipeline.py is deterministic and rules-based.
When LLM access is available (Claude via FableAI), an LLM-backed agent can
implement the same interface and return the same JSON schemas from
agents/prompts.md — the pipeline functions accept an optional `agent`
argument for that swap. Until then, `LLMAdapter.available()` is False and
the deterministic agents are used.

Note: FableAI POST is blocked from this shell (egress), so no live LLM call
is attempted here; the adapter is a clean seam, not a half-working call.
"""
from __future__ import annotations


class LLMAdapter:
    """Minimal interface an LLM-backed agent must satisfy."""

    name = "llm"

    def available(self) -> bool:
        return False

    def complete(self, system_prompt: str, user_payload: dict) -> dict:
        raise RuntimeError(
            "LLM adapter not available in this environment "
            "(FableAI POST blocked from shells); deterministic agents in "
            "app/pipeline.py are the working implementation."
        )


class DeterministicAdapter(LLMAdapter):
    """Marker: the rules-based agents in app/pipeline.py."""

    name = "deterministic"


def get_adapter() -> LLMAdapter:
    """Return the LLM adapter if available, else the deterministic one."""
    llm = LLMAdapter()
    return llm if llm.available() else DeterministicAdapter()
