"""
State-ownership rule (called out explicitly per Section 5 of the spec):

    Only the Orchestrator ever calls a UnderstudyStore method.
    Every sub-agent (Dialogue, RAG/Context, Reflection) is a stateless function
    of (input, retrieved context) -> output. They return data; they never
    persist it themselves.

Concretely: ReflectionAgent.compute_updates(...) returns SkillGraphUpdate
objects. It is the Orchestrator that then calls store.apply_skill_update(...).
This keeps exactly one code path responsible for every write, which is what
makes the org-level aggregate trustworthy (no sub-agent can double-write or
leak a raw transcript into the aggregate collection by accident).

Two implementations:
  - LocalDevStore  (storage/local_dev_store.py): JSON files on disk. No GCP
    calls. Used to develop/verify agent *logic* offline, incl. in this sandbox.
  - FirestoreStore (storage/firestore_store.py): real google-cloud-firestore
    calls against the schema in Section 6. This is the production path; it
    requires GOOGLE_CLOUD_PROJECT + credentials and has not been exercised
    from this sandbox (no network path to firestore.googleapis.com here).
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from storage.schema import (
    AggregateConfusion,
    DocDebtReport,
    Session,
    SkillGraphUpdate,
    SkillNode,
)


class UnderstudyStore(ABC):
    # ---- personal layer ----
    @abstractmethod
    def get_skill_graph(self, user_id: str) -> dict[str, SkillNode]:
        ...

    @abstractmethod
    def get_weak_nodes(self, user_id: str, threshold: float = 0.5, limit: int = 5) -> list[SkillNode]:
        """Used to open a returning session by revisiting weak nodes first."""
        ...

    @abstractmethod
    def save_session(self, session: Session) -> None:
        ...

    @abstractmethod
    def get_sessions(self, user_id: str) -> list[Session]:
        """Return all persisted sessions for this user, newest first."""
        ...

    @abstractmethod
    def apply_skill_update(self, update: SkillGraphUpdate) -> SkillNode:
        """Writes the personal skillGraph node. Returns the resulting node."""
        ...

    # ---- org layer (privacy-safe: concept-ID counts only, never transcripts) ----
    @abstractmethod
    def record_aggregate_event(self, concept_id: str, was_low_confidence: bool) -> AggregateConfusion:
        ...

    @abstractmethod
    def get_aggregate_confusion(self, concept_id: str) -> AggregateConfusion | None:
        ...

    @abstractmethod
    def generate_doc_debt_report(self, org_id: str, min_exposures: int = 2) -> DocDebtReport:
        ...
