"""
KV bridge between prefill and decode (FR-004, FR-006).

Demo default: file-backed tensors compatible with `notes/lmcache-spike.md`.
Can be swapped for LMCache standalone client when wire format is validated.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch

from testvllm.cache.kv_tensor_store import load_prefill_state, save_prefill_state
from testvllm.config import Settings
from testvllm.logging_conf import get_cache_logger


class KVAdapter:
    """Server-side cache key = internal_job_id (opaque to API clients)."""

    def __init__(self, settings: Settings) -> None:
        self._root = settings.kv_storage_dir
        self._log = get_cache_logger()

    def _path(self, internal_job_id: str) -> Path:
        return self._root / f"{internal_job_id}.pt"

    def store(
        self,
        internal_job_id: str,
        past_key_values: Any,
        first_logits: torch.Tensor,
        *,
        prompt_tokens: int,
    ) -> None:
        path = self._path(internal_job_id)
        fl = first_logits.detach().cpu()
        save_prefill_state(path, past_key_values, fl, prompt_tokens=prompt_tokens)
        self._log.info("cache store job=%s path=%s", internal_job_id, path)

    def load(
        self,
        internal_job_id: str,
        map_location: str | torch.device,
    ) -> tuple[Any, torch.Tensor, int]:
        path = self._path(internal_job_id)
        if not path.is_file():
            self._log.warning("cache miss job=%s", internal_job_id)
            raise FileNotFoundError(internal_job_id)
        pkv, fl, n = load_prefill_state(path, map_location=map_location)
        self._log.info("cache hit job=%s path=%s", internal_job_id, path)
        return pkv, fl, n
