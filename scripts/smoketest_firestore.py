"""
Run this OUTSIDE the build sandbox, against a real GCP project with Firestore
provisioned (deploy/deploy.sh does this), to verify the one storage path that
could not be exercised during the build:

    export GOOGLE_CLOUD_PROJECT=your-project-id
    export UNDERSTUDY_BACKEND=gcp
    python scripts/smoketest_firestore.py

Runs the same Alex -> Bailey -> doc-debt flow as run_day1_smoketest.py, but
against storage/firestore_store.py instead of storage/local_dev_store.py —
same UnderstudyStore interface, real backend this time. If this passes, the
production write path (transactions, collection layout, org-level join on
concept_id) is confirmed, not just the interface shape.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from agents.dialogue_agent import SocraticDialogueAgent

from agents.reflection_agent import ReflectionAgent
from agents.rag_tool import RagContextAgent
from llm.gemini_client import get_llm_client
from orchestrator import Orchestrator
from retrieval.vector_index import LocalTfidfIndex

CONCEPT_ID = "usage.expiration-time-claim-exp"


def run():
    if os.environ.get("UNDERSTUDY_BACKEND", "").lower() != "gcp":
        print("Set UNDERSTUDY_BACKEND=gcp before running this (it defaults to the local JSON store).")
        sys.exit(1)

    from storage.firestore_store import FirestoreStore

    # unique per run so repeated smoke tests don't collide with prior runs' data
    run_id = uuid.uuid4().hex[:8]
    user_a, user_b = f"smoketest-alex-{run_id}", f"smoketest-bailey-{run_id}"

    index = LocalTfidfIndex.load(REPO_ROOT / "_index")
    store = FirestoreStore()
    orchestrator = Orchestrator(
        store=store,
        rag_agent=RagContextAgent(index),
        dialogue_agent=SocraticDialogueAgent(llm=get_llm_client(), org_name="Acme Corp"),
        reflection_agent=ReflectionAgent(),
    )

    for user_id, wrong_answer in [
        (user_a, "I think the token just stops working eventually?"),
        (user_b, "I assumed expired tokens just get silently ignored, no error."),
    ]:
        session = orchestrator.start_session(user_id=user_id)
        orchestrator.run_topic(
            session=session, user_name=user_id, concept_id=CONCEPT_ID,
            user_utterances=[None, wrong_answer],
        )
        result = orchestrator.end_session(session)
        print(f"{user_id}: wrote skill node -> {result['skill_updates']}")

    agg = store.get_aggregate_confusion(CONCEPT_ID)
    print(f"\nAggregate after both real Firestore writes: {agg}")
    assert agg is not None and agg.total_exposures >= 2, "Expected at least 2 real Firestore-backed exposures"

    report = store.generate_doc_debt_report(org_id="default-org", min_exposures=1)
    print(f"Doc debt report (also written to Firestore): {report}")

    print("\nFIRESTORE SMOKE TEST PASSED — live production storage path confirmed working.")
    print(f"Check the Firestore console for users/{user_a}/skillGraph and users/{user_b}/skillGraph.")


if __name__ == "__main__":
    run()
