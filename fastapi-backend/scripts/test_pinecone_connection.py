"""Pinecone connection test.

Verifies connectivity to Pinecone and inspects the configured index.

Checks:
1. Read the API key from settings.
2. Connect to Pinecone.
3. List indexes.
4. Find ``knowledge-dev``.
5. Verify its dimension.
6. Verify cosine metric.
7. Verify ready status.

Exits non-zero if any check fails.
"""

from __future__ import annotations

import sys

from app.core.config import get_settings

EXPECTED_INDEX = "knowledge-dev"
EXPECTED_DIMENSION: int | None = None  # set to the expected dimension if known


def main() -> int:
    """Run the Pinecone connection checks and return an exit code."""
    settings = get_settings()

    # 1. Read the API key.
    if not settings.pinecone_api_key:
        print("FAIL: PINECONE_API_KEY is not configured.")
        return 1

    print(f"Using Pinecone index: {EXPECTED_INDEX}")
    print(f"API key configured: {bool(settings.pinecone_api_key)}")

    try:
        from pinecone import Pinecone
    except ImportError:
        print("FAIL: pinecone client is not installed. Run: pip install pinecone")
        return 1

    # 2. Connect to Pinecone.
    try:
        pc = Pinecone(api_key=settings.pinecone_api_key)
    except Exception as exc:  # noqa: BLE001 - surface any connection error
        print(f"FAIL: unable to connect to Pinecone: {exc}")
        return 1
    print("Connected to Pinecone.")

    # 3. List indexes.
    try:
        indexes = pc.list_indexes()
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: unable to list indexes: {exc}")
        return 1
    names = [idx.name for idx in indexes]
    print(f"Available indexes: {names}")

    # 4. Find the expected index.
    if EXPECTED_INDEX not in names:
        print(f"FAIL: index '{EXPECTED_INDEX}' not found in available indexes.")
        return 1
    print(f"Found index: {EXPECTED_INDEX}")

    # 5-7. Describe the index and verify dimension, metric, and readiness.
    try:
        desc = pc.describe_index(EXPECTED_INDEX)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: unable to describe index '{EXPECTED_INDEX}': {exc}")
        return 1

    checks_ok = True

    # 5. Verify dimension.
    dimension = getattr(desc, "dimension", None)
    print(f"Dimension: {dimension}")
    if EXPECTED_DIMENSION is not None and dimension != EXPECTED_DIMENSION:
        print(
            f"FAIL: expected dimension {EXPECTED_DIMENSION}, got {dimension}."
        )
        checks_ok = False

    # 6. Verify metric.
    metric = getattr(desc, "metric", None)
    print(f"Metric: {metric}")
    if metric != "cosine":
        print(f"FAIL: expected metric 'cosine', got {metric!r}.")
        checks_ok = False

    # 7. Verify ready status.
    status = getattr(desc, "status", None)
    ready = getattr(status, "ready", False) if status is not None else False
    state = getattr(status, "state", None) if status is not None else None
    print(f"Status: ready={ready}, state={state}")
    if not ready:
        print("FAIL: index is not ready.")
        checks_ok = False

    if not checks_ok:
        print("Pinecone checks failed.")
        return 1

    print("Pinecone checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
