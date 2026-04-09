from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch

from testvllm.cache.kv_tensor_store import load_prefill_state, save_prefill_state


def _tokens_digest(tokens: list[int]) -> str:
    """
    Stable content hash for a token sequence.

    Note: prefix matching is done by comparing token lists, not by hash prefixes.
    Hash is only used for filenames.
    """
    h = hashlib.sha256()
    # 4 bytes per token is enough for vocab sizes up to 2^32-1.
    for t in tokens:
        h.update(int(t).to_bytes(4, byteorder="little", signed=False))
    return h.hexdigest()


@dataclass(frozen=True)
class PrefixHit:
    key: str
    matched_prefix_len: int
    cached_tokens_len: int


class PrefixKVCache:
    """
    Disk-backed prefix cache keyed by token sequence.

    Layout:
      - <key>.json  : {"tokens": [...], "prompt_tokens": int}
      - <key>.pt    : torch.save({"past_key_values": ..., "first_logits": ..., "prompt_tokens": int})

    This is intentionally simple for a demo; it can later be swapped to LMCache.
    """

    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    def _pt_path(self, key: str) -> Path:
        return self._root / f"{key}.pt"

    def _meta_path(self, key: str) -> Path:
        return self._root / f"{key}.json"

    def store(
        self,
        tokens: list[int],
        past_key_values: Any,
        first_logits: torch.Tensor,
        *,
        prompt_tokens: int,
    ) -> str:
        key = _tokens_digest(tokens)
        save_prefill_state(self._pt_path(key), past_key_values, first_logits.detach().cpu(), prompt_tokens=prompt_tokens)
        self._meta_path(key).write_text(
            json.dumps({"tokens": tokens, "prompt_tokens": int(prompt_tokens)}, ensure_ascii=False),
            encoding="utf-8",
        )
        return key

    def load(
        self,
        key: str,
        *,
        map_location: str | torch.device,
    ) -> tuple[list[int], Any, torch.Tensor, int]:
        meta = json.loads(self._meta_path(key).read_text(encoding="utf-8"))
        tokens = [int(x) for x in meta["tokens"]]
        pkv, fl, n = load_prefill_state(self._pt_path(key), map_location=map_location)
        return tokens, pkv, fl, n

    def find_longest_prefix(self, tokens: list[int]) -> PrefixHit | None:
        """
        Find cached entry whose cached_tokens is a prefix of `tokens` with max length.
        """
        best: PrefixHit | None = None
        for meta_path in sorted(self._root.glob("*.json")):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                cached_tokens = meta.get("tokens", [])
                if not isinstance(cached_tokens, list) or not cached_tokens:
                    continue
                clen = len(cached_tokens)
                if clen > len(tokens):
                    continue
                if tokens[:clen] != cached_tokens:
                    continue
                key = meta_path.stem
                hit = PrefixHit(key=key, matched_prefix_len=clen, cached_tokens_len=clen)
                if best is None or hit.matched_prefix_len > best.matched_prefix_len:
                    best = hit
            except Exception:
                # Ignore corrupt metadata files; treat as miss.
                continue
        return best

