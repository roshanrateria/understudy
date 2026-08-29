"""
Reflection / Aggregation Agent.

Per Section 5: "runs after each session; updates the user's skill-graph nodes
from the transcript (confidence up/down, last-touched timestamp); writes an
anonymized concept-ID event to the org-level aggregate collection."

Per the state-ownership rule in storage/base.py, "writes" here means this
agent COMPUTES the update as data (SkillGraphUpdate) — it never calls the
store itself. The Orchestrator is the only thing that calls
store.apply_skill_update(...) / store.record_aggregate_event(...). This is
what keeps the org-level aggregate trustworthy: there is exactly one code
path that can turn a session into a persisted number, and it's auditable in
one place (orchestrator.py), not scattered across four agents.
"""
from __future__ import annotations

from storage.schema import SkillGraphUpdate, SkillNode, TurnRecord

LEARNING_RATE = 0.2  # how much one turn's delta moves the confidence score


class ReflectionAgent:
    def compute_updates(
        self,
        user_id: str,
        transcript: list[TurnRecord],
        current_graph: dict[str, SkillNode],
    ) -> list[SkillGraphUpdate]:
        """One update per concept touched in this session, folding multiple
        turns on the same concept into a single net update (so a user who
        flails then recovers on one concept doesn't get double-counted in the
        org aggregate).

        IMPORTANT (found and fixed during Day 1 testing): `was_low_confidence`
        must reflect whether the concept caused friction DURING the session —
        not the user's confidence AFTER the Dialogue Agent's explanation.
        Per the Section 10 prompt contract, a nonzero confidence_delta on any
        non-opening turn can only be emitted after Rule 3 fires ("identify the
        smallest specific misconception or gap") — so a delta of +1 already
        means a real gap existed and had to be explained, and -1 means the
        user got more confused. Either way, that IS the low-confidence moment
        the org aggregate exists to catch. Using final confidence instead was
        backwards: it made every session where Understudy successfully taught
        the user look like the docs were fine — which silently defeats the
        entire Documentation Debt feature, since a working Dialogue Agent
        would erase the very signal it's supposed to produce.
        """
        net_delta_by_concept: dict[str, int] = {}
        friction_by_concept: dict[str, bool] = {}
        interaction_by_concept: dict[str, bool] = {}

        for turn in transcript:
            net_delta_by_concept[turn.concept_id] = (
                net_delta_by_concept.get(turn.concept_id, 0) + turn.confidence_delta
            )
            if turn.confidence_delta != 0:
                friction_by_concept[turn.concept_id] = True
            if turn.user_utterance and turn.user_utterance.strip():
                interaction_by_concept[turn.concept_id] = True
                friction_by_concept[turn.concept_id] = True

        updates: list[SkillGraphUpdate] = []
        for concept_id, net_delta in net_delta_by_concept.items():
            existing = current_graph.get(concept_id)
            starting_confidence = existing.confidence if existing else 0.3
            had_interaction = interaction_by_concept.get(concept_id, False)

            if had_interaction and net_delta == 0:
                # User completed an active Socratic dialogue turn and received explanation
                effective_delta = 1
                new_confidence = _clamp(max(starting_confidence + 0.35, 0.65))
            elif net_delta > 0:
                effective_delta = 1
                new_confidence = _clamp(starting_confidence + max(net_delta, 1) * 0.35)
            elif net_delta < 0:
                effective_delta = -1
                new_confidence = _clamp(starting_confidence - 0.15)
            else:
                effective_delta = 0
                new_confidence = starting_confidence

            updates.append(
                SkillGraphUpdate(
                    user_id=user_id,
                    concept_id=concept_id,
                    confidence_delta=_sign(effective_delta),
                    new_confidence=round(new_confidence, 2),
                    was_low_confidence=friction_by_concept.get(concept_id, False),
                )
            )
        return updates



def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _sign(x: int) -> int:
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
