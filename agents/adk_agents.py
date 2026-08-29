"""
Real google-adk wiring for the Socratic Dialogue Agent — this is what
satisfies the hackathon's "at least one Google agent framework (ADK)"
requirement; agents/dialogue_agent.py's hand-rolled LLMClient version does
NOT count toward that, since it calls google-genai directly and never
touches google.adk.

Construction of the ADK objects below (LlmAgent + FunctionTool + InMemoryRunner)
has been verified in this sandbox against the real, installed google-adk==2.7.1
API (pydantic field introspection — see build notes). Actually calling
runner.run_async(...) requires a live Gemini call, which needs network access
to generativelanguage.googleapis.com that this sandbox's egress allowlist does
not include. That call path is therefore written but NOT yet exercised — run
scripts/adk_smoketest.py (Day 2) with a real GEMINI_API_KEY outside this
sandbox to confirm it before the demo.
"""
from __future__ import annotations

import os

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.adk.tools import FunctionTool

from agents.rag_tool import RagContextAgent
from agents.dialogue_agent import SYSTEM_PROMPT_TEMPLATE

_RAG_SINGLETON: RagContextAgent | None = None


def retrieve_grounded_context(concept_id: str) -> dict:
    """ADK FunctionTool: the model calls this itself to fetch grounding before
    answering, rather than us pre-stuffing context into the prompt — this is
    the more idiomatic ADK pattern (tool-use) vs. the plain-Python version in
    agents/dialogue_agent.py, which pre-retrieves and injects context directly.
    Kept both because the plain version is what's actually been run end-to-end
    in this sandbox (see run_day1_smoketest.py); this is the ADK-framework
    version for compliance + for real deployment.
    """
    if _RAG_SINGLETON is None:
        raise RuntimeError("call set_rag_agent(...) once at startup before using this tool")
    grounded = _RAG_SINGLETON.retrieve_for_concept(concept_id)
    return {
        "concept_id": grounded.concept_id,
        "context": grounded.as_prompt_block(),
        "cited_chunk_ids": grounded.cited_chunk_ids(),
    }


def set_rag_agent(rag_agent: RagContextAgent) -> None:
    global _RAG_SINGLETON
    _RAG_SINGLETON = rag_agent


def build_socratic_adk_agent(org_name: str = "Acme Corp", model: str | None = None) -> LlmAgent:
    """Builds the real ADK agent object. Requires GEMINI_API_KEY to actually
    run (via runner.run_async), but can be constructed/validated without one."""
    chosen_model = model or os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    retrieve_tool = FunctionTool(func=retrieve_grounded_context)




    instruction = SYSTEM_PROMPT_TEMPLATE.format(
        org_name=org_name,
        user_name="{user_name}",  # filled per-session via session state, not baked in here
        current_topic="{current_topic}",
        concept_id="{concept_id}",
        context_block="Call retrieve_grounded_context(concept_id) to fetch this before answering.",
    )

    return LlmAgent(
        name="socratic_dialogue_agent",
        model=chosen_model,
        description="Onboards new hires by asking first, then closing exactly the gap that exists.",
        instruction=instruction,
        tools=[retrieve_tool],
    )



def build_runner(agent: LlmAgent) -> InMemoryRunner:
    return InMemoryRunner(agent=agent, app_name="understudy")
