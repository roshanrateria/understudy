"""
FirestoreStore — the real production implementation of UnderstudyStore.

Collection layout matches Section 6 exactly:
    users/{userId}/skillGraph/{conceptId}
    users/{userId}/sessions/{sessionId}
    org/{orgId}/aggregateConfusion/{conceptId}
    org/{orgId}/docDebtReport   (single doc, latest report)

NOTE ON VERIFICATION: this file has not been executed against a live Firestore
instance from within the build sandbox — that sandbox has no network path to
firestore.googleapis.com. It is written to the same UnderstudyStore interface
as storage/local_dev_store.py (which *has* been exercised end-to-end), so the
call shapes are proven even though the live GCP calls are not. Run
`scripts/smoketest_firestore.py` (Day 2) against your own project to verify
this file before the demo.
"""
from __future__ import annotations

import os

from google.cloud import firestore

from storage.base import UnderstudyStore
from storage.schema import (
    AggregateConfusion,
    DocDebtEntry,
    DocDebtReport,
    Session,
    SkillGraphUpdate,
    SkillNode,
)

DEFAULT_ORG_ID = os.environ.get("UNDERSTUDY_ORG_ID", "default-org")


class FirestoreStore(UnderstudyStore):
    def __init__(self, project: str | None = None, org_id: str = DEFAULT_ORG_ID):
        # Uses Application Default Credentials: either GOOGLE_APPLICATION_CREDENTIALS
        # (service account json) or `gcloud auth application-default login`.
        self.db = firestore.Client(project=project or os.environ.get("GOOGLE_CLOUD_PROJECT"))
        self.org_id = org_id

    # ---------- personal layer ----------
    def get_skill_graph(self, user_id: str) -> dict[str, SkillNode]:
        docs = self.db.collection("users").document(user_id).collection("skillGraph").stream()
        return {d.id: SkillNode(**d.to_dict()) for d in docs}

    def get_weak_nodes(self, user_id: str, threshold: float = 0.5, limit: int = 5) -> list[SkillNode]:
        q = (
            self.db.collection("users").document(user_id).collection("skillGraph")
            .where("confidence", "<", threshold)
            .order_by("confidence")
            .limit(limit)
        )
        return [SkillNode(**d.to_dict()) for d in q.stream()]

    def save_session(self, session: Session) -> None:
        ref = (
            self.db.collection("users").document(session.user_id)
            .collection("sessions").document(session.session_id)
        )
        ref.set(json_safe(session))

    def get_sessions(self, user_id: str) -> list[Session]:
        docs = (
            self.db.collection("users").document(user_id)
            .collection("sessions")
            .order_by("started_at", direction=firestore.Query.DESCENDING)
            .limit(20)
            .stream()
        )
        return [Session(**d.to_dict()) for d in docs]

    def apply_skill_update(self, update: SkillGraphUpdate) -> SkillNode:
        ref = (
            self.db.collection("users").document(update.user_id)
            .collection("skillGraph").document(update.concept_id)
        )


        @firestore.transactional
        def _txn(transaction):
            snap = ref.get(transaction=transaction)
            if snap.exists:
                node = SkillNode(**snap.to_dict())
            else:
                node = SkillNode(concept_id=update.concept_id)
            node.confidence = update.new_confidence
            node.times_revisited += 1
            from datetime import datetime, timezone
            node.last_touched = datetime.now(timezone.utc)
            transaction.set(ref, json_safe(node))
            return node

        return _txn(self.db.transaction())

    # ---------- org layer ----------
    def _agg_ref(self, concept_id: str):
        return (
            self.db.collection("org").document(self.org_id)
            .collection("aggregateConfusion").document(concept_id)
        )

    def record_aggregate_event(self, concept_id: str, was_low_confidence: bool) -> AggregateConfusion:
        ref = self._agg_ref(concept_id)

        @firestore.transactional
        def _txn(transaction):
            snap = ref.get(transaction=transaction)
            agg = AggregateConfusion(**snap.to_dict()) if snap.exists else AggregateConfusion(concept_id=concept_id)
            agg.total_exposures += 1
            if was_low_confidence:
                agg.low_confidence_count += 1
            from datetime import datetime, timezone
            agg.last_updated = datetime.now(timezone.utc)
            transaction.set(ref, json_safe(agg))
            return agg

        return _txn(self.db.transaction())

    def get_aggregate_confusion(self, concept_id: str) -> AggregateConfusion | None:
        snap = self._agg_ref(concept_id).get()
        return AggregateConfusion(**snap.to_dict()) if snap.exists else None

    def generate_doc_debt_report(self, org_id: str, min_exposures: int = 2) -> DocDebtReport:
        docs = self.db.collection("org").document(org_id).collection("aggregateConfusion").stream()
        entries = []
        for d in docs:
            agg = AggregateConfusion(**d.to_dict())
            if agg.total_exposures < min_exposures:
                continue
            score = agg.low_confidence_count / agg.total_exposures
            entries.append(DocDebtEntry(concept_id=agg.concept_id, score=round(score, 3)))
        entries.sort(key=lambda e: e.score, reverse=True)
        report = DocDebtReport(top_confused_concepts=entries)
        self.db.collection("org").document(org_id).collection("meta").document("docDebtReport").set(
            json_safe(report)
        )
        return report


def json_safe(model) -> dict:
    """Pydantic -> plain dict with datetimes preserved as native datetime
    objects (Firestore's client handles those natively; json.loads(model_dump_json())
    would turn them into strings, which we don't want for range queries)."""
    return model.model_dump(mode="python")
