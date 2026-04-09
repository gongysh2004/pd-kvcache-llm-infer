# Research: Two-Phase LLM Inference (Python, FastAPI, LMCache)

**Feature**: `001-two-phase-llm-api`  
**Date**: 2026-04-01

## 1. Inference stack (FR-009: no vLLM/SGLang/TGI as engine)

**Decision**: Use **PyTorch** + **Hugging Face Transformers** to load Qwen3 (or any AutoModelForCausalLM-compatible checkpoint) from a local directory (e.g. `/opt/data/model_scope/Qwen/Qwen3-4B`). Implement **prefill** as one forward with `use_cache=True` and **decode** as an autoregressive loop feeding `past_key_values`.

**Rationale**: Matches spec requirement for transparent, in-repo prefill/decode; standard `generate`-style semantics are avoided in favor of explicit loops for demo visibility.

**Alternatives considered**: vLLM (rejected by FR-009); llama.cpp bindings (different weight format, extra conversion); pure Torch from scratch (too much scope).

## 2. HTTP layer

**Decision**: **FastAPI** for `POST /v1/chat/completions` and optional `GET /v1/models`. Use **async** route handlers for request parsing, streaming via `StreamingResponse` / async generators; offload **GPU-bound** `torch` work to **`asyncio.to_thread()`** or a **small `ThreadPoolExecutor`** to avoid blocking the event loop.

**Rationale**: FastAPI matches user request; GPU inference is not async-native, so isolation from the event loop is required.

**Alternatives considered**: Sync-only Starlette (fine but less ergonomic); running torch in-process without offload (blocks streaming concurrency).

## 3. LMCache without vLLM as inference engine

**Decision**: Use **LMCache’s standalone cache service** path (`python -m lmcache.v1.standalone` per LMCache docs) as the **KV cache process**, and implement a **project-owned adapter** that serializes/deserializes Transformers `past_key_values` (per-layer tensors) to the format expected by the LMCache client API used in standalone mode. Prefill **stores** KV after prompt forward; decode **loads** KV before generation.

**Rationale**: Official LMCache documentation heavily features vLLM integration, but **standalone LMCache** exists for testing and non-vLLM deployments, satisfying FR-004 while keeping FR-009 (no packaged inference server).

**Alternatives considered**: Redis/file pickle of KV only (rejected—spec names LMCache); importing `lmcache_vllm` (rejected—ties runtime to vLLM).

**Risk / spike**: Exact tensor layout and API for the chosen `lmcache` version MUST be validated in implementation; document version pin and adapter tests.

## 4. Observability: controllable inference + cache logging

**Decision**: Use Python **`logging`** with **hierarchical loggers**: `testvllm.inference`, `testvllm.cache`, `testvllm.api`. Control via env vars, e.g. `LOG_LEVEL`, `LOG_INFERENCE=0|1`, `LOG_CACHE=0|1`, optional `LOG_SAMPLING` for per-token decode spam. Structured key-value lines (request id, phase, cache hit/miss) for grep-friendly demos.

**Rationale**: User asked for switchable, understandable logs for inference and cache flows without mandating a full observability stack.

**Alternatives considered**: OpenTelemetry only (heavier for demo); print statements (rejected—constitution prefers structured logging).

## 5. Split deployment

**Decision**: Three deployable units for the demo: **(1)** API gateway (FastAPI), **(2)** prefill worker (HTTP/RPC internal endpoint or queue—start with **HTTP internal** for simplicity), **(3)** decode worker. **(4)** LMCache standalone process. Communication: REST or gRPC between gateway↔prefill↔decode as minimal viable; document host/ports in config.

**Rationale**: Satisfies independently runnable processes; simplest first step is HTTP + JSON job ids (internal correlation ids).

**Alternatives considered**: Single process with logical separation only (easier but weaker demo for US2).

## 6. Demo performance budgets (NFR-001)

**Decision**: Document in deployment materials (not SLA): single NVIDIA GPU class target, batch size 1, prompt ≤ 2k tokens equivalent, **TTFT** and **total latency** measured with a fixed script; report numbers in README/quickstart.

**Rationale**: Constitution requires numeric budgets; demo scope keeps targets modest.
