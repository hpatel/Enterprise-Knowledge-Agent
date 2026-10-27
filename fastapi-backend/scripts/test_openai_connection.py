"""OpenAI connection test.

Performs a very small API test to verify the configured LLM and embedding
providers are reachable.

Checks:
1. Read the API key and provider/model settings.
2. Verify LLM provider is ``openai``.
3. Verify LLM model is ``gpt-5-mini``.
4. Verify embedding provider is ``openai``.
5. Verify embedding model is ``text-embedding-3-small``.
6. Make a tiny chat completion call.
7. Make a tiny embedding call.

Exits non-zero if any check fails.

OpenRouter compatibility:
- Set ``OPENAI_BASE_URL=https://openrouter.ai/api/v1`` and use an OpenRouter
  key. Model names must be mapped to OpenRouter IDs (e.g. ``openai/gpt-5-mini``).
"""

from __future__ import annotations

import sys

from app.core.config import get_settings

EXPECTED_LLM_PROVIDER = "openai"
EXPECTED_LLM_MODEL = "gpt-5-mini"
EXPECTED_EMBEDDING_PROVIDER = "openai"
EXPECTED_EMBEDDING_MODEL = "text-embedding-3-small"

# Map canonical model names to provider-specific IDs (used for OpenRouter).
MODEL_ALIASES: dict[str, str] = {
    "gpt-5-mini": "openai/gpt-5-mini",
    "text-embedding-3-small": "openai/text-embedding-3-small",
}


def resolve_model(model: str, provider: str) -> str:
    """Return the provider-specific model ID for the given provider."""
    if provider == "openrouter":
        return MODEL_ALIASES.get(model, model)
    return model


def main() -> int:
    """Run the OpenAI connection checks and return an exit code."""
    settings = get_settings()

    # 1. Read the API key and settings.
    if not settings.openai_api_key:
        print("FAIL: OPENAI_API_KEY is not configured.")
        return 1

    print(f"LLM provider: {settings.llm_provider}")
    print(f"LLM model: {settings.llm_model}")
    print(f"Embedding provider: {settings.embedding_provider}")
    print(f"Embedding model: {settings.embedding_model}")
    print(f"Base URL: {settings.openai_base_url}")
    print(f"API key configured: {bool(settings.openai_api_key)}")

    # 2. Verify LLM provider.
    if settings.llm_provider != EXPECTED_LLM_PROVIDER:
        print(
            f"FAIL: expected LLM provider '{EXPECTED_LLM_PROVIDER}', "
            f"got '{settings.llm_provider}'."
        )
        return 1

    # 3. Verify LLM model.
    if settings.llm_model != EXPECTED_LLM_MODEL:
        print(
            f"FAIL: expected LLM model '{EXPECTED_LLM_MODEL}', "
            f"got '{settings.llm_model}'."
        )
        return 1

    # 4. Verify embedding provider.
    if settings.embedding_provider != EXPECTED_EMBEDDING_PROVIDER:
        print(
            f"FAIL: expected embedding provider '{EXPECTED_EMBEDDING_PROVIDER}', "
            f"got '{settings.embedding_provider}'."
        )
        return 1

    # 5. Verify embedding model.
    if settings.embedding_model != EXPECTED_EMBEDDING_MODEL:
        print(
            f"FAIL: expected embedding model '{EXPECTED_EMBEDDING_MODEL}', "
            f"got '{settings.embedding_model}'."
        )
        return 1

    try:
        from openai import OpenAI
    except ImportError:
        print("FAIL: openai client is not installed. Run: pip install openai")
        return 1

    client = OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
    )

    llm_model = resolve_model(settings.llm_model, settings.llm_provider)
    embedding_model = resolve_model(
        settings.embedding_model, settings.embedding_provider
    )

    # 6. Tiny chat completion call.
    try:
        chat = client.chat.completions.create(
            model=llm_model,
            messages=[{"role": "user", "content": "ping"}],
            max_tokens=5,
        )
        reply = chat.choices[0].message.content
        print(f"Chat completion OK (model={llm_model}): {reply!r}")
    except Exception as exc:  # noqa: BLE001 - surface any API error
        print(f"FAIL: chat completion failed: {exc}")
        return 1

    # 7. Tiny embedding call.
    try:
        emb = client.embeddings.create(
            model=embedding_model,
            input="ping",
        )
        dim = len(emb.data[0].embedding)
        print(f"Embedding OK (model={embedding_model}, dimension={dim})")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: embedding call failed: {exc}")
        return 1

    print("OpenAI checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
