"""
Day 3 web backend. Wraps agents/orchestrator.py behind a small REST API so the
static UI (web/static/) can drive the Section 7 demo flow:
  start -> ask -> user answers -> gap explained -> re-check -> next topic -> end
  -> doc-debt panel updates once a second user hits the same weak concept.

Backend selection (Gemini vs stub, Firestore vs local JSON) is entirely via
env vars — see .env.example — so this file does not change between a laptop
demo run and a real Cloud Run deployment.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from agents.dialogue_agent import SocraticDialogueAgent
from agents.rag_tool import GroundedContext, RagContextAgent
from agents.reflection_agent import ReflectionAgent
from llm.gemini_client import get_llm_client
from orchestrator import Orchestrator
from retrieval.vector_index import LocalTfidfIndex
from storage.factory import get_store

REPO_ROOT = Path(__file__).resolve().parent.parent
ORG_NAME = "Acme Corp"
ORG_ID = "default-org"

# Curated so the 2-3 minute live demo hits a meaningful concept quickly rather
# than whatever the ingestion pipeline happened to chunk first. Every ID here
# was confirmed present in concepts_manifest.json after Day 1 ingestion.
DEMO_TOPIC_QUEUE = [
    "usage.expiration-time-claim-exp",
    "usage.encoding-decoding-tokens-with-rs256-rsa",
    "usage.requiring-presence-of-claims",
    "usage.jwt-id-claim-jti",
]

app = FastAPI(title="Understudy")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)

_index = LocalTfidfIndex.load(REPO_ROOT / "_index")
_store = get_store()
_rag_agent = RagContextAgent(_index)
_orchestrator = Orchestrator(
    store=_store,
    rag_agent=_rag_agent,
    dialogue_agent=SocraticDialogueAgent(llm=get_llm_client(), org_name=ORG_NAME),
    reflection_agent=ReflectionAgent(),
)

# In-memory ACTIVE session state (grounded context objects, topic queue
# position). This is intentionally NOT in UnderstudyStore — only a *finished*
# session is persisted (Orchestrator.end_session). An in-progress session
# living in a Cloud Run instance's memory is fine for a hackathon demo; a
# multi-instance production deployment would move this into Firestore too
# (labeled as a Roadmap item in README, not built — see Section 9's guardrail
# against presenting unbuilt things as done).
_active: dict[str, dict] = {}


class StartRequest(BaseModel):
    user_id: str
    user_name: str


class TurnRequest(BaseModel):
    session_id: str
    user_utterance: str


class SessionIdRequest(BaseModel):
    session_id: str


def _grounded_for(session_id: str) -> GroundedContext:
    state = _active.get(session_id)
    if state is None:
        raise HTTPException(404, "Unknown or already-ended session_id")
    return state["grounded"]


def _pick_next_concept(user_id: str, visited_this_session: list[str]) -> str:
    weak = _store.get_weak_nodes(user_id)
    for node in weak:
        if node.concept_id not in visited_this_session:
            return node.concept_id
    for concept_id in DEMO_TOPIC_QUEUE:
        if concept_id not in visited_this_session:
            return concept_id
    return DEMO_TOPIC_QUEUE[0]  # loop back rather than error out mid-demo


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/session/start")
def start_session(req: StartRequest):
    session = _orchestrator.start_session(user_id=req.user_id)
    concept_id = _pick_next_concept(req.user_id, visited_this_session=[])
    grounded = _rag_agent.retrieve_for_concept(concept_id)

    result = _orchestrator.dialogue_agent.take_turn(
        user_name=req.user_name,
        current_topic=concept_id.replace("-", " ").replace(".", " "),
        grounded=grounded,
        user_utterance=None,
    )
    from storage.schema import TurnRecord

    session.transcript.append(
        TurnRecord(
            concept_id=result.concept_id,
            user_utterance="",
            agent_question=result.agent_message,
            confidence_delta=result.confidence_delta,
            cited_chunk_ids=result.cited_chunk_ids,
        )
    )
    session.topics_covered.append(concept_id)

    _active[session.session_id] = {
        "session": session,
        "user_name": req.user_name,
        "concept_id": concept_id,
        "grounded": grounded,
    }
    return {
        "session_id": session.session_id,
        "concept_id": concept_id,
        "agent_message": result.agent_message,
        "cited_chunk_ids": result.cited_chunk_ids,
    }


@app.post("/api/session/turn")
def take_turn(req: TurnRequest):
    state = _active.get(req.session_id)
    if state is None:
        raise HTTPException(404, "Unknown or already-ended session_id")

    result = _orchestrator.dialogue_agent.take_turn(
        user_name=state["user_name"],
        current_topic=state["concept_id"].replace("-", " ").replace(".", " "),
        grounded=state["grounded"],
        user_utterance=req.user_utterance,
    )
    from storage.schema import TurnRecord

    state["session"].transcript.append(
        TurnRecord(
            concept_id=result.concept_id,
            user_utterance=req.user_utterance,
            agent_question=result.agent_message,
            confidence_delta=result.confidence_delta,
            cited_chunk_ids=result.cited_chunk_ids,
        )
    )

    turns_on_concept = sum(
        1 for t in state["session"].transcript if t.concept_id == state["concept_id"]
    )
    return {
        "agent_message": result.agent_message,
        "confidence_delta": result.confidence_delta,
        "cited_chunk_ids": result.cited_chunk_ids,
        "needs_next_topic": turns_on_concept >= 2,
    }


@app.post("/api/session/next-topic")
def next_topic(req: SessionIdRequest):
    state = _active.get(req.session_id)
    if state is None:
        raise HTTPException(404, "Unknown or already-ended session_id")

    session = state["session"]
    concept_id = _pick_next_concept(session.user_id, visited_this_session=session.topics_covered)
    grounded = _rag_agent.retrieve_for_concept(concept_id)
    result = _orchestrator.dialogue_agent.take_turn(
        user_name=state["user_name"],
        current_topic=concept_id.replace("-", " ").replace(".", " "),
        grounded=grounded,
        user_utterance=None,
    )
    from storage.schema import TurnRecord

    session.transcript.append(
        TurnRecord(
            concept_id=result.concept_id,
            user_utterance="",
            agent_question=result.agent_message,
            confidence_delta=result.confidence_delta,
            cited_chunk_ids=result.cited_chunk_ids,
        )
    )
    session.topics_covered.append(concept_id)
    state["concept_id"] = concept_id
    state["grounded"] = grounded

    return {"concept_id": concept_id, "agent_message": result.agent_message, "cited_chunk_ids": result.cited_chunk_ids}


@app.post("/api/session/end")
def end_session(req: SessionIdRequest):
    state = _active.pop(req.session_id, None)
    if state is None:
        raise HTTPException(404, "Unknown or already-ended session_id")
    result = _orchestrator.end_session(state["session"])
    return {
        "session_id": result["session_id"],
        "skill_updates": [json.loads(n.model_dump_json()) for n in result["skill_updates"]],
    }


@app.get("/api/users/{user_id}/skill-graph")
def get_skill_graph(user_id: str):
    graph = _store.get_skill_graph(user_id)
    return {cid: json.loads(node.model_dump_json()) for cid, node in graph.items()}


@app.get("/api/org/doc-debt")
def doc_debt(min_exposures: int = 2):
    report = _store.generate_doc_debt_report(org_id=ORG_ID, min_exposures=min_exposures)
    data = json.loads(report.model_dump_json())
    # Enrich each entry with exposure counts and actionable suggestion
    for entry in data.get("top_confused_concepts", []):
        agg = _store.get_aggregate_confusion(entry["concept_id"])
        if agg:
            entry["total_exposures"] = agg.total_exposures
            entry["low_confidence_count"] = agg.low_confidence_count
        label = entry["concept_id"].split(".")[-1].replace("-", " ")
        entry["suggested_action"] = f"Add a worked example or FAQ section for '{label}' in the onboarding docs."
    return data


@app.get("/api/concepts")
def list_concepts():
    manifest_path = REPO_ROOT / "concepts_manifest.json"
    return json.loads(manifest_path.read_text()) if manifest_path.exists() else []


@app.get("/api/chunks/{chunk_id}")
def get_chunk(chunk_id: str):
    """Return full text of a chunk for inline citation expansion."""
    for chunk in _index.chunks:
        if chunk.chunk_id == chunk_id:
            return {
                "chunk_id": chunk.chunk_id,
                "concept_id": chunk.concept_id,
                "source_path": chunk.source_path,
                "title": chunk.title,
                "kind": chunk.kind,
                "text": chunk.text[:600],  # first 600 chars for display
            }
    raise HTTPException(404, f"Chunk '{chunk_id}' not found")


@app.get("/api/users/{user_id}/sessions")
def get_sessions(user_id: str):
    """Return session history for the user (persisted sessions only)."""
    sessions = _store.get_sessions(user_id) if hasattr(_store, 'get_sessions') else []
    return [json.loads(s.model_dump_json()) for s in sessions]


@app.get("/api/architecture")
def architecture():
    """Return the 4-agent architecture description for the UI."""
    return {
        "agents": [
            {"name": "Orchestrator", "role": "Session state owner", "detail": "Owns the session loop. The only agent that writes to Firestore. Routes turns to the right sub-agent."},
            {"name": "Socratic Dialogue", "role": "Adaptive questioning", "detail": "Uses Gemini 3.5 Flash with Pydantic structured outputs to ask diagnostic questions, identify gaps, and explain grounded corrections."},
            {"name": "RAG / Context", "role": "Doc retrieval & grounding", "detail": "TF-IDF index over 87 PyJWT chunks (docs + code). Every explanation cites the specific chunk it came from."},
            {"name": "Reflection", "role": "Skill graph computation", "detail": "Computes confidence deltas from session transcripts. Feeds anonymized friction signals into org-level Documentation Debt."},
        ],
        "stack": ["Gemini 3.5 Flash", "Google ADK", "Cloud Run", "Firestore", "Pydantic Structured Outputs"],
    }


app.mount("/", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True), name="static")

