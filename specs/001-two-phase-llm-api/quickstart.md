# Quickstart

**Feature**: `001-two-phase-llm-api`

## Prerequisites

- Linux + NVIDIA GPU recommended; CUDA matching your PyTorch wheel.
- Python 3.11+.
- HF-format model directory, e.g. `/opt/data/model_scope/Qwen/Qwen3-4B`.

## Install

```bash
cd /path/to/testvllm
uv pip install -e ".[dev]"
export MODEL_PATH=/opt/data/model_scope/Qwen/Qwen3-4B
export MODEL_ID=qwen3-4b
export LOG_INFERENCE=1
export LOG_CACHE=1
```

## Gateway only

```bash
uvicorn testvllm.main:app --host 0.0.0.0 --port 8000
```

## Split processes

Shared `KV_STORAGE_DIR` across prefill, decode, and (if applicable) LMCache host volume.

1. `uvicorn testvllm.workers.prefill_service:create_prefill_app --factory --port 8001`
2. `uvicorn testvllm.workers.decode_service:create_decode_app --factory --port 8002`
3. `PREFILL_URL` + `DECODE_URL` set; `uvicorn testvllm.main:app --port 8000`

## First curl

See repository `README.md` and `examples/curl_chat.sh`.

## Smoke (SC-002)

With gateway running:

```bash
python scripts/smoke_chat.py
```

## LMCache

File-backed KV is default; for LMCache standalone, see `notes/lmcache-spike.md` and `research.md`.
