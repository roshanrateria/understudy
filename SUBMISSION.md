# Understudy — Submission Details

## Problem
New hires lose weeks re-deriving context that someone before them already
struggled through. Docs go stale because nobody tells the docs team which
sections actually confuse people — the org only finds out when a new hire
asks the same question in Slack for the third time.

## What Understudy does
Understudy is an onboarding partner that asks before it explains. It probes
what a new hire actually understands about a real concept from your
codebase/docs, closes exactly the gap that exists (grounded in retrieved doc
or code chunks, never invented), and keeps a private skill graph so future
sessions revisit weak spots first. The differentiator: when multiple
different new hires independently need the same correction, Understudy
raises an anonymized "Documentation Debt" signal — turning every individual
onboarding session into org-wide feedback about what the docs are actually
missing, without ever sharing one person's raw transcript with anyone else.

## Features
- Socratic dialogue: asks a diagnostic question before explaining anything.
- Grounded corrections: every explanation cites the specific doc/code chunk
  it came from, with clickable inline citation badges.
- Persistent per-user skill graph (concept → confidence → last-touched)
  visualized as an interactive radar chart.
- Org-level Documentation Debt report from anonymized concept-ID counts
  with actionable remediation tasks.
- Four decoupled agents (Orchestrator, Socratic Dialogue, RAG/Context,
  Reflection) with a single, auditable state-ownership rule: only the
  Orchestrator ever writes to storage.
- Session history with full transcript persistence.

## Tech used
Gemini 3.5 Flash (via `google-genai` and `google-adk`), Google ADK (real `LlmAgent` + `FunctionTool` + `InMemoryRunner`), Cloud Run, Firestore, Python/FastAPI, Pydantic Structured Outputs.

## Data source
[PyJWT](https://github.com/jpadilla/pyjwt) — a small, real, well-documented
open-source library — as the demo onboarding corpus (87 ingested chunks:
docs + code).

## Findings / learnings
- The most consequential bug was semantic, not a crash: defining "low
  confidence" off the user's *post-explanation* state would have made a
  working Dialogue Agent erase its own Documentation Debt signal — the exact
  feature that differentiates this from a single-player tutor. Fixed by
  tying the org signal to in-session friction instead.
- Plain TF-IDF retrieval missed an "expires" (query) → "Expiration" (doc)
  match with no stemming — a reminder that retrieval quality bugs are often
  invisible until you test the actual query phrasing a real user would type.
- Decoupling state ownership to a single agent (verified by grep, not just
  documented) made the org-aggregate trustworthy to reason about.
- Pydantic structured outputs (`response_schema=SocraticTurnOutput`)
  eliminate all JSON parsing fragility from the LLM pipeline.

## Links
- **Hosted URL:** https://understudy-916360154519.us-central1.run.app
- **Demo Video:** https://youtu.be/ZFHbji39ym0
