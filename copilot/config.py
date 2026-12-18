"""Project settings: the chat model and today's store date (TECH-REQUIREMENTS S4, S5).

The only place in the project that is allowed to create a chat model.
Every other module receives the model it must use, so tests can pass the fake one.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.language_models.chat_models import BaseChatModel

_DEFAULT_REQUESTS_PER_MINUTE = 6


def _setting(name: str) -> str:
    """Read one setting from the environment (.env), trimmed, or "" when missing."""
    return os.environ.get(name, "").strip()


def store_today() -> str:
    """Return the store's date for today as text, like "2026-12-21" (from STORE_TODAY)."""
    load_dotenv()
    return _setting("STORE_TODAY")


def get_model() -> BaseChatModel:
    """Build the chat model named in .env with a few retries and a rate limiter.

    Settings used (TECH-REQUIREMENTS section 3):
      GOOGLE_API_KEY   the free key from Google AI Studio (never in code)
      MODEL            e.g. google_genai:gemini-3.1-flash-lite
      REQUESTS_PER_MINUTE   kept under the free limit (default 6)

    The temperature is never set: Gemini 3 models keep their default.

    Stops with a clear message when the key or the model name is missing.
    """
    load_dotenv()

    api_key = _setting("GOOGLE_API_KEY")
    if not api_key:
        sys.exit(
            "GOOGLE_API_KEY is missing. Copy .env.example to .env and paste your free "
            "key from https://aistudio.google.com (Get API key)."
        )

    model_name = _setting("MODEL")
    if not model_name:
        sys.exit(
            "MODEL is missing. Copy .env.example to .env and set the exact model "
            "name from Google AI Studio, for example: google_genai:gemini-3.1-flash-lite"
        )

    raw_rpm = _setting("REQUESTS_PER_MINUTE")
    try:
        requests_per_minute = float(raw_rpm) if raw_rpm else float(_DEFAULT_REQUESTS_PER_MINUTE)
        if requests_per_minute <= 0:
            raise ValueError
    except ValueError:
        sys.exit(
            f"REQUESTS_PER_MINUTE must be a positive number (got {raw_rpm!r}). "
            "Use 6 to stay under the free limit."
        )

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=requests_per_minute / 60.0,
        check_every_n_seconds=0.1,
        max_bucket_size=max(1, int(requests_per_minute)),
    )

    # "google_genai:gemini-3.1-flash-lite" -> provider "google_genai", model "gemini-3.1-flash-lite"
    provider = None
    model = model_name
    if ":" in model_name:
        provider, model = model_name.split(":", 1)

    try:
        return init_chat_model(
            model,
            model_provider=provider,
            api_key=api_key,
            max_retries=3,
            rate_limiter=rate_limiter,
        )
    except Exception as exc:  # bad model name, missing package, ...
        sys.exit(
            f"Could not create the model {model_name!r}: {exc}\n"
            "Check that MODEL matches the exact name in Google AI Studio and that "
            "langchain-google-genai is installed."
        )


def _reply_text(reply: Any) -> str:
    """Plain text from a model reply, also when Gemini returns content blocks."""
    content = getattr(reply, "content", reply)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") in (None, "text")
        ]
        return "".join(parts).strip()
    return str(content).strip()


if __name__ == "__main__":
    # S5: one real call to the model. The only check that needs the API key.
    _model = get_model()
    _today = store_today()
    _reply = _model.invoke([("human", "Reply with exactly: QuickBasket ready")])
    print(f"Store today: {_today}")
    print(f"Model reply: {_reply_text(_reply)}")
