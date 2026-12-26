"""Knowledge base tests: rules K1 to K8 (TECH-REQUIREMENTS-PHASE-2 section 4).

They never call Gemini or any cloud: the pages come from the real help folder,
the embeddings are LangChain's fakes and the vector store is in-memory Qdrant.
The imports from copilot.knowledge sit inside each test on purpose: until the
code task runs the module does not exist, and every test must fail on its own
instead of breaking the collection of the whole suite.
"""

from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

from tests.fakes import memory_qdrant

ROOT = Path(__file__).resolve().parent.parent
HELP_FOLDER = str(ROOT / "data" / "help")


def _page(body: str, heading: str) -> Document:
    """One synthetic page shaped exactly like load_help_pages returns one."""
    return Document(
        page_content=f"# Tiny page\n\n## {heading}\n{body}",
        metadata={"file": "99-tiny-page.md", "title": "Tiny page"},
    )


# --- K1: the help pages are the only source -------------------------------
def test_K1a_help_pages_load_with_titles() -> None:
    """K1-a: 20 pages load, each with its file and the title of its # heading."""
    from copilot.knowledge import load_help_pages

    pages = load_help_pages(folder=HELP_FOLDER)

    assert len(pages) == 20
    refund = next(p for p in pages if p.metadata["file"] == "07-refund-policy.md")
    assert refund.metadata["title"] == "Refund policy"
    assert "Only delivered orders can get a refund" in refund.page_content


def test_K1b_page_stays_one_document() -> None:
    """K1-b: 'Delivery times and fees' loads as one document with all three sections."""
    from copilot.knowledge import load_help_pages

    pages = load_help_pages(folder=HELP_FOLDER)

    delivery = next(p for p in pages if p.metadata["file"] == "03-delivery-times-and-fees.md")

    assert delivery.metadata["title"] == "Delivery times and fees"
    assert "## Delivery hours" in delivery.page_content
    assert "## Delivery fee" in delivery.page_content
    assert "## Same day and next day" in delivery.page_content


# --- K2: chunks at ## headings, at most 800 characters --------------------
def test_K2a_short_section_is_one_chunk() -> None:
    """K2-a: a short real section stays one chunk under its own heading."""
    from copilot.knowledge import load_help_pages, split_pages

    chunks = split_pages(load_help_pages(folder=HELP_FOLDER))

    hours = [c for c in chunks if c.metadata["heading"] == "Delivery hours"]

    assert len(hours) == 1
    assert hours[0].metadata["file"] == "03-delivery-times-and-fees.md"
    assert hours[0].metadata["title"] == "Delivery times and fees"
    assert "9:00 AM to 9:00 PM" in hours[0].page_content


def test_K2b_section_of_exactly_800_chars_is_one_chunk() -> None:
    """K2-b: 799 and exactly 800 characters are still one chunk — the limit is allowed."""
    from copilot.knowledge import split_pages

    just_below = split_pages([_page("a" * 799, "Only section")])
    at_limit = split_pages([_page("a" * 800, "Only section")])

    assert len(just_below) == 1
    assert len(just_below[0].page_content) == 799
    assert len(at_limit) == 1
    assert len(at_limit[0].page_content) == 800
    assert at_limit[0].metadata["heading"] == "Only section"


def test_K2c_section_of_801_chars_is_split_with_overlap() -> None:
    """K2-c: 801 characters become two chunks of at most 800 that overlap."""
    from copilot.knowledge import split_pages

    chunks = split_pages([_page("b" * 801, "Long section")])

    assert len(chunks) == 2
    assert all(len(c.page_content) <= 800 for c in chunks)
    first, second = chunks
    # the small overlap: the end of the first chunk appears in the second
    assert first.page_content[-20:] in second.page_content
    # every chunk keeps its page facts
    for c in chunks:
        assert c.metadata["file"] == "99-tiny-page.md"
        assert c.metadata["title"] == "Tiny page"
        assert c.metadata["heading"] == "Long section"


def test_K2d_chunk_keeps_source() -> None:
    """K2-d: a real chunk's source reads 'Page title › Section heading'."""
    from copilot.knowledge import load_help_pages, split_pages

    chunks = split_pages(load_help_pages(folder=HELP_FOLDER))

    paid = next(c for c in chunks if c.metadata["heading"] == "How refunds are paid")

    assert paid.metadata["source"] == "Refund policy › How refunds are paid"


# --- K3: the same embedding model for pages and questions -----------------
class _RecordingEmbeddings:
    """Wraps the fake embeddings and records what the code asked it to embed."""

    def __init__(self) -> None:
        from tests.fakes import fake_embeddings

        self.inner = fake_embeddings()
        self.document_batches: list[list[str]] = []
        self.queries: list[str] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.document_batches.append(list(texts))
        return self.inner.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return self.inner.embed_query(text)


def test_K3a_same_model_embeds_pages_and_questions() -> None:
    """K3-a: one model object embeds the chunk texts and the question, same width."""
    from copilot.knowledge import HelpSearch, build_index, load_help_pages, split_pages

    embeddings = _RecordingEmbeddings()
    client = memory_qdrant()

    build_index(client, embeddings, folder=HELP_FOLDER)
    HelpSearch(client, embeddings).search("The delivery fee is Rs 150 per order.")

    # pages were embedded in batches, the question with embed_query — same model
    assert embeddings.document_batches and embeddings.queries
    assert embeddings.queries == ["The delivery fee is Rs 150 per order."]
    page_vector = embeddings.embed_documents(["same text"])[0]
    question_vector = embeddings.embed_query("same text")
    assert len(page_vector) == len(question_vector) == 64


def test_K3b_question_finds_its_page() -> None:
    """K3-b: a question in the delivery fee section finds 'Delivery times and fees'."""
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)

    found = HelpSearch(client, _RecordingEmbeddings()).search(
        "The delivery fee is Rs 150 per order. Delivery is free when the items "
        "in your order cost Rs 5,000 or more."
    )

    assert found["found"] is True
    assert found["results"][0]["file"] == "03-delivery-times-and-fees.md"
    assert found["results"][0]["source"] == "Delivery times and fees › Delivery fee"


# --- K4: one collection named in the settings -----------------------------
def test_K4a_built_chunks_are_found_again() -> None:
    """K4-a: what build_index stored is exactly what a later search finds."""
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    counts = build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)

    assert counts["pages"] == 20
    assert counts["chunks"] > 0

    again = HelpSearch(client, _RecordingEmbeddings()).search(
        "Only delivered orders can get a refund, one item line at a time. "
        "Each item line can be refunded only once."
    )
    assert again["found"] is True
    assert again["results"][0]["file"] == "07-refund-policy.md"


def test_K4b_local_folder_works_without_cloud(monkeypatch, tmp_path) -> None:
    """K4-b: no Pinecone key in the settings means the local folder is used, offline."""
    import copilot.config as config

    from copilot.knowledge import HelpSearch, build_index

    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("PINECONE_API_KEY", "")
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "qdrant_data"))

    client = config.get_vector_client()
    counts = build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)

    assert counts["pages"] == 20
    found = HelpSearch(client, _RecordingEmbeddings()).search(
        "The delivery fee is Rs 150 per order. Delivery is free when the items "
        "in your order cost Rs 5,000 or more."
    )
    assert found["found"] is True
    # and the data really sits in the folder, not in memory
    assert (tmp_path / "qdrant_data").exists()


# --- K5: the rebuild command ----------------------------------------------
def test_K5a_rebuild_prints_page_and_chunk_counts(capsys) -> None:
    """K5-a: the rebuild command prints the number of pages and chunks."""
    from copilot.cli import rebuild_index_command
    from tests.fakes import fake_embeddings

    code = rebuild_index_command(
        embeddings=fake_embeddings(),
        client=memory_qdrant(),
        folder=HELP_FOLDER,
    )

    out = capsys.readouterr().out
    assert code == 0
    assert "pages: 20" in out
    assert "chunks: 0" not in out
    assert "chunks: " in out


def test_K5b_rebuild_twice_gives_same_counts() -> None:
    """K5-b: rebuilding over an existing index gives identical counts, no duplicates."""
    from copilot.knowledge import build_index

    client = memory_qdrant()
    first = build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)
    second = build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)

    assert first == second
    assert first["pages"] == 20


# --- K6: at most 3 results, best first -------------------------------------
def test_K6a_search_returns_best_chunk_first_with_source() -> None:
    """K6-a: the best chunk comes first with text, source, file and score."""
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)

    found = HelpSearch(client, _RecordingEmbeddings()).search(
        "The delivery fee is Rs 150 per order. Delivery is free when the items "
        "in your order cost Rs 5,000 or more."
    )

    assert found["found"] is True
    best = found["results"][0]
    assert set(best) == {"text", "source", "file", "score"}
    assert best["source"] == "Delivery times and fees › Delivery fee"
    assert "Rs 150" in best["text"]
    scores = [r["score"] for r in found["results"]]
    assert scores == sorted(scores, reverse=True)


def test_K6b_search_returns_at_most_three(tmp_path) -> None:
    """K6-b: even with five equally good chunks, only the best three come back."""
    from copilot.knowledge import HelpSearch, build_index

    body = "Identical words about delivery fees in every duplicate page."
    for i in range(5):
        (tmp_path / f"{i}-duplicate.md").write_text(
            f"# Duplicate {i}\n\n## Same section\n{body}\n", encoding="utf-8"
        )

    client = memory_qdrant()
    build_index(client, _RecordingEmbeddings(), folder=str(tmp_path))
    found = HelpSearch(client, _RecordingEmbeddings()).search(body)

    assert found["found"] is True
    assert len(found["results"]) == 3


# --- K7: the cutoff --------------------------------------------------------
def test_K7a_score_at_cutoff_is_found() -> None:
    """K7-a: a score exactly at the cutoff is still found — only below it is not."""
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)
    text = "Only delivered orders can get a refund, one item line at a time."

    best = HelpSearch(client, _RecordingEmbeddings(), min_score=0.0).search(text)
    cutoff = best["results"][0]["score"]

    at_cutoff = HelpSearch(client, _RecordingEmbeddings(), min_score=cutoff).search(text)
    assert at_cutoff["found"] is True
    assert at_cutoff["results"]


def test_K7b_score_below_cutoff_is_not_found() -> None:
    """K7-b: a best score below the cutoff gives 'not found' and empty results."""
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)
    text = "Only delivered orders can get a refund, one item line at a time."

    best = HelpSearch(client, _RecordingEmbeddings(), min_score=0.0).search(text)
    cutoff = best["results"][0]["score"]

    below = HelpSearch(client, _RecordingEmbeddings(), min_score=cutoff + 0.000001).search(text)
    assert below["found"] is False
    assert below["results"] == []
    assert below["error"] is None


def test_K7c_question_not_in_help_center_is_not_found() -> None:
    """K7-c: 'Do you have a shop in Lahore?' is not in any page: not found, no weak page."""
    from copilot.knowledge import HelpSearch, build_index

    client = memory_qdrant()
    build_index(client, _RecordingEmbeddings(), folder=HELP_FOLDER)

    found = HelpSearch(client, _RecordingEmbeddings()).search("Do you have a shop in Lahore?")

    assert found["found"] is False
    assert found["results"] == []
    assert found["error"] is None


# --- K8: an unreachable help center ----------------------------------------
class _BrokenStorage:
    """A vector store that is down: any call raises, like a paused cloud."""

    def query(self, **kwargs: object) -> object:
        raise ConnectionError("storage is down")


def test_K8a_unreachable_storage_is_a_clear_error() -> None:
    """K8-a: a dead store gives a clear 'cannot be reached' answer, never a crash."""
    from copilot.knowledge import HelpSearch
    from tests.fakes import fake_embeddings

    found = HelpSearch(_BrokenStorage(), fake_embeddings()).search("How much is delivery?")

    assert found["found"] is False
    assert found["results"] == []
    assert found["error"] is not None
    assert "cannot be reached" in found["error"].lower()
