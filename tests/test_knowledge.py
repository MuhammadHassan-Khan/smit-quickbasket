"""Knowledge base tests: rules K1 and K2 (TECH-REQUIREMENTS-PHASE-2 section 4).

They never call Gemini or any cloud: the pages come from the real help folder
and the split is pure text handling. The remaining rules (K3 to K8) arrive in
later tasks of specs/04-knowledge-base/tasks.md.

The imports from copilot.knowledge sit inside each test on purpose: until the
code task runs the module does not exist, and every test must fail on its own
instead of breaking the collection of the whole suite.
"""

from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document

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
