"""
Socratic Dialogue Agent.

Implements the exact system prompt template from Section 10 of the spec,
with {org_name}/{user_name}/{current_topic} filled in and the RAG/Context
Agent's retrieved chunks injected as grounding — the dialogue agent is
instructed to never invent details outside that block.

Per Section 5's rule ("never answers before checking the user's current
understanding on that node"), the caller (Orchestrator) is expected to send
the FIRST turn with no prior user utterance, so this agent's first reply is
always a question, never an explanation — the stub LLM enforces this too,
so the rule is checked even without a live Gemini call.
"""
from __future__ import annotations

from dataclasses import dataclass

from agents.rag_tool import GroundedContext
from llm.gemini_client import LLMClient, parse_confidence_delta

SYSTEM_PROMPT_TEMPLATE = """You are Understudy, an onboarding partner for {org_name}. Your job is not to lecture — it is to
find out what {user_name} already understands about {current_topic} and close exactly the gap
that exists, no more.

Rules:
1. Before explaining anything new, ask one short question that reveals the user's current
   mental model of {current_topic}.
2. Compare their answer against the grounded context you were given (never invent details not
   present in the retrieved context).
3. Identify the smallest specific misconception or gap. Explain only that piece, in 2-4
   sentences, citing which doc/code chunk it comes from.
4. Ask one follow-up check question to confirm the gap is closed.
5. Output a structured confidence delta for this concept: -1 (more confused), 0 (unchanged),
   +1 (gap closed) — this is parsed programmatically, so always end with:
   CONFIDENCE_DELTA: <int> CONCEPT_ID: <slug>

Tone: direct, warm, never condescending. Assume the user is capable; you are here to save them
time, not test them.

CONCEPT: {concept_id}
CONTEXT:
{context_block}
"""


@dataclass
class DialogueTurnResult:
    agent_message: str
    confidence_delta: int
    concept_id: str
    cited_chunk_ids: list[str]


class SocraticDialogueAgent:
    def __init__(self, llm: LLMClient, org_name: str = "Acme Corp"):
        self._llm = llm
        self._org_name = org_name

    def take_turn(
        self,
        user_name: str,
        current_topic: str,
        grounded: GroundedContext,
        user_utterance: str | None,
    ) -> DialogueTurnResult:
        system_instruction = SYSTEM_PROMPT_TEMPLATE.format(
            org_name=self._org_name,
            user_name=user_name,
            current_topic=current_topic,
            concept_id=grounded.concept_id,
            context_block=grounded.as_prompt_block(),
        )
        user_message = user_utterance or "(This is the opening turn — I have not answered yet.)"

        res = self._llm.generate_socratic_turn(
            system_instruction=system_instruction,
            user_message=user_message,
            concept_id=grounded.concept_id,
        )

        return DialogueTurnResult(
            agent_message=res.agent_message,
            confidence_delta=res.confidence_delta,
            concept_id=res.concept_id or grounded.concept_id,
            cited_chunk_ids=grounded.cited_chunk_ids(),
        )

