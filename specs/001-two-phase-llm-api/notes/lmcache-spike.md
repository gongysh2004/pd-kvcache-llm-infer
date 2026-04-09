# LMCache / KV spike notes

**Date**: 2026-04-01  
**Status**: Demo integration strategy (FR-004, FR-009).

## Version pin

- Target **`lmcache`** PyPI version pinned in implementation phase after compatibility check with **PyTorch** and **CUDA** wheels used on the host.
- Official docs often pair LMCache with **vLLM**; this project **does not** run vLLM as the inference engine (FR-009). Use **LMCache standalone** (`python -m lmcache.v1.standalone`) where applicable for the cache tier, or a **file-backed adapter** until standalone wire-up is complete.

## Tensor wire format (`past_key_values`)

- Hugging Face causal LMs return `past_key_values` as a nested tuple of tensors per layer.
- **Interim serialization** for prefill→decode on the same host: `torch.save(past_key_values, path)` to a shared directory (`KV_STORAGE_DIR`), keyed by server-only `internal_job_id`.
- **Cross-process**: both workers must see the same storage path (bind mount / shared FS in compose).
- **Future**: swap `FileKVStore` backend for LMCache client APIs once tensor layout is validated against LMCache expectations (spike in `cache/lmcache_adapter.py`).

## Failure modes

- **Cache miss / corrupt file**: decode returns 500 with clear message; optional full prefill recompute not implemented in split mode (documented limitation) unless gateway retries prefill.
- **LMCache process down**: `store`/`load` fails → log on `testvllm.cache` and surface 503 from worker.

## References

- Project plan: [plan.md](../plan.md)  
- Research: [research.md](../research.md)
