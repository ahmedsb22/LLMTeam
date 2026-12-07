"""Local retrieval (RAG) over a folder of Markdown/Text documents.

A compact BM25 implementation with no external services and no embeddings: it runs offline,
is deterministic, and keeps the "bring your own corpus" path usable without a vector database.
Swap :class:`KnowledgeIndex` for a vector store when the corpus outgrows a few thousand chunks.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_+-]{1,}", re.I)
SUPPORTED_SUFFIXES = {".md", ".markdown", ".txt", ".rst"}


def tokenize(text: str) -> list[str]:
    """Lower-case word tokenisation with a tiny stop-word list."""
    stop = {
        "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "for", "on", "with",
        "as", "at", "by", "be", "it", "this", "that", "from", "we", "you", "de", "la", "le",
    }
    return [token.lower() for token in TOKEN_RE.findall(text) if token.lower() not in stop]


@dataclass(slots=True)
class Chunk:
    """A retrievable passage with its provenance."""

    doc_id: str
    source: str
    text: str
    tokens: list[str]


@dataclass(slots=True)
class SearchHit:
    chunk: Chunk
    score: float


class KnowledgeIndex:
    """In-memory BM25 index over a directory of documents."""

    def __init__(self, *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._chunks: list[Chunk] = []
        self._df: Counter[str] = Counter()
        self._avg_len: float = 0.0

    def __len__(self) -> int:
        return len(self._chunks)

    @property
    def sources(self) -> list[str]:
        return sorted({chunk.source for chunk in self._chunks})

    def add_document(self, text: str, *, source: str, chunk_size: int = 900, overlap: int = 120) -> None:
        """Split ``text`` into overlapping word windows and index them."""
        words = text.split()
        if not words:
            return
        step = max(chunk_size - overlap, 1)
        for index, start in enumerate(range(0, len(words), step)):
            window = words[start : start + chunk_size]
            if not window:
                break
            body = " ".join(window)
            self._chunks.append(
                Chunk(doc_id=f"{source}#{index}", source=source, text=body, tokens=tokenize(body))
            )
            if start + chunk_size >= len(words):
                break
        self._reindex()

    def add_directory(self, directory: Path | str) -> int:
        """Index every supported file in ``directory`` (recursive). Returns the file count."""
        root = Path(directory)
        if not root.exists():
            return 0
        count = 0
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                self.add_document(content, source=str(path.relative_to(root).as_posix()))
                count += 1
        return count

    def _reindex(self) -> None:
        self._df = Counter()
        for chunk in self._chunks:
            self._df.update(set(chunk.tokens))
        total = sum(len(chunk.tokens) for chunk in self._chunks)
        self._avg_len = (total / len(self._chunks)) if self._chunks else 0.0

    def search(self, query: str, *, top_k: int = 4) -> list[SearchHit]:
        """Rank chunks against ``query`` using BM25."""
        if not self._chunks or top_k <= 0:
            return []
        terms = tokenize(query)
        if not terms:
            return []
        total = len(self._chunks)
        hits: list[SearchHit] = []
        for chunk in self._chunks:
            freqs = Counter(chunk.tokens)
            length_norm = 1 - self.b + self.b * (len(chunk.tokens) / (self._avg_len or 1))
            score = 0.0
            for term in terms:
                tf = freqs.get(term, 0)
                if not tf:
                    continue
                idf = math.log(1 + (total - self._df[term] + 0.5) / (self._df[term] + 0.5))
                score += idf * (tf * (self.k1 + 1)) / (tf + self.k1 * length_norm)
            if score > 0:
                hits.append(SearchHit(chunk=chunk, score=score))
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:top_k]
