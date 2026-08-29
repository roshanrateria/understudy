"""
Splits the corpus into chunks along natural semantic boundaries:
  - .rst docs -> one chunk per section (title underlined with = or -)
  - .py source -> one chunk per top-level function/class (via the `ast` module)

Each raw chunk still needs a concept_id assigned (ingestion/concept_extractor.py)
before it's usable by the RAG/Context Agent.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RawChunk:
    source_path: str
    title: str
    text: str
    kind: str  # "doc" | "code"


_RST_HEADER_RE = re.compile(r"^(=+|-+|~+|\^+)$")


def chunk_rst_file(path: Path, repo_root: Path) -> list[RawChunk]:
    lines = path.read_text(errors="ignore").splitlines()
    sections: list[RawChunk] = []
    current_title = "Introduction"
    current_lines: list[str] = []
    i = 0
    while i < len(lines):
        # A header is: title line, then an underline of = or - at least as long as title
        if (
            i + 1 < len(lines)
            and lines[i].strip()
            and _RST_HEADER_RE.match(lines[i + 1].strip() or " ")
            and len(lines[i + 1].strip()) >= 3
        ):
            # flush previous section
            body = "\n".join(current_lines).strip()
            if body:
                sections.append(
                    RawChunk(
                        source_path=str(path.relative_to(repo_root)),
                        title=current_title,
                        text=body,
                        kind="doc",
                    )
                )
            current_title = lines[i].strip()
            current_lines = []
            i += 2
            continue
        current_lines.append(lines[i])
        i += 1
    body = "\n".join(current_lines).strip()
    if body:
        sections.append(
            RawChunk(
                source_path=str(path.relative_to(repo_root)),
                title=current_title,
                text=body,
                kind="doc",
            )
        )
    return sections


def chunk_python_file(path: Path, repo_root: Path) -> list[RawChunk]:
    try:
        tree = ast.parse(path.read_text(errors="ignore"))
    except SyntaxError:
        return []
    source_lines = path.read_text(errors="ignore").splitlines()
    chunks: list[RawChunk] = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            start = node.lineno - 1
            end = getattr(node, "end_lineno", node.lineno)
            text = "\n".join(source_lines[start:end])
            doc = ast.get_docstring(node) or ""
            chunks.append(
                RawChunk(
                    source_path=str(path.relative_to(repo_root)),
                    title=f"{node.__class__.__name__}: {node.name}",
                    text=(doc + "\n\n" + text).strip(),
                    kind="code",
                )
            )
    return chunks


def chunk_corpus(repo_root: str | Path, doc_glob="docs/*.rst", code_glob="jwt/*.py") -> list[RawChunk]:
    repo_root = Path(repo_root)
    chunks: list[RawChunk] = []
    for path in sorted(repo_root.glob(doc_glob)):
        chunks.extend(chunk_rst_file(path, repo_root))
    for path in sorted(repo_root.glob(code_glob)):
        chunks.extend(chunk_python_file(path, repo_root))
    return chunks
