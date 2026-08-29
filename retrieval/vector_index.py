"""
LocalTfidfIndex — a scikit-learn TF-IDF + cosine-similarity index over ingested
chunks. Runs fully offline (no model weights to download, no API calls), which
is why it's the retrieval backend usable in this sandbox.

Swap point for production: Vertex AI Search (per Section 4's primary choice)
or a Firestore-backed embedding vector index (Section 4's fallback) both
satisfy the same query(text, k) -> list[Chunk] contract below — the RAG/Context
Agent in agents/rag_tool.py only depends on that contract, not on TF-IDF
specifically, so swapping in retrieval/vertex_search_index.py later is a
one-line change in agents/rag_tool.py, not a rewrite.
"""
from __future__ import annotations

import json
import pickle
from dataclasses import dataclass, field
from pathlib import Path

from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

_STEMMER = PorterStemmer()
_WORD_RE = None  # compiled lazily, avoids re-compiling per call


def _stemming_analyzer(text: str) -> list[str]:
    """Custom analyzer so 'expires' (query) and 'Expiration' (doc) share a
    stem ('expir'). Plain TF-IDF without this misses that match entirely —
    verified against the real PyJWT corpus during Day 1 ingestion, where the
    un-stemmed index ranked irrelevant claims above the actual expiration
    section for the query 'what happens when a jwt token expires'."""
    import re
    global _WORD_RE
    if _WORD_RE is None:
        # alnum tokens, at least one letter, length >= 2 — keeps "rs256"/"hs256"
        # intact as distinct tokens instead of truncating to "rs"/"hs" (a real
        # bug found in Day 1 testing: pure-alpha matching collapsed RS256 and
        # HS256 into indistinguishable tokens and broke retrieval between them)
        _WORD_RE = re.compile(r"\b(?=\w*[a-zA-Z])\w{2,}\b")
    words = [w for w in _WORD_RE.findall(text.lower()) if w not in ENGLISH_STOP_WORDS]
    return [_STEMMER.stem(w) for w in words]


@dataclass
class Chunk:
    chunk_id: str
    concept_id: str
    source_path: str
    text: str
    kind: str  # "doc" | "code"
    title: str = ""


@dataclass
class LocalTfidfIndex:
    chunks: list[Chunk] = field(default_factory=list)
    _vectorizer: TfidfVectorizer | None = None
    _matrix=None

    def build(self, chunks: list[Chunk]) -> None:
        self.chunks = chunks
        # weight the title 3x by repeating it into the text — section/function
        # names carry a lot of the concept's identity and are otherwise diluted
        # by long code/doc bodies
        self._vectorizer = TfidfVectorizer(analyzer=_stemming_analyzer, max_features=20000)
        self._matrix = self._vectorizer.fit_transform(
            [f"{c.title} {c.title} {c.title} {c.text}" for c in chunks]
        )

    def query(self, text: str, k: int = 4) -> list[tuple[Chunk, float]]:
        if self._vectorizer is None:
            raise RuntimeError("Index not built — call build() or load() first.")
        qvec = self._vectorizer.transform([text])
        sims = cosine_similarity(qvec, self._matrix)[0]
        ranked = sorted(zip(self.chunks, sims), key=lambda p: p[1], reverse=True)
        return ranked[:k]

    def query_by_concept(self, concept_id: str) -> list[Chunk]:
        return [c for c in self.chunks if c.concept_id == concept_id]

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.mkdir(parents=True, exist_ok=True)
        with open(path / "vectorizer.pkl", "wb") as f:
            pickle.dump(self._vectorizer, f)
        with open(path / "matrix.pkl", "wb") as f:
            pickle.dump(self._matrix, f)
        (path / "chunks.json").write_text(
            json.dumps([c.__dict__ for c in self.chunks], indent=2)
        )

    @classmethod
    def load(cls, path: str | Path) -> "LocalTfidfIndex":
        path = Path(path)
        idx = cls()
        raw_chunks = json.loads((path / "chunks.json").read_text(encoding="utf-8"))
        idx.chunks = [Chunk(**c) for c in raw_chunks]
        loaded_ok = False
        if (path / "vectorizer.pkl").exists() and (path / "matrix.pkl").exists():
            try:
                with open(path / "vectorizer.pkl", "rb") as f:
                    idx._vectorizer = pickle.load(f)
                with open(path / "matrix.pkl", "rb") as f:
                    idx._matrix = pickle.load(f)
                loaded_ok = True
            except Exception:
                loaded_ok = False
        if not loaded_ok or idx._vectorizer is None or idx._matrix is None:
            idx.build(idx.chunks)
        return idx

