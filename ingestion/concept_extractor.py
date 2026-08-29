"""
Assigns each RawChunk a stable concept_id slug, e.g. "usage.expiration-time-claim-exp"
or "code.api_jwt.decode". This runs ONCE at ingestion time (per Section 6's note
that conceptId is "extracted once during corpus ingestion, so personal and org
layers can join on the same key without ever sharing raw transcripts").

Namespacing rule:
  - doc chunks  -> "<doc-file-stem>.<slugified-section-title>"
  - code chunks -> "code.<module-name>.<function-or-class-name>"

This is deliberately simple/deterministic (no LLM call) so concept IDs are
100% stable across re-ingestion runs — if the ID depended on a model call,
re-ingesting the same corpus could silently split one concept into two and
break the org-level aggregate join.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ingestion.chunker import RawChunk
from retrieval.vector_index import Chunk

# ConceptChunk is just Chunk — kept as an alias so ingestion call sites read
# clearly, without a subclass that has to stay in lockstep with save/load.
ConceptChunk = Chunk


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def assign_concept_ids(raw_chunks: list[RawChunk]) -> list[ConceptChunk]:
    out: list[ConceptChunk] = []
    seen_ids: dict[str, int] = {}
    for i, rc in enumerate(raw_chunks):
        if rc.kind == "doc":
            doc_stem = Path(rc.source_path).stem  # e.g. "usage", "algorithms", "faq"
            concept_id = f"{doc_stem}.{slugify(rc.title)}"
        else:
            module_name = Path(rc.source_path).stem  # e.g. "api_jwt"
            member_name = rc.title.split(": ", 1)[-1]
            concept_id = f"code.{module_name}.{slugify(member_name)}"

        # de-dupe: if two chunks would collide (rare, e.g. overloaded titles),
        # keep the ID join-able by suffixing rather than silently merging content
        if concept_id in seen_ids:
            seen_ids[concept_id] += 1
            concept_id = f"{concept_id}-{seen_ids[concept_id]}"
        else:
            seen_ids[concept_id] = 0

        out.append(
            ConceptChunk(
                chunk_id=f"chunk-{i:04d}",
                concept_id=concept_id,
                source_path=rc.source_path,
                text=rc.text,
                kind=rc.kind,
                title=rc.title,
            )
        )
    return out
