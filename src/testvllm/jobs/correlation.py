"""Public OpenAI `id` and internal job correlation (server-side only)."""

from __future__ import annotations

import uuid


def new_public_request_id() -> str:
    """OpenAI-style completion id (opaque string)."""
    return f"chatcmpl-{uuid.uuid4().hex}"


def new_internal_job_id() -> str:
    """Links prefill ↔ decode ↔ KV storage; never exposed as a cache key field to API clients."""
    return uuid.uuid4().hex
