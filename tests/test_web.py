"""Feature 7 tests: what a test can really check about the web page (W8).

The browser rules W1 to W7 are checked by hand with the checklist in
``specs/07-web-chat/tasks.md`` (the assignment's minimum for this feature).
This file holds W8, the rule a test can enforce: no secret and no foreign
host in any file of ``web/``, the page is served by our own backend, and it
carries a phone viewport. The import from ``tests.test_api`` sits inside the
test: until the code tasks the page and the mount do not exist and the test
must fail on its own instead of breaking the collection of the suite.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
WEB_FOLDER = ROOT / "web"

# W8: every word that must never appear in a page file, wherever it hides.
# ``sk-`` needs a word boundary so ordinary text like "task-list" never trips it.
_SECRET_PATTERNS: tuple[str, ...] = (
    r"AIza[0-9A-Za-z_-]{10,}",
    r"GOOGLE_API_KEY",
    r"PINECONE",
    r"pcsk_",
    r"\bsk-[A-Za-z0-9]{6,}",
    r"QB-SECRET-7731",
    r"api[_-]key",
)

# W8: no absolute URL at all — the page can only call our own backend relatively.
_ANY_URL = re.compile(r"https?://", re.IGNORECASE)


def _page_files() -> list[Path]:
    """Every file the browser would load: HTML, JS and CSS under ``web/``."""
    if not WEB_FOLDER.is_dir():
        return []
    return sorted(
        path for path in WEB_FOLDER.rglob("*") if path.suffix.lower() in {".html", ".js", ".css"}
    )


def test_W8a_the_web_page_has_no_secrets_only_our_backend_and_a_phone_viewport(
    tmp_path: Path,
) -> None:
    """W8-a: no secret in any web file, no URL to any host but ours, the page is served, phone viewport."""
    # (1) the files on disk: no key, no secret, no link to another host
    files = _page_files()
    assert files, "web/ has no page files"
    for path in files:
        text = path.read_text(encoding="utf-8")
        for pattern in _SECRET_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            assert match is None, f"{path.name} contains the secret {match.group(0)!r}"
        assert not _ANY_URL.search(text), f"{path.name} points at another host"

    # (2) our backend serves the page at / and it is built for a phone screen
    from tests.test_api import _app

    client: Any
    client, _, _ = _app(tmp_path)
    home = client.get("/")
    assert home.status_code == 200, home.status_code
    assert "text/html" in home.headers.get("content-type", "")
    assert 'name="viewport"' in home.text, "the page has no phone viewport"
