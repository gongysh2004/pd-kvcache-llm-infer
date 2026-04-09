"""T027 KV adapter round-trip (CPU tensors)."""

import torch

from testvllm.cache.lmcache_adapter import KVAdapter
from testvllm.config import Settings


def test_store_load_roundtrip(tmp_path) -> None:
    s = Settings(
        model_path=None,
        model_id_alias="x",
        gateway_host="0.0.0.0",
        gateway_port=8000,
        prefill_url=None,
        decode_url=None,
        kv_storage_dir=tmp_path,
        log_level="INFO",
        log_inference=False,
        log_cache=False,
        log_decode_steps=False,
        max_tokens_cap=100,
    )
    kv = KVAdapter(s)
    pkv = (torch.randn(1, 1, 2, 2),)
    fl = torch.randn(100)
    kv.store("abc123", pkv, fl, prompt_tokens=5)
    pkv2, fl2, n = kv.load("abc123", map_location="cpu")
    assert n == 5
    assert fl2.shape == fl.shape
