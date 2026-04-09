#!/usr/bin/env python3
"""T036: rough TTFT / E2E timing for NFR-001 demo (manual MODEL_PATH)."""

from __future__ import annotations

import os
import time

import httpx


def main() -> None:
    base = os.environ.get("BENCH_URL", "http://127.0.0.1:8000").rstrip("/")
    model = os.environ.get("BENCH_MODEL", "default")
    t0 = time.perf_counter()
    r = httpx.post(
        f"{base}/v1/chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": "Count from 1 to 3."}],
            "max_tokens": 64,
            "stream": False,
        },
        timeout=600.0,
    )
    t1 = time.perf_counter()
    r.raise_for_status()
    print(f"e2e_seconds={t1 - t0:.3f} status={r.status_code}")


if __name__ == "__main__":
    main()
