"""BM25 retrieval tests."""

from __future__ import annotations

from pathlib import Path

from llmteam.retrieval import KnowledgeIndex, tokenize


def test_tokenize_drops_stopwords() -> None:
    tokens = tokenize("The AI Act and the model providers")
    assert "the" not in tokens
    assert "providers" in tokens


def test_index_and_search_ranks_relevant_document(tmp_path: Path) -> None:
    (tmp_path / "ai-act.md").write_text(
        "The EU AI Act requires general purpose model providers to publish a training data summary.",
        encoding="utf-8",
    )
    (tmp_path / "pricing.md").write_text(
        "Our enterprise pricing tiers start at ten thousand euros per year for fifty seats.",
        encoding="utf-8",
    )
    index = KnowledgeIndex()
    assert index.add_directory(tmp_path) == 2
    assert len(index) >= 2

    hits = index.search("training data summary obligations", top_k=2)
    assert hits
    assert hits[0].chunk.source == "ai-act.md"
    assert hits[0].score > 0


def test_search_on_empty_index_returns_nothing() -> None:
    assert KnowledgeIndex().search("anything") == []


def test_long_documents_are_chunked(tmp_path: Path) -> None:
    (tmp_path / "long.md").write_text(" ".join(f"word{i}" for i in range(2500)), encoding="utf-8")
    index = KnowledgeIndex()
    index.add_directory(tmp_path)
    assert len(index) > 1


def test_ignores_unsupported_files(tmp_path: Path) -> None:
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n")
    (tmp_path / "notes.md").write_text("relevant content", encoding="utf-8")
    index = KnowledgeIndex()
    assert index.add_directory(tmp_path) == 1
    assert index.sources == ["notes.md"]
