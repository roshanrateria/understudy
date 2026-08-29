"""
RAG / Context Agent.

Per Section 5: "retrieves the relevant doc/code chunks for the current topic
from the vector index; hands grounded context to the Dialogue Agent (cite what
it retrieved — do not let the Dialogue Agent free-hallucinate about the
codebase)."

This is intentionally a stateless function, not a chatty LLM agent — retrieval
doesn't need a model call, and giving it one would just add latency and a
second place hallucination could sneak in. It IS wrapped as an ADK FunctionTool
(see agents/adk_agents.py) so it composes into an ADK agent graph, but the
logic underneath is plain, testable Python.
"""
from __future__ import annotations

from dataclasses import dataclass

from retrieval.vector_index import Chunk, LocalTfidfIndex


@dataclass
class GroundedContext:
    concept_id: str
    chunks: list[Chunk]

    def as_prompt_block(self, max_chars: int = 900) -> str:
        text = "\n---\n".join(f"[{c.chunk_id} | {c.source_path}] {c.text}" for c in self.chunks)
        return text[:max_chars]

    def cited_chunk_ids(self) -> list[str]:
        return [c.chunk_id for c in self.chunks]


class RagContextAgent:
    def __init__(self, index: LocalTfidfIndex):
        self._index = index

    def retrieve_for_concept(self, concept_id: str, k: int = 3) -> GroundedContext:
        """Preferred path: pull chunks already tagged with this exact concept_id
        (established at ingestion time), falling back to a semantic query over
        the concept's own slug if that concept somehow has no direct chunks."""
        chunks = self._index.query_by_concept(concept_id)
        if not chunks:
            query_text = concept_id.split(".", 1)[-1].replace("-", " ")
            chunks = [c for c, _score in self._index.query(query_text, k=k)]
        return GroundedContext(concept_id=concept_id, chunks=chunks[:k])

    def retrieve_for_query(self, query: str, k: int = 3) -> list[tuple[Chunk, float]]:
        """Used when the Dialogue Agent needs to find which concept a user's
        free-text question is even about, before a concept_id exists yet."""
        return self._index.query(query, k=k)
