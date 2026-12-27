"""Config: model/embeddings/vector factories and store date.

The only place models and embedding/vector clients are created.
"""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def missing_settings() -> list[str]:
    """Return names (never values) of required settings that are not set."""
    missing = [
        name
        for name in (
            "MODEL",
            "GOOGLE_API_KEY",
            "STORE_TODAY",
            "EMBEDDING_MODEL",
            "EMBEDDING_DIM",
            "PINECONE_API_KEY",
        )
        if not os.getenv(name)
    ]
    if os.getenv("REQUESTY_API_KEY") or os.getenv("REQUESTY_BASE_URL"):
        for name in ("REQUESTY_API_KEY", "REQUESTY_BASE_URL"):
            if not os.getenv(name):
                missing.append(name)
    return missing


def store_today() -> str:
    """Return the STORE_TODAY date as text, like '2026-12-21'."""
    value = os.getenv("STORE_TODAY")
    if not value:
        raise ValueError(
            "STORE_TODAY is missing. Set it in .env (see .env.example)."
        )
    return value.strip()


def _require_env(name: str, hint: str = "") -> str:
    value = os.getenv(name)
    if not value:
        message = f"{name} is missing. Set it in .env (see .env.example)."
        if hint:
            message = f"{message} {hint}"
        raise ValueError(message)
    return value.strip()


def _optional_env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip()


def get_model() -> Any:
    """Make the chat model named in MODEL with retries and a rate limiter.

    Use Requesty when its settings are present; otherwise use Gemini.
    Do not set temperature.
    """
    model_name = _require_env("MODEL", "Example: google_genai:gemini-3.1-flash-lite.")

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

    requesty_api_key = _optional_env("REQUESTY_API_KEY")
    requesty_base_url = _optional_env("REQUESTY_BASE_URL")
    if requesty_api_key or requesty_base_url:
        requesty_api_key = _require_env(
            "REQUESTY_API_KEY", "Add your Requesty key to .env."
        )
        requesty_base_url = _require_env(
            "REQUESTY_BASE_URL", "Add your Requesty base URL to .env."
        )
        try:
            from langchain_openai import ChatOpenAI
        except Exception as e:  # pragma: no cover - import error path
            raise ImportError(
                "Requesty chat model import failed. Install project dependencies."
            ) from e

        kwargs: dict[str, Any] = {
            "model": model_name,
            "api_key": requesty_api_key,
            "base_url": requesty_base_url,
            "max_retries": 2,
        }
        if rate_limiter is not None:
            kwargs["rate_limiter"] = rate_limiter
        return ChatOpenAI(**kwargs)

    _require_env("GOOGLE_API_KEY", "Add your Gemini key to .env.")
    kwargs: dict[str, Any] = {
        "model": model_name,
        "max_retries": 2,
    }
    if rate_limiter is not None:
        kwargs["rate_limiter"] = rate_limiter

    # Do not pass temperature.
    return init_chat_model(**kwargs)


def get_embeddings() -> Any:
    """Return the embedding model from settings.

    Uses Gemini embeddings (no task_type; LangChain marks pages and queries).
    Never uses langchain-community.
    """
    model_name = _require_env("EMBEDDING_MODEL")
    dim_raw = _require_env("EMBEDDING_DIM")
    try:
        dim = int(dim_raw)
    except ValueError as e:
        raise ValueError("EMBEDDING_DIM must be a whole number.") from e
    if dim <= 0:
        raise ValueError("EMBEDDING_DIM must be greater than 0.")

    if model_name.startswith("fastembed:"):
        raise ValueError(
            "FastEmbed backup is not enabled. Use EMBEDDING_MODEL=gemini-embedding-001 "
            "or ask your lead to enable the backup."
        )

    api_key = _require_env("GOOGLE_API_KEY", "Add your Gemini key to .env.")
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
    except Exception as e:  # pragma: no cover - import error path
        raise ImportError(
            "Google Generative AI embeddings import failed. Install project dependencies."
        ) from e

    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        google_api_key=api_key,
        output_dimensionality=dim,
    )


def get_vector_client() -> Any:
    """Return a Pinecone client from settings.

    This is the only place the vector DB client is created.
    """
    api_key = _require_env("PINECONE_API_KEY", "Add your Pinecone key to .env.")
    try:
        from pinecone import Pinecone
    except Exception as e:  # pragma: no cover - import error path
        raise ImportError(
            "Pinecone client import failed. Install project dependency 'pinecone'."
        ) from e
    return Pinecone(api_key=api_key)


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


def main(argv: list[str] | None = None) -> None:
    """Run config checks.

    - no args: one real model call (Phase 1 check)
    - `rag`: print one embedding length and Pinecone OK (Phase 2 check)
    """
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "rag":
        try:
            embeddings = get_embeddings()
            vector = [float(x) for x in embeddings.embed_query("QuickBasket delivery fee")]
            client = get_vector_client()
            # Lightweight call.
            client.list_indexes()
        except Exception as exc:
            print(str(exc))
            raise SystemExit(1) from None
        print(f"Embedding length: {len(vector)}")
        print("Pinecone OK")
        return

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
