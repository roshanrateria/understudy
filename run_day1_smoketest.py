"""
Day 1 milestone (Section 8): "Get one hardcoded end-to-end turn working
(no UI yet)." This script goes further and proves the Section 7 demo's
actual flywheel moment: two different users independently hitting the same
weak concept, and the org-level aggregate counter incrementing as a result —
because that's the single riskiest piece of logic in the whole project and
worth finding problems with on Day 1, not Day 4.

Uses: real ingested PyJWT corpus + real TF-IDF retrieval + real LocalDevStore
(JSON files) + StubDialogueLLM (explicitly NOT Gemini — see llm/gemini_client.py
for why). Run with UNDERSTUDY_LLM=gemini and a real GEMINI_API_KEY once you're
outside this sandbox to swap in real model calls; nothing else in this script
would need to change.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from agents.dialogue_agent import SocraticDialogueAgent
from agents.reflection_agent import ReflectionAgent
from agents.rag_tool import RagContextAgent
from llm.gemini_client import get_llm_client
from orchestrator import Orchestrator
from retrieval.vector_index import LocalTfidfIndex
from storage.local_dev_store import LocalDevStore

REPO_ROOT = Path(__file__).resolve().parent
DEMO_DATA_DIR = REPO_ROOT / "_smoketest_data"
CONCEPT_ID = "usage.expiration-time-claim-exp"  # the exact concept from Section 7's script


def run():
    # clean slate so this is repeatable
    if DEMO_DATA_DIR.exists():
        shutil.rmtree(DEMO_DATA_DIR)

    index = LocalTfidfIndex.load(REPO_ROOT / "_index")
    store = LocalDevStore(root=DEMO_DATA_DIR)
    orchestrator = Orchestrator(
        store=store,
        rag_agent=RagContextAgent(index),
        dialogue_agent=SocraticDialogueAgent(llm=get_llm_client(), org_name="Acme Corp"),
        reflection_agent=ReflectionAgent(),
    )

    print("=" * 70)
    print("SESSION 1 — Alex")
    print("=" * 70)
    alex_session = orchestrator.start_session(user_id="alex")
    orchestrator.run_topic(
        session=alex_session,
        user_name="Alex",
        concept_id=CONCEPT_ID,
        user_utterances=[
            None,  # opening turn: agent must ask first, per Rule 1
            "I think the token just... stops working eventually? Not sure what triggers it.",
        ],
    )
    for turn in alex_session.transcript:
        print(f"\n[{turn.concept_id}] delta={turn.confidence_delta}")
        print(turn.agent_question)
    alex_result = orchestrator.end_session(alex_session)
    print(f"\n-> Alex's skill node after session: {alex_result['skill_updates']}")

    agg_after_alex = store.get_aggregate_confusion(CONCEPT_ID)
    print(f"-> Org aggregate after Alex: {agg_after_alex}")

    print()
    print("=" * 70)
    print("SESSION 2 — Bailey (different person, same weak concept)")
    print("=" * 70)
    bailey_session = orchestrator.start_session(user_id="bailey")
    orchestrator.run_topic(
        session=bailey_session,
        user_name="Bailey",
        concept_id=CONCEPT_ID,
        user_utterances=[
            None,
            "Honestly I assumed expired tokens just get silently ignored, no error.",
        ],
    )
    bailey_result = orchestrator.end_session(bailey_session)
    print(f"-> Bailey's skill node after session: {bailey_result['skill_updates']}")

    agg_after_bailey = store.get_aggregate_confusion(CONCEPT_ID)
    print(f"-> Org aggregate after Bailey: {agg_after_bailey}")

    print()
    print("=" * 70)
    print("DOC DEBT REPORT (this is the UI panel from Section 7, step 5)")
    print("=" * 70)
    report = store.generate_doc_debt_report(org_id="default-org", min_exposures=2)
    for entry in report.top_confused_concepts:
        print(f"  {entry.concept_id}  score={entry.score}")

    # ---- assertions: this is the actual pass/fail bar for Day 1 ----
    assert agg_after_alex is not None and agg_after_alex.total_exposures == 1
    assert agg_after_bailey is not None and agg_after_bailey.total_exposures == 2
    # Regression guard for the was_low_confidence bug found during this build:
    # both Alex and Bailey needed a correction on this concept, so the org
    # aggregate must show 2 low-confidence exposures out of 2 — not 0, which
    # is what a "final confidence" definition would have wrongly produced.
    assert agg_after_bailey.low_confidence_count == 2, (
        f"Expected 2 low-confidence exposures, got {agg_after_bailey.low_confidence_count} — "
        "was_low_confidence is likely using post-explanation confidence again instead of "
        "in-session friction."
    )
    assert any(e.concept_id == CONCEPT_ID for e in report.top_confused_concepts), (
        "Flywheel concept did not surface in the doc-debt report"
    )
    assert report.top_confused_concepts[0].score == 1.0, "Doc-debt score should reflect 2/2 struggled"
    print("\nALL DAY 1 ASSERTIONS PASSED.")


if __name__ == "__main__":
    run()
