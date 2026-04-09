#!/usr/bin/env python3
"""T034: HTTP smoke against /v1/chat/completions (SC-002 helper)."""

from __future__ import annotations

import os
import sys

import httpx


def main() -> int:
    base = os.environ.get("SMOKE_URL", "http://127.0.0.1:8000").rstrip("/")
    model = os.environ.get("SMOKE_MODEL", "default")
    r = httpx.post(
        f"{base}/v1/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 8,
            "stream": False,
        },
        timeout=120.0,
    )
    r.raise_for_status()
    data = r.json()
    text = data["choices"][0]["message"]["content"]
    if not text:
        print("empty completion", file=sys.stderr)
        return 2
    print("ok:", text[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
