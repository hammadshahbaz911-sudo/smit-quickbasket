"""Config: model factory and store date. The only place a model is created."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def store_today() -> str:
    """Return the STORE_TODAY date as text, like '2026-12-21'."""
    value = os.getenv("STORE_TODAY")
    if not value:
        raise ValueError(
            "STORE_TODAY is missing. Set it in .env (see .env.example)."
        )
    return value.strip()


def get_model() -> Any:
    """Make the chat model named in MODEL with retries and a rate limiter.

    Do not set temperature (Gemini 3 defaults to 1.0; LangChain respects that).
    """
    api_key = os.getenv("GOOGLE_API_KEY")
    model_name = os.getenv("MODEL")
    if not api_key:
        raise ValueError(
            "GOOGLE_API_KEY is missing. Add your Gemini key to .env (see .env.example)."
        )
    if not model_name:
        raise ValueError(
            "MODEL is missing. Set MODEL in .env (e.g. google_genai:gemini-3.1-flash-lite)."
        )

    try:
        from langchain.chat_models import init_chat_model
    except Exception as e:  # pragma: no cover - import error path
        raise ImportError(
            "LangChain chat model imports failed. Install project dependencies."
        ) from e

    try:
        from langchain_core.rate_limiters import InMemoryRateLimiter
    except Exception:
        InMemoryRateLimiter = None  # type: ignore[assignment]

    rpm_raw = os.getenv("REQUESTS_PER_MINUTE", "6").strip()
    try:
        rpm = float(rpm_raw)
    except ValueError as e:
        raise ValueError("REQUESTS_PER_MINUTE must be a number.") from e
    if rpm <= 0:
        raise ValueError("REQUESTS_PER_MINUTE must be greater than 0.")

    rate_limiter = None
    if InMemoryRateLimiter is not None:
        # requests_per_second = rpm/60; allow a small burst of 1.
        rate_limiter = InMemoryRateLimiter(
            requests_per_second=rpm / 60.0,
            check_every_n_seconds=0.1,
            max_bucket_size=1,
        )

    kwargs = {
        "model": model_name,
        "max_retries": 2,
    }
    if rate_limiter is not None:
        kwargs["rate_limiter"] = rate_limiter

    # Do not pass temperature.
    return init_chat_model(**kwargs)


def _content_text(content: Any) -> str:
    """Return printable text from a model response content value."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        if parts:
            return "".join(parts)
    return str(content)


def main() -> None:
    """Make one real model call for the setup check (S5)."""
    try:
        model = get_model()
    except (ValueError, ImportError) as exc:
        print(str(exc))
        raise SystemExit(1) from None
    response = model.invoke("Reply with exactly: QuickBasket config OK")
    content = getattr(response, "content", response)
    print(_content_text(content))


if __name__ == "__main__":
    main()
