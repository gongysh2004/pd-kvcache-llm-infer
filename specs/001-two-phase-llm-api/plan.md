# Implementation Plan: Two-Phase LLM Inference Service (OpenAI-Compatible)

**Branch**: `001-two-phase-llm-api` | **Date**: 2026-04-01 | **Spec**: [spec.md](./spec.md)  
**Input**: Feature specification + planning notes: Python implementation, **FastAPI** (async where appropriate), controllable logging for **inference** and **cache** flows.

**Note**: This file is produced by `/speckit.plan`. Related artifacts: [research.md](./research.md), [data-model.md](./data-model.md), [contracts/openapi-chat-completions.yaml](./contracts/openapi-chat-completions.yaml), [quickstart.md](./quickstart.md).

## Summary

Deliver a **demo** text LLM inference platform with **OpenAI-compatible** `POST /v1/chat/completions` (non-stream + SSE), **explicit prefill and decode** phases implemented **in-repo** with **PyTorch + Transformers** (FR-009), **no vLLM/SGLang/TGI as execution engines**. Integrate **LMCache** for KV between stages using **standalone LMCache** plus a **project adapter** for serialized KV (see research). Provide **independently runnable** processes for prefill, decode, API gateway, and LMCache; ship **examples** and **switchable structured logging** for inference and cache paths.

## Technical Context

**Language/Version**: Python 3.11+ (3.12 recommended for LMCache wheel compatibility).  
**Primary Dependencies**: FastAPI, Uvicorn, PyTorch, `transformers`, `tokenizers`, `lmcache` (version pinned after spike), Pydantic v2.  
**Storage**: LMCache standalone service + in-memory/ephemeral job correlation; no relational DB for v1 demo.  
**Testing**: `pytest`, `httpx` AsyncClient for API tests; smoke script for SC-002.  
**Target Platform**: Linux + NVIDIA GPU (demo); CPU fallback optional and clearly “degraded”.  
**Project Type**: Multi-process backend service (gateway + workers) + cache service.  
**Performance Goals** (demo, not SLA): Batch size 1, prompt length ≤ ~2k tokens equivalent—document **TTFT** and **E2E latency** in README from a fixed benchmark script (NFR-001). Initial targets: TTFT **&lt; 5 s**, full reply **&lt; 60 s** for short generations on a single consumer/datacenter-class GPU (adjust after first measurement).  
**Constraints**: Trusted networks only (FR-008); no client auth; KV/cache keys **server-side** only (FR-006).  
**Scale/Scope**: Single-tenant demo; concurrency explicitly documented (e.g. serial per GPU or small queue).

## Constitution Check

*GATE: Satisfied for this design. Re-checked after Phase 1 artifacts.*

| Principle | Evidence in plan |
|-----------|------------------|
| Code Quality | Modular packages (`api`, `inference`, `cache`); lint/format in dev extras; phased PRs. |
| Testing Standards | Pytest for mapping/parsing; HTTP contract tests; smoke script; adapter tests for KV round-trip when LMCache integrated. |
| UX Consistency | OpenAI field names and error shape per [contracts/openapi-chat-completions.yaml](./contracts/openapi-chat-completions.yaml); streaming SSE conventions documented. |
| Performance | Numeric demo budgets above; measurement script in quickstart path. |
| Decision framework | FR-009 vs LMCache ecosystem tension resolved in [research.md](./research.md) (standalone LMCache + custom inference). |

*No waivers required; Complexity Tracking left empty.*

## Constitution Check (post-design)

Design artifacts align with spec FR-001–FR-009 and clarifications (no client cache keys; no auth; self-implemented inference). LMCache integration approach is validated as a **implementation spike** item in tasks, not assumed risk-free.

## Project Structure

### Documentation (this feature)

```text
specs/001-two-phase-llm-api/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── openapi-chat-completions.yaml
└── tasks.md          # from /speckit.tasks (not created here)
```

### Source Code (repository root)

```text
pyproject.toml
README.md
src/testvllm/
├── __init__.py
├── config.py                 # env-based settings (ports, model path, log flags)
├── logging_conf.py         # hierarchical loggers, LOG_INFERENCE / LOG_CACHE switches
├── api/
│   ├── __init__.py
│   ├── app.py                # FastAPI factory
│   ├── routes_chat.py      # /v1/chat/completions, /v1/models
│   └── schemas.py          # Pydantic request/response (OpenAI subset)
├── inference/
│   ├── __init__.py
│   ├── model_loader.py     # AutoModelForCausalLM from local path
│   ├── prefill.py          # prompt forward, KV extraction
│   ├── decode.py           # autoregressive loop
│   └── sampling.py         # temperature, stop sequences
├── cache/
│   ├── __init__.py
│   └── lmcache_adapter.py  # store/load past_key_values via LMCache standalone protocol
├── workers/
│   ├── __init__.py
│   ├── prefill_service.py  # optional FastAPI sub-app or internal routes
│   └── decode_service.py
└── jobs/
    └── correlation.py      # internal_job_id, public id
examples/
├── curl_chat.sh
└── docker-compose.demo.yml # optional: gateway + prefill + decode + lmcache
tests/
├── contract/
│   └── test_chat_completions.py
├── integration/
│   └── test_end_to_end.py
└── unit/
    ├── test_schemas.py
    └── test_correlation.py
```

**Structure Decision**: Single Python package `testvllm` under `src/` with clear split between **API**, **inference**, **cache adapter**, and **workers**. Examples live at repo root `examples/`. Tests mirror constitution levels (unit + contract HTTP + integration smoke).

## Complexity Tracking

> No constitution violations requiring justification.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| — | — | — |

---

## Phase 0 — Research outcomes

Captured in [research.md](./research.md). All former “NEEDS CLARIFICATION” items for this demo are resolved at planning level; remaining **unknown** is **LMCache tensor wire format** for the chosen version—tracked as **implementation spike** (first task in `/speckit.tasks`).

## Phase 1 — Design artifacts

| Artifact | Path |
|----------|------|
| Data model | [data-model.md](./data-model.md) |
| Public contract | [contracts/openapi-chat-completions.yaml](./contracts/openapi-chat-completions.yaml) |
| Operator quickstart | [quickstart.md](./quickstart.md) |

## Logging (user requirement)

- **Loggers**: `testvllm.inference` (prefill/decode phases, timing), `testvllm.cache` (LMCache get/put, hit/miss), `testvllm.api` (request/response metadata without secrets).
- **Controls**: Environment variables e.g. `LOG_LEVEL` (default INFO), `LOG_INFERENCE=1`, `LOG_CACHE=1`, optional `LOG_DECODE_STEPS=1` to avoid per-token spam by default.
- **Correlation**: Include `public_request_id` / `internal_job_id` on every inference and cache line for demo traces (SC-003, SC-004).

## FastAPI async strategy

- **Async**: Route handlers, streaming iterators, client calls to prefill/decode HTTP peers.
- **Sync GPU work**: Run `prefill`/`decode` torch code in `asyncio.to_thread()` or dedicated executor to keep the event loop responsive during heavy forwards.

## Next step

Run **`/speckit.tasks`** to break this plan into implementation tasks.
