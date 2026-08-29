# Understudy — Adaptive Socratic Onboarding Partner

> **Adaptive onboarding that diagnoses exact developer knowledge gaps and turns team friction into better docs.**

| | |
|---|---|
| 🎬 **Demo Video** | [https://youtu.be/ZFHbji39ym0](https://youtu.be/ZFHbji39ym0) |
| 🌐 **Live App** | [https://understudy-916360154519.us-central1.run.app](https://understudy-916360154519.us-central1.run.app) |
| 🏆 **Track** | All Things Agentic Hackathon — *The Collaborative Partner* |

---

## Problem

New hires lose weeks re-deriving context that someone before them already struggled through. Documentation goes stale because nobody tells the docs team which sections actually confuse people — the org only finds out when a new hire asks the same question in Slack for the third time. Existing onboarding tools dump massive doc libraries on new developers with no feedback loop.

## What Understudy Does

Understudy flips onboarding: instead of broadcasting manuals, it **asks diagnostic Socratic questions first**, identifies each developer's exact misconceptions, explains only the specific gap grounded in real repo documentation, and feeds anonymized friction signals back into an org-wide **Documentation Debt** report. Every new hire makes the next one faster.

**Demo corpus:** [PyJWT](https://github.com/jpadilla/pyjwt) — a small, real, well-documented library chosen because its subject matter (token issuing, verification, expiration) maps directly onto the flagship demo flow.

---

## Features & Functionality

### Two Layers, One Flywheel

1. **Personal Layer (Private):** A Socratic Dialogue Agent asks what you think *before* explaining anything, grounds its correction in the actual retrieved doc/code chunk, and updates a persistent skill graph (`concept → confidence → last-touched`). Returning sessions open on your weakest concepts first.

2. **Org Layer (Aggregate, Privacy-Safe):** When multiple different users independently need a correction on the same concept, that concept gets flagged in a **Documentation Debt** report — visible to the engineering team, built from anonymized `concept_id` counts only. **No raw transcript ever leaves the personal layer.**

### Key Features

- **Socratic Diagnostic Questioning** — Gemini 3.5 Flash asks open-ended diagnostic questions before explaining anything, using Pydantic structured outputs for type-safe, validated JSON responses.
- **Grounded Source Citations** — Every explanation cites the specific doc/code chunk it came from. Clickable inline citation badges open a live source-text inspection modal.
- **Per-User Skill Graph (Radar Chart)** — A canvas-rendered spider chart maps confidence across concepts, updating in real time per session.
- **Session History & Persistence** — Full session transcripts and turn counts are persisted to Firestore with timestamps.
- **Interactive Architecture Visualizer** — A collapsible in-app diagram shows the 4-agent workflow and tech stack.
- **Org-Wide Documentation Debt Flywheel** — Automatically aggregates anonymized friction signals across all users and generates actionable remediation tasks (e.g., "Add a worked example for 'expiration time claim' in the onboarding docs").
- **Multi-Concept Topic Progression** — Sessions advance through concepts with adaptive ordering based on user's weakest areas.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                         Web UI (Cloud Run)                      │
│            FastAPI + Static HTML/CSS/JS Dashboard               │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                    ORCHESTRATOR AGENT                            │
│           Single state owner — only writer to Firestore         │
│           Routes turns to sub-agents, manages session loop      │
└──────┬──────────────┬───────────────┬───────────────────────────┘
       │              │               │
       ▼              ▼               ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────────────────────┐
│  SOCRATIC    │ │ RAG/CONTEXT  │ │     REFLECTION AGENT         │
│  DIALOGUE    │ │   AGENT      │ │                              │
│              │ │              │ │  Computes confidence deltas   │
│ Gemini 3.5   │ │ TF-IDF over  │ │  Feeds anonymized friction   │
│ Flash +      │ │ 87 PyJWT     │ │  into org-level Doc Debt     │
│ Pydantic     │ │ chunks       │ │                              │
│ Structured   │ │ (docs+code)  │ │                              │
│ Outputs      │ │              │ │                              │
└──────────────┘ └──────────────┘ └──────────────────────────────┘
       │                                      │
       ▼                                      ▼
┌──────────────┐                    ┌──────────────────────┐
│ Gemini 3.5   │                    │    Cloud Firestore    │
│ Flash API    │                    │                      │
│ (Vertex AI)  │                    │  users/{id}/skillGraph│
│              │                    │  users/{id}/sessions  │
│              │                    │  org/{id}/aggregate   │
└──────────────┘                    └──────────────────────┘
```

**State-ownership rule:** Only `orchestrator.py` ever calls a storage method. `SocraticDialogueAgent`, `RagContextAgent`, and `ReflectionAgent` are stateless functions of `(input, context) → output` — none of them import any storage module. Verified by grep:
```bash
grep -rn "storage\.base\|LocalDevStore\|FirestoreStore\|UnderstudyStore" agents/*.py llm/*.py retrieval/*.py
# → empty
```

### Data Model (Firestore)

```
users/{userId}
  skillGraph/{conceptId}:   { confidence, lastTouched, timesRevisited, sourceRefs }
  sessions/{sessionId}:     { transcript, startedAt, endedAt, topicsCovered }

org/{orgId}
  aggregateConfusion/{conceptId}: { lowConfidenceCount, totalExposures, lastUpdated }
```

---

## Technologies Used

| Component | Technology |
|---|---|
| **LLM** | **Gemini 3.5 Flash** via `google-genai` SDK with **Pydantic Structured Outputs** (`response_schema=SocraticTurnOutput`) |
| **Agent Framework** | **Google Agent Development Kit (ADK)** (`google-adk>=2.7.1`) — real `LlmAgent` + `FunctionTool` + `InMemoryRunner` |
| **Cloud Hosting** | **Google Cloud Run** (containerized FastAPI service) |
| **Database** | **Google Cloud Firestore** (skill graphs, session history, org aggregate) |
| **Retrieval** | Local TF-IDF index (stemmed, digit-aware tokenizer) over 87 ingested PyJWT chunks |
| **Backend** | Python 3.12 / FastAPI / Uvicorn |
| **Frontend** | Vanilla HTML/CSS/JS with glassmorphic design, Canvas radar charts |

---

## Data Sources Used

- **[PyJWT](https://github.com/jpadilla/pyjwt)** — Open-source Python JWT library used as the demo onboarding corpus (87 ingested chunks from documentation + source code).
- **Concept extraction** is deterministic (no LLM call decides concept IDs), so personal and org layers always join on the same key across re-ingestions.

---

## Findings & Learnings

1. **Most consequential bug was semantic, not a crash:** Defining "low confidence" off the user's *post-explanation* state would have made a working Dialogue Agent erase its own Documentation Debt signal — the exact feature that differentiates this from a single-player tutor. Fixed by tying the org signal to in-session friction instead.

2. **Retrieval quality bugs are invisible until you test real user phrasing:** Plain TF-IDF missed an "expires" (query) → "Expiration" (doc heading) match with no stemming. Added a Porter-stemmed, digit-aware custom tokenizer to fix `RS256`/`HS256` being silently collapsed.

3. **Single state-owner architecture pays off:** Decoupling state ownership to one agent (verified by grep, not just documented) made the org-aggregate trustworthy to reason about — worth the small extra indirection.

4. **Pydantic structured outputs eliminate parsing fragility:** Using `response_schema=SocraticTurnOutput` guarantees type-safe JSON from Gemini every time — no regex parsing, no retry loops, no hallucinated field names.

---

## Repository Structure

```
understudy/
├── agents/
│   ├── adk_agents.py          # Google ADK LlmAgent + FunctionTool + InMemoryRunner
│   ├── dialogue_agent.py      # Socratic Dialogue Agent (stateless)
│   ├── rag_tool.py            # RAG Context Agent (stateless)
│   └── reflection_agent.py    # Reflection Agent — confidence deltas (stateless)
├── llm/
│   └── gemini_client.py       # GeminiClient with Pydantic structured outputs
├── storage/
│   ├── base.py                # Abstract UnderstudyStore interface
│   ├── schema.py              # Pydantic models (Session, TurnRecord, SkillNode, etc.)
│   ├── local_dev_store.py     # JSON-file dev store (offline development)
│   ├── firestore_store.py     # Production Firestore implementation
│   └── factory.py             # Backend factory (local vs gcp)
├── retrieval/
│   └── vector_index.py        # TF-IDF index with Porter stemming
├── ingestion/
│   └── ingest_corpus.py       # PyJWT corpus ingestion pipeline
├── web/
│   ├── main.py                # FastAPI app (all API endpoints)
│   └── static/
│       ├── index.html         # Dashboard UI
│       ├── app.js             # Frontend logic (radar chart, citations, history)
│       └── style.css          # Glassmorphic design system
├── scripts/
│   ├── smoketest_gemini.py    # Verify Gemini API connectivity
│   └── smoketest_firestore.py # Verify Firestore read/write
├── deploy/
│   └── deploy.sh             # One-command Cloud Run + Firestore provisioning
├── orchestrator.py            # Single state owner — routes to all agents
├── requirements.txt           # Python dependencies
├── Dockerfile                 # Cloud Run container
├── .env.example               # Environment variable template
└── README.md                  # This file
```

---

## Spin-Up Instructions

### Prerequisites

- Python 3.10+
- A Google Cloud project with billing enabled
- A Gemini API key ([get one here](https://aistudio.google.com/apikey)) or `gcloud auth application-default login`
- `gcloud` CLI installed (for cloud deployment)

### Option 1: Local Development (Offline Mode)

```bash
# Clone the repository
git clone https://github.com/YOUR_USERNAME/understudy.git
cd understudy

# Create virtual environment
python -m venv venv
# On Linux/Mac:
source venv/bin/activate
# On Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Ingest the demo corpus (clones PyJWT, builds the local TF-IDF index)
git clone --depth 1 https://github.com/jpadilla/pyjwt.git corpus_pyjwt
python -m ingestion.ingest_corpus

# Run the core loop smoketest (offline, uses StubDialogueLLM)
python run_day1_smoketest.py

# Start the web UI (defaults: UNDERSTUDY_BACKEND=local, UNDERSTUDY_LLM=stub)
uvicorn web.main:app --reload
# Open http://localhost:8000
```

### Option 2: Local with Live Gemini 3.5 Flash

```bash
# Copy and configure environment
cp .env.example .env
# Edit .env:
#   GEMINI_API_KEY=your-api-key
#   GEMINI_MODEL=gemini-3.5-flash
#   UNDERSTUDY_LLM=gemini

# Verify Gemini connectivity first
python scripts/smoketest_gemini.py

# Run the web UI with live Gemini
uvicorn web.main:app --reload
# Open http://localhost:8000
```

### Option 3: Deploy to Google Cloud (Production)

```bash
# Set environment variables
export GOOGLE_CLOUD_PROJECT=your-project-id
export GEMINI_API_KEY=your-api-key

# One-command deployment (provisions Firestore + deploys to Cloud Run)
chmod +x deploy/deploy.sh
./deploy/deploy.sh

# Verify Firestore connectivity
export UNDERSTUDY_BACKEND=gcp
python scripts/smoketest_firestore.py
```

Or deploy manually with `gcloud`:
```bash
gcloud run deploy understudy \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --memory 1Gi \
  --set-env-vars="UNDERSTUDY_BACKEND=gcp,UNDERSTUDY_LLM=gemini,GEMINI_MODEL=gemini-3.5-flash,GOOGLE_CLOUD_PROJECT=your-project-id,GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_LOCATION=us-central1"
```

---

## Reproducible Testing Instructions

### Automated Smoke Tests

```bash
# 1. Offline core-loop test (no API keys needed)
#    Tests: ingestion → retrieval → orchestration → skill graph → doc debt
python run_day1_smoketest.py
# Expected: "SMOKETEST PASSED" with skill graph and doc-debt output

# 2. Gemini API connectivity test (requires GEMINI_API_KEY)
python scripts/smoketest_gemini.py
# Expected: Structured JSON response from Gemini 3.5 Flash

# 3. Firestore connectivity test (requires GCP project)
export UNDERSTUDY_BACKEND=gcp
python scripts/smoketest_firestore.py
# Expected: Read/write confirmation to Firestore
```

### Manual End-to-End Demo Flow

1. Open the app at `http://localhost:8000` (local) or the Cloud Run URL.
2. **Start as Alex** → Click "Start Session" → Gemini asks a diagnostic question about JWT `exp` claims.
3. **Click the citation badge** (e.g., `chunk-0027`) → Modal shows the exact source text from `docs/usage.rst`.
4. **Answer the question** → Gemini evaluates your response, provides feedback, and asks a follow-up.
5. **Advance topics** → Click "Next concept" to progress to RS256/RSA encryption.
6. **End session** → Watch the Skill Graph radar chart render and Session History persist.
7. **Switch to Bailey** → Start a new session, provide a misconception ("Does `exp` mean when the token was created?").
8. **Observe misconception detection** → Gemini catches the `iat` vs `exp` confusion and provides targeted correction.
9. **End Bailey's session** → Check the Documentation Debt panel — the `expiration time claim` is now flagged as a friction point with an actionable documentation task.

### Verify Google Cloud Integration

```bash
# Cloud Run service status
gcloud run services describe understudy --region us-central1 --format="value(status.url)"

# Firestore data verification (after running demo flow)
# Check in GCP Console → Firestore → Data:
#   users/alex/skillGraph/    → confidence scores per concept
#   users/bailey/skillGraph/  → independent skill tracking
#   org/default-org/aggregateConfusion/ → cross-user friction counts
```

---

## Live Deployment

| Resource | URL |
|---|---|
| **Live App** | [https://understudy-916360154519.us-central1.run.app](https://understudy-916360154519.us-central1.run.app) |
| **Demo Video** | [https://youtu.be/ZFHbji39ym0](https://youtu.be/ZFHbji39ym0) |
| **Cloud Run Region** | `us-central1` |
| **Firestore Mode** | Native |

---

## Roadmap (Explicitly Not Built)

- Slack / Jira posting of the Documentation Debt report.
- Moving in-progress session state out of Cloud Run instance memory into Firestore (needed for multi-instance production deployment).
- Vertex AI Search swap-in for the local TF-IDF index.
- Multi-language corpus support.
