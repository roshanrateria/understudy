"""
Data model — mirrors Section 6 of the master build prompt exactly:

users/{userId}
  skillGraph/{conceptId}: { confidence, lastTouched, timesRevisited, sourceRefs }
  sessions/{sessionId}:   { transcript, startedAt, endedAt, topicsCovered }

org/{orgId}
  aggregateConfusion/{conceptId}: { lowConfidenceCount, totalExposures, lastUpdated }
  docDebtReport: { generatedAt, topConfusedConcepts }

These Pydantic models are the single source of truth for both storage backends
(FirestoreStore and LocalDevStore) so the two can never silently drift apart.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SkillNode(BaseModel):
    concept_id: str  # stable slug, e.g. "auth.jwt-refresh-flow"
    confidence: float = Field(ge=0.0, le=1.0, default=0.3)
    last_touched: datetime = Field(default_factory=_now)
    times_revisited: int = 0
    source_refs: list[str] = Field(default_factory=list)  # chunk_ids


class TurnRecord(BaseModel):
    """One ask -> answer -> gap -> explain -> recheck exchange."""
    concept_id: str
    user_utterance: str
    agent_question: str
    agent_explanation: str | None = None
    confidence_delta: Literal[-1, 0, 1]
    cited_chunk_ids: list[str] = Field(default_factory=list)


class Session(BaseModel):
    session_id: str
    user_id: str
    started_at: datetime = Field(default_factory=_now)
    ended_at: datetime | None = None
    topics_covered: list[str] = Field(default_factory=list)
    transcript: list[TurnRecord] = Field(default_factory=list)


class AggregateConfusion(BaseModel):
    concept_id: str
    low_confidence_count: int = 0
    total_exposures: int = 0
    last_updated: datetime = Field(default_factory=_now)


class DocDebtEntry(BaseModel):
    concept_id: str
    score: float  # low_confidence_count / totalExposures, ties broken by volume
    suggested_doc_section: str | None = None


class DocDebtReport(BaseModel):
    generated_at: datetime = Field(default_factory=_now)
    top_confused_concepts: list[DocDebtEntry] = Field(default_factory=list)


class SkillGraphUpdate(BaseModel):
    """
    Output of the Reflection Agent for a single concept touched in a session.
    This is a *pure computation result* — it does not write anything itself.
    Only the Orchestrator turns this into a storage write (see storage/base.py).
    """
    user_id: str
    concept_id: str
    confidence_delta: Literal[-1, 0, 1]
    new_confidence: float
    was_low_confidence: bool  # feeds the anonymized org-level aggregate
