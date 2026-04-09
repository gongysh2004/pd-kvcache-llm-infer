from __future__ import annotations

from pathlib import Path

import torch

from testvllm.cache.prefix_kv_cache import PrefixKVCache


def test_find_longest_prefix(tmp_path: Path) -> None:
    cache = PrefixKVCache(tmp_path)

    # Minimal fake payloads; we only need store() to create metadata.
    pkv = (torch.zeros((1, 1)),)
    fl = torch.zeros((10,))

    t1 = [1, 2, 3]
    t2 = [1, 2, 3, 4, 5]
    t3 = [7, 8]

    cache.store(t1, pkv, fl, prompt_tokens=len(t1))
    cache.store(t2, pkv, fl, prompt_tokens=len(t2))
    cache.store(t3, pkv, fl, prompt_tokens=len(t3))

    hit = cache.find_longest_prefix([1, 2, 3, 4, 5, 6])
    assert hit is not None
    assert hit.matched_prefix_len == 5

    miss = cache.find_longest_prefix([9, 9, 9])
    assert miss is None

