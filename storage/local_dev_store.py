"""
LocalDevStore — a JSON-file implementation of UnderstudyStore.

THIS IS NOT FIRESTORE. It exists so agent orchestration logic (skill-graph
updates, weak-node ranking, aggregate counting, doc-debt scoring) can be
developed and verified without any GCP network access — which is exactly
this sandbox's situation. Swap UNDERSTUDY_BACKEND=gcp (see storage/factory.py)
to use storage/firestore_store.py against a real project instead; the two
implement the identical UnderstudyStore interface so nothing else changes.
"""
from __future__ import annotations

import json
from pathlib import Path

from storage.base import UnderstudyStore
from storage.schema import (
    AggregateConfusion,
    DocDebtEntry,
    DocDebtReport,
    Session,
    SkillGraphUpdate,
    SkillNode,
)


class LocalDevStore(UnderstudyStore):
    def __init__(self, root: str | Path = "./_local_data"):
        self.root = Path(root)
        (self.root / "users").mkdir(parents=True, exist_ok=True)
        (self.root / "org").mkdir(parents=True, exist_ok=True)

    # ---------- internal file helpers ----------
    def _user_dir(self, user_id: str) -> Path:
        d = self.root / "users" / user_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _skill_graph_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "skill_graph.json"

    def _sessions_path(self, user_id: str) -> Path:
        return self._user_dir(user_id) / "sessions.json"

    def _aggregate_path(self) -> Path:
        return self.root / "org" / "aggregate_confusion.json"

    def _read_json(self, path: Path, default):
        if not path.exists():
            return default
        return json.loads(path.read_text())

    def _write_json(self, path: Path, data) -> None:
        path.write_text(json.dumps(data, indent=2, default=str))

    # ---------- personal layer ----------
    def get_skill_graph(self, user_id: str) -> dict[str, SkillNode]:
        raw = self._read_json(self._skill_graph_path(user_id), {})
        return {cid: SkillNode(**node) for cid, node in raw.items()}

    def get_weak_nodes(self, user_id: str, threshold: float = 0.5, limit: int = 5) -> list[SkillNode]:
        graph = self.get_skill_graph(user_id)
        weak = [n for n in graph.values() if n.confidence < threshold]
        weak.sort(key=lambda n: n.confidence)
        return weak[:limit]

    def save_session(self, session: Session) -> None:
        sessions = self._read_json(self._sessions_path(session.user_id), [])
        sessions.append(json.loads(session.model_dump_json()))
        self._write_json(self._sessions_path(session.user_id), sessions)

    def get_sessions(self, user_id: str) -> list[Session]:
        raw = self._read_json(self._sessions_path(user_id), [])
        sessions = [Session(**s) for s in raw]
        sessions.sort(key=lambda s: s.started_at, reverse=True)
        return sessions

    def apply_skill_update(self, update: SkillGraphUpdate) -> SkillNode:
        graph_raw = self._read_json(self._skill_graph_path(update.user_id), {})
        existing = graph_raw.get(update.concept_id)
        node = SkillNode(**existing) if existing else SkillNode(concept_id=update.concept_id)
        node.confidence = update.new_confidence
        node.times_revisited += 1
        from datetime import datetime, timezone
        node.last_touched = datetime.now(timezone.utc)
        graph_raw[update.concept_id] = json.loads(node.model_dump_json())
        self._write_json(self._skill_graph_path(update.user_id), graph_raw)
        return node

    # ---------- org layer ----------
    def record_aggregate_event(self, concept_id: str, was_low_confidence: bool) -> AggregateConfusion:
        agg_raw = self._read_json(self._aggregate_path(), {})
        existing = agg_raw.get(concept_id)
        agg = AggregateConfusion(**existing) if existing else AggregateConfusion(concept_id=concept_id)
        agg.total_exposures += 1
        if was_low_confidence:
            agg.low_confidence_count += 1
        from datetime import datetime, timezone
        agg.last_updated = datetime.now(timezone.utc)
        agg_raw[concept_id] = json.loads(agg.model_dump_json())
        self._write_json(self._aggregate_path(), agg_raw)
        return agg

    def get_aggregate_confusion(self, concept_id: str) -> AggregateConfusion | None:
        agg_raw = self._read_json(self._aggregate_path(), {})
        existing = agg_raw.get(concept_id)
        return AggregateConfusion(**existing) if existing else None

    def generate_doc_debt_report(self, org_id: str, min_exposures: int = 2) -> DocDebtReport:
        agg_raw = self._read_json(self._aggregate_path(), {})
        entries = []
        for cid, raw in agg_raw.items():
            agg = AggregateConfusion(**raw)
            if agg.total_exposures < min_exposures:
                continue
            score = agg.low_confidence_count / agg.total_exposures
            entries.append(DocDebtEntry(concept_id=cid, score=round(score, 3)))
        entries.sort(key=lambda e: e.score, reverse=True)
        return DocDebtReport(top_confused_concepts=entries)
