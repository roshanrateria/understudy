"""
Day 1 ingestion entrypoint.

    python -m ingestion.ingest_corpus

Reads corpus_pyjwt/, chunks it, assigns concept IDs, builds the local TF-IDF
index, and saves it to _index/. Also writes concepts_manifest.json — a
human-readable list of every concept_id that now exists, which is genuinely
useful on its own (it's the seed list the Socratic Dialogue Agent picks
topics from, and later becomes the join key for the org-level aggregate).
"""
from __future__ import annotations

import json
from pathlib import Path

from ingestion.chunker import chunk_corpus
from ingestion.concept_extractor import assign_concept_ids
from retrieval.vector_index import LocalTfidfIndex

REPO_ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = REPO_ROOT / "corpus_pyjwt"
INDEX_DIR = REPO_ROOT / "_index"


def run() -> list:
    raw_chunks = chunk_corpus(CORPUS_DIR)
    concept_chunks = assign_concept_ids(raw_chunks)

    index = LocalTfidfIndex()
    index.build(concept_chunks)
    index.save(INDEX_DIR)

    manifest = sorted({c.concept_id for c in concept_chunks})
    (REPO_ROOT / "concepts_manifest.json").write_text(json.dumps(manifest, indent=2))

    print(f"Ingested {len(raw_chunks)} chunks ({sum(1 for c in concept_chunks if c.kind=='doc')} doc, "
          f"{sum(1 for c in concept_chunks if c.kind=='code')} code) "
          f"-> {len(manifest)} unique concept IDs.")
    print(f"Index saved to {INDEX_DIR}")
    print(f"Manifest saved to {REPO_ROOT / 'concepts_manifest.json'}")
    return concept_chunks


if __name__ == "__main__":
    run()
