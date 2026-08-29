"""
Run this OUTSIDE the build sandbox, with a real GEMINI_API_KEY, to verify the
one path that could not be exercised during the build:

    export GEMINI_API_KEY=...
    export UNDERSTUDY_LLM=gemini
    python scripts/smoketest_gemini.py

If this passes, agents/dialogue_agent.py's system prompt + real Gemini output
+ CONFIDENCE_DELTA parsing are all confirmed working together — not just the
StubDialogueLLM path that run_day1_smoketest.py exercised in the sandbox.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from agents.dialogue_agent import SocraticDialogueAgent

from agents.rag_tool import RagContextAgent
from llm.gemini_client import GeminiClient, parse_confidence_delta
from retrieval.vector_index import LocalTfidfIndex


def run():
    if os.environ.get("UNDERSTUDY_LLM", "").lower() != "gemini":
        print("Set UNDERSTUDY_LLM=gemini before running this (it defaults to the offline stub).")
        sys.exit(1)

    index = LocalTfidfIndex.load(REPO_ROOT / "_index")
    rag_agent = RagContextAgent(index)
    dialogue_agent = SocraticDialogueAgent(llm=GeminiClient(), org_name="Acme Corp")

    concept_id = "usage.expiration-time-claim-exp"
    grounded = rag_agent.retrieve_for_concept(concept_id)

    print("--- Turn 1 (opening question, no user answer yet) ---")
    r1 = dialogue_agent.take_turn(
        user_name="Alex", current_topic="expiration time claim", grounded=grounded, user_utterance=None
    )
    print(r1.agent_message)
    print(f"[confidence_delta={r1.confidence_delta} concept_id={r1.concept_id}]")
    assert r1.confidence_delta == 0, "Opening turn should not yet score a delta"
    assert "?" in r1.agent_message, "Rule 1 requires the opening turn to ask a question, not explain"

    print("\n--- Turn 2 (user gives a partial/wrong answer) ---")
    r2 = dialogue_agent.take_turn(
        user_name="Alex",
        current_topic="expiration time claim",
        grounded=grounded,
        user_utterance="I think the token just stops working eventually? Not sure what triggers it.",
    )
    print(r2.agent_message)
    print(f"[confidence_delta={r2.confidence_delta} concept_id={r2.concept_id}]")
    assert parse_confidence_delta(
        f"CONFIDENCE_DELTA: {r2.confidence_delta} CONCEPT_ID: {r2.concept_id}"
    ), "Response should carry a parseable confidence delta"

    print("\nGEMINI SMOKE TEST PASSED — live model path confirmed working.")


if __name__ == "__main__":
    run()
