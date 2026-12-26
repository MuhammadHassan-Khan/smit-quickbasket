"""Phase 2 setup tests (TECH-REQUIREMENTS-PHASE-2 S1, P2 to P4).

They never call Gemini or Qdrant Cloud and never need .env: the settings come
from the test environment, the embeddings are LangChain's fakes and the local
Qdrant folder lives in tmp_path.
"""

from __future__ import annotations

from pathlib import Path

from dotenv import dotenv_values

from copilot.config import get_embeddings, get_vector_client
from tests.fakes import fake_embeddings, memory_qdrant

ROOT = Path(__file__).resolve().parent.parent


def test_P2_env_example_lists_every_phase2_setting() -> None:
    """The given .env.example carries all Phase 2 settings with the right names."""
    example = dotenv_values(ROOT / ".env.example")

    assert example["EMBEDDING_MODEL"] == "gemini-embedding-001"
    assert example["EMBEDDING_DIM"] == "768"
    assert example["QDRANT_URL"] == ""
    assert example["QDRANT_API_KEY"] == ""
    assert example["QDRANT_PATH"] == "qdrant_data"
    assert example["QDRANT_COLLECTION"] == "quickbasket_help"
    assert example["MIN_SCORE"] == "0.6"
    assert example["DB_PATH"] == "db/quickbasket.db"
    assert example["FRONTEND_ORIGIN"] == "http://localhost:3000"
    assert example["MAX_MESSAGES_PER_10_MIN"] == "20"
    # The Phase 2 vector store is Pinecone (AGENTS.md 13a).
    assert example["PINECONE_API_KEY"] == ""
    assert example["PINECONE_INDEX"] == "quickbasket-help"
    assert example["PINECONE_HOST"] == ""
    # The Phase 1 settings are still there.
    assert example["STORE_TODAY"] == "2026-12-21"


def test_P3_embeddings_read_model_and_dimension_from_settings(monkeypatch) -> None:
    """get_embeddings() builds the model named in the settings, 768 numbers wide."""
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setenv("EMBEDDING_DIM", "768")

    embeddings = get_embeddings()

    assert embeddings.model == "gemini-embedding-001"
    assert embeddings.output_dimensionality == 768


def test_P3_embeddings_stop_with_a_clear_message_when_the_model_is_missing(
    monkeypatch,
) -> None:
    """No EMBEDDING_MODEL means a clear stop, not a crash later."""
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)

    try:
        get_embeddings()
    except SystemExit as exc:
        assert "EMBEDDING_MODEL" in str(exc)
    else:
        raise AssertionError("get_embeddings() must stop when EMBEDDING_MODEL is missing.")


def test_P3_vector_client_uses_the_local_folder_when_url_is_empty(monkeypatch, tmp_path) -> None:
    """Empty QDRANT_URL: a local Qdrant client that works with the Wi-Fi off."""
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    monkeypatch.setenv("PINECONE_API_KEY", "")  # no cloud configured at all
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "qdrant_data"))

    client = get_vector_client()

    assert client.get_collections().collections == []


def test_P3_vector_client_uses_the_url_when_it_is_set(monkeypatch, tmp_path) -> None:
    """With QDRANT_URL set, the cloud is used and no local folder is created."""
    import copilot.config as config

    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("QDRANT_URL", "https://example-test.cloud.qdrant.io:6333")
    monkeypatch.setenv("QDRANT_API_KEY", "test-key-not-real")
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "never_used"))

    get_vector_client()

    assert list(tmp_path.iterdir()) == []


def test_P3_vector_client_uses_pinecone_when_the_key_is_set(monkeypatch, tmp_path) -> None:
    """With PINECONE_API_KEY (and no QDRANT_URL), a Pinecone handle is built — no network, no folder.

    AGENTS.md 13a: the deviation from the Qdrant contract, checked offline.
    """
    import copilot.config as config
    from qdrant_client import QdrantClient

    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("PINECONE_API_KEY", "test-key-not-real")
    monkeypatch.setenv("PINECONE_INDEX", "quickbasket-help")
    monkeypatch.setenv("PINECONE_HOST", "quickbasket-help-test.svc.pinecone.io")
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "never_used"))

    client = get_vector_client()

    assert not isinstance(client, QdrantClient)
    assert list(tmp_path.iterdir()) == []


def test_P4_fake_embeddings_give_the_same_numbers_for_the_same_text() -> None:
    """The test embeddings are deterministic: same text, same 64 numbers."""
    embeddings = fake_embeddings()

    first = embeddings.embed_query("How much is the delivery fee?")
    again = embeddings.embed_query("How much is the delivery fee?")
    other = embeddings.embed_query("Where is my order?")

    assert len(first) == 64
    assert first == again
    assert first != other


def test_P4_memory_qdrant_starts_empty() -> None:
    """The in-memory Qdrant client works without a folder or network."""
    client = memory_qdrant()

    assert client.get_collections().collections == []
