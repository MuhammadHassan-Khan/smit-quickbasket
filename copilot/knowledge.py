"""The help center knowledge base: load, split, index and search (K1 to K8).

The help pages the client gave us are the only source for help answers
(CLIENT-BRIEF-PHASE-2 X5). This module turns them into chunks with
embeddings, stores them in one collection, and finds the three best chunks
for a question — or says "not found" when nothing scores well enough.

The vector-store client is always passed in (never created here): tests pass
the in-memory Qdrant fake, production passes ``config.get_vector_client()``
(Pinecone, AGENTS.md 13a). Two private helpers hide the one branch between
the two stores.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient

DEFAULT_COLLECTION = "quickbasket_help"
TOP_K = 3
_UPSERT_BATCH = 100
_UNREACHABLE = "The help center cannot be reached right now: {detail}"


def load_help_pages(folder: str | Path = "data/help") -> list[Document]:
    """One Document per ``.md`` file, with metadata ``file`` and ``title`` (K1).

    The title is the page's first ``# `` heading, like "Refund policy".
    """
    pages: list[Document] = []
    for path in sorted(Path(folder).glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = path.stem
        for line in text.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        pages.append(Document(page_content=text, metadata={"file": path.name, "title": title}))
    return pages


def _sections_of(content: str, title: str) -> list[tuple[str, str]]:
    """Split one page at ``## `` headings: [(heading, body), ...] (K2)."""
    parts = re.split(r"(?m)^## ", content)
    sections: list[tuple[str, str]] = []

    intro_lines = parts[0].splitlines()
    if intro_lines and intro_lines[0].startswith("# "):
        intro = "\n".join(intro_lines[1:])
        if intro.strip():
            sections.append((title, intro))

    for part in parts[1:]:
        lines = part.splitlines(keepends=True)
        heading = lines[0].strip() if lines else title
        body = "".join(lines[1:])
        if body.strip():
            sections.append((heading, body))
    return sections


def _cut(body: str, max_chars: int) -> list[str]:
    """One section body into pieces of at most ``max_chars``, small overlap (K2)."""
    body = body.strip()
    if not body:
        return []
    if len(body) <= max_chars:
        return [body]
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_chars,
        chunk_overlap=max_chars // 10,
        strip_whitespace=True,
    )
    return splitter.split_text(body)


def split_pages(pages: list[Document], max_chars: int = 800) -> list[Document]:
    """Cut pages into chunks at ``## `` headings, long sections again by size (K2).

    Every chunk keeps ``file``, ``title``, ``heading`` and ``source``
    ("Title › Heading"), so a result always says where it came from.
    """
    chunks: list[Document] = []
    for page in pages:
        file = str(page.metadata.get("file", ""))
        title = str(page.metadata.get("title", ""))
        for heading, body in _sections_of(page.page_content, title):
            for piece in _cut(body, max_chars):
                chunks.append(
                    Document(
                        page_content=piece,
                        metadata={
                            "file": file,
                            "title": title,
                            "heading": heading,
                            "source": f"{title} › {heading}",
                        },
                    )
                )
    return chunks


# --- the one branch between the two stores (AGENTS.md 13a) -----------------
def _is_qdrant(client: Any) -> bool:
    """True for a Qdrant client (tests and the local folder), False for Pinecone."""
    return isinstance(client, QdrantClient)


def _reset(client: Any, collection: str, size: int) -> None:
    """Throw the old data away and prepare an empty collection (K5)."""
    if _is_qdrant(client):
        from qdrant_client.models import Distance, VectorParams

        if client.collection_exists(collection):
            client.delete_collection(collection)
        client.create_collection(
            collection_name=collection,
            vectors_config=VectorParams(size=size, distance=Distance.COSINE),
        )
    else:
        try:
            client.delete(delete_all=True)
        except Exception as exc:
            # a never-written index has no namespace yet: nothing to delete (K5)
            if "Namespace not found" not in str(exc):
                raise


def _upsert(client: Any, collection: str, ids: list[int], vectors: list[list[float]],
            payloads: list[dict[str, Any]]) -> None:
    """Store the embedded chunks (K3).

    Qdrant point ids are integers (the position in this build; the collection
    is emptied first, so they are always fresh), Pinecone ids are strings.
    """
    if _is_qdrant(client):
        from qdrant_client.models import PointStruct

        points = [
            PointStruct(id=chunk_id, vector=vector, payload=payload)
            for chunk_id, vector, payload in zip(ids, vectors, payloads)
        ]
        client.upsert(collection_name=collection, points=points, wait=True)
        return

    records = [
        {"id": str(chunk_id), "values": vector, "metadata": payload}
        for chunk_id, vector, payload in zip(ids, vectors, payloads)
    ]
    client.upsert(vectors=records, batch_size=_UPSERT_BATCH, show_progress=False)


def _query(client: Any, collection: str, vector: list[float], top_k: int) -> list[tuple[float, dict[str, Any]]]:
    """The nearest chunks as [(score, payload), ...], best first (K6)."""
    if _is_qdrant(client):
        response = client.query_points(
            collection_name=collection, query=vector, limit=top_k, with_payload=True
        )
        return [(float(point.score), dict(point.payload or {})) for point in response.points]

    response = client.query(top_k=top_k, vector=vector, include_metadata=True)
    return [(float(match.score), dict(match.metadata or {})) for match in response.matches]


def build_index(
    client: Any,
    embeddings: Any,
    collection: str = DEFAULT_COLLECTION,
    folder: str | Path = "data/help",
) -> dict[str, int]:
    """Delete the collection, build it again from the pages, return the counts (K3–K5).

    Returns ``{"pages": int, "chunks": int}``. Running it twice gives the
    same numbers: the old data is always thrown away first (K5-b).
    """
    pages = load_help_pages(folder)
    chunks = split_pages(pages)
    if not chunks:
        return {"pages": len(pages), "chunks": 0}

    vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])
    _reset(client, collection, len(vectors[0]))

    ids = list(range(len(chunks)))
    payloads = [dict(chunk.metadata) | {"text": chunk.page_content} for chunk in chunks]
    for start in range(0, len(chunks), _UPSERT_BATCH):
        _upsert(client, collection, ids[start:start + _UPSERT_BATCH],
                vectors[start:start + _UPSERT_BATCH], payloads[start:start + _UPSERT_BATCH])
    return {"pages": len(pages), "chunks": len(chunks)}


class HelpSearch:
    """Search the help center: the 3 best chunks, or "not found" (K6–K8)."""

    def __init__(
        self,
        client: Any,
        embeddings: Any,
        collection: str = DEFAULT_COLLECTION,
        min_score: float = 0.6,
    ) -> None:
        self.client = client
        self.embeddings = embeddings
        self.collection = collection
        self.min_score = float(min_score)

    def search(self, query: str) -> dict[str, Any]:
        """Return ``{"found", "results": [{"text","source","file","score"}], "error"}``.

        At most 3 results, best first. Below the cutoff: found is False and
        results are empty (K7). A store that cannot be reached gives a clear
        error instead of a crash (K8).
        """
        try:
            vector = self.embeddings.embed_query(query)
            hits = _query(self.client, self.collection, vector, TOP_K)
        except Exception as exc:  # a paused cloud, a missing collection, no network
            return {"found": False, "results": [], "error": _UNREACHABLE.format(detail=exc)}

        results = [
            {
                "text": str(payload.get("text", "")),
                "source": str(payload.get("source", "")),
                "file": str(payload.get("file", "")),
                "score": float(score),
            }
            for score, payload in hits
            if float(score) >= self.min_score
        ]
        if not results:
            return {"found": False, "results": [], "error": None}

        results.sort(key=lambda result: result["score"], reverse=True)
        return {"found": True, "results": results, "error": None}
