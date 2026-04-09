---
description: "Task list for 001-two-phase-llm-api — OpenAI-compatible two-phase LLM inference (Python/FastAPI)"
---

# Tasks: Two-Phase LLM Inference Service (OpenAI-Compatible)

**Input**: Design documents from `/root/testvllm/specs/001-two-phase-llm-api/`  
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/openapi-chat-completions.yaml](./contracts/openapi-chat-completions.yaml)

**Tests**: Required per `.specify/memory/constitution.md` (unit, contract HTTP, integration/smoke where feasible). GPU-heavy tests may use `pytest.mark.gpu` skip when CUDA unavailable—document in test module.

**Organization**: Phases follow spec user-story priorities (P1→P4). Paths use `src/testvllm/` and `tests/` at repository root per [plan.md](./plan.md).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no unmet dependencies)
- **[Story]**: [US1]…[US4] for user-story phases only

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Repository layout, packaging, static quality gates.

- [x] T001 Create package layout: `src/testvllm/__init__.py`, `src/testvllm/api/__init__.py`, `src/testvllm/inference/__init__.py`, `src/testvllm/cache/__init__.py`, `src/testvllm/workers/__init__.py`, `src/testvllm/jobs/__init__.py`, `tests/unit/__init__.py`, `tests/contract/__init__.py`, `tests/integration/__init__.py`, `examples/.gitkeep` per plan.md
- [x] T002 Add `pyproject.toml` at repository root with setuptools package `testvllm` (src layout), runtime deps: `fastapi`, `uvicorn[standard]`, `torch`, `transformers`, `tokenizers`, `pydantic>=2`, `httpx`, `python-dotenv`; dev deps: `pytest`, `pytest-asyncio`, `ruff`
- [x] T003 [P] Add `ruff` configuration (in `pyproject.toml` or `ruff.toml`) and `tool.pytest.ini_options` for `asyncio_mode=auto`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: LMCache spike note, config/logging/correlation, core inference primitives, Pydantic schemas—**required before** gateway routes and workers.

**⚠️ CRITICAL**: No user story integration is complete until this phase delivers runnable prefill+decode in library form (callable from tests with a real or mocked model).

- [x] T004 Document LMCache standalone + tensor wire-format spike outcomes in `specs/001-two-phase-llm-api/notes/lmcache-spike.md` (version pin target, serialize strategy for `past_key_values`, failure modes)—unblocks cache adapter
- [x] T005 Implement `src/testvllm/config.py` loading `MODEL_PATH`, gateway/worker URLs, ports, `LOG_LEVEL`, `LOG_INFERENCE`, `LOG_CACHE`, `LOG_DECODE_STEPS` from environment with documented defaults
- [x] T006 Implement `src/testvllm/logging_conf.py` configuring hierarchical loggers `testvllm.inference`, `testvllm.cache`, `testvllm.api` per plan.md
- [x] T007 Implement `src/testvllm/jobs/correlation.py` generating `public_request_id` (OpenAI `id`) and `internal_job_id` linking stages; no client-visible cache fields
- [x] T008 [P] Add unit tests in `tests/unit/test_correlation.py` for id format and uniqueness
- [x] T009 Implement `src/testvllm/inference/model_loader.py` to load `AutoModelForCausalLM` and tokenizer from local directory (e.g. `/opt/data/model_scope/Qwen/Qwen3-4B`) with dtype/device from config
- [x] T010 Implement `src/testvllm/inference/sampling.py` for temperature sampling and stop-sequence checks (pure Python / torch, demo scope)
- [x] T011 Implement `src/testvllm/inference/prefill.py` (prompt forward, `use_cache=True`, return `past_key_values` + prompt token count)
- [x] T012 Implement `src/testvllm/inference/decode.py` autoregressive loop consuming `past_key_values` until EOS/max_tokens/stop (FR-009: no vLLM engine)
- [x] T013 Implement `src/testvllm/api/schemas.py` matching `contracts/openapi-chat-completions.yaml` subset (request validation, response/chunk models, error body)
- [x] T014 [P] Add unit tests in `tests/unit/test_schemas.py` for valid/invalid chat payloads

**Checkpoint**: Inference functions callable; schemas validated—proceed to US1 HTTP layer.

---

## Phase 3: User Story 1 — Chat completions via OpenAI-compatible API (Priority: P1) 🎯 MVP

**Goal**: `POST /v1/chat/completions` non-stream and SSE stream; `GET /v1/models`; structured errors—**single-process** path (in-thread prefill+decode) acceptable for this story per spec independent test.

**Independent Test**: `curl` or httpx against gateway returns OpenAI-shaped JSON/SSE; invalid body yields 422/400 with structured error.

### Tests for User Story 1

- [x] T015 [P] [US1] Add contract tests in `tests/contract/test_chat_completions.py`: validation errors for empty `messages`; successful 200 shape with mocked inference backend (dependency-inject or monkeypatch `run_completion` to avoid GPU in CI)
- [x] T016 [US1] Add `tests/integration/test_gateway_smoke.py` optional GPU smoke (marked `@pytest.mark.gpu`) calling real model path when `MODEL_PATH` set—skip otherwise

### Implementation for User Story 1

- [x] T017 [US1] Implement `src/testvllm/api/app.py` exporting FastAPI factory `create_app()` with lifespan hooks if needed for model singleton
- [x] T018 [US1] Implement `src/testvllm/api/routes_chat.py`: `POST /v1/chat/completions` **non-streaming** using `asyncio.to_thread` (or executor) wrapping prefill+decode pipeline; map chat messages to model prompt format for Qwen
- [x] T019 [US1] Extend `src/testvllm/api/routes_chat.py`: **streaming** (`stream=true`) using SSE consistent with OpenAI chunk shape; log `public_request_id` / `internal_job_id` on `testvllm.api`
- [x] T020 [US1] Implement `GET /v1/models` returning configured model id list per data-model.md
- [x] T021 [US1] Add inference-phase logging under `testvllm.inference` for prefill start/end and decode summary controlled by `LOG_INFERENCE` / `LOG_DECODE_STEPS`

**Checkpoint**: MVP complete—OpenAI client can point at this service for chat (single process).

---

## Phase 4: User Story 2 — Separately deployable prefill and decode (Priority: P2)

**Goal**: Runnable **prefill** and **decode** processes (separate FastAPI apps or CLIs) plus gateway mode that chains them over HTTP; clear errors when a stage is down (spec US2).

**Independent Test**: Start prefill-only and decode-only with health checks; gateway configured with URLs completes one request; stop one worker and observe explicit failure.

### Tests for User Story 2

- [x] T022 [P] [US2] Add `tests/integration/test_split_workers.py` using `httpx` against in-process ASGI apps for prefill/decode with mocked inference (no GPU) verifying call order and error when peer URL invalid

### Implementation for User Story 2

- [x] T023 [US2] Implement `src/testvllm/workers/prefill_service.py`: internal endpoint accepting prompt/job context, returning serialized KV handle + metadata for decode
- [x] T024 [US2] Implement `src/testvllm/workers/decode_service.py`: internal endpoint accepting KV handle + generation params, returning tokens/text stream
- [x] T025 [US2] Extend `src/testvllm/config.py` and `src/testvllm/api/routes_chat.py` with **split mode**: env flags `PREFILL_URL`, `DECODE_URL` routing gateway to workers; retain single-process mode when unset
- [x] T026 [US2] Add `uvicorn` entrypoint documentation in `README.md` for three processes (gateway, prefill worker, decode worker) with example ports

**Checkpoint**: Operators can demo independent prefill/decode deployments.

---

## Phase 5: User Story 3 — LMCache-backed KV between stages (Priority: P3)

**Goal**: Prefill **stores** KV; decode **loads** KV via LMCache standalone + project adapter (FR-004, FR-006); hit/miss behavior documented (spec SC-004).

**Independent Test**: Logs show cache store/load with same `internal_job_id`; documented steps for hit vs miss scenarios.

### Tests for User Story 3

- [x] T027 [P] [US3] Add `tests/unit/test_lmcache_adapter.py` for tensor round-trip using CPU tensors and mocked LMCache client **or** skip markers if LMCache requires GPU—document in file

### Implementation for User Story 3

- [x] T028 [US3] Implement `src/testvllm/cache/lmcache_adapter.py` per `notes/lmcache-spike.md` to store/load `past_key_values` blobs with server-side `cache_key` derived from `internal_job_id`
- [x] T029 [US3] Integrate adapter into prefill worker (after prefill) and decode worker (before decode) in `src/testvllm/workers/prefill_service.py` and `src/testvllm/workers/decode_service.py`
- [x] T030 [US3] Add cache flow logging on `testvllm.cache` controlled by `LOG_CACHE` (hit/miss, store ok/fail)
- [x] T031 [US3] Update `README.md` with LMCache standalone start command, version pin, and compose networking notes aligned with quickstart.md

**Checkpoint**: LMCache visible in demo traces; FR-004 satisfied for documented flows.

---

## Phase 6: User Story 4 — Runnable usage examples (Priority: P4)

**Goal**: Examples and smoke automation for SC-002 and onboarding (spec US4).

**Independent Test**: Follow `examples/` + README from clean venv; `scripts/smoke_chat.py` exits 0 on happy path.

### Implementation for User Story 4

- [x] T032 [US4] Add `examples/curl_chat.sh` for non-stream and stream calls against default gateway port
- [x] T033 [US4] Add `examples/docker-compose.demo.yml` orchestrating gateway, prefill, decode, and LMCache standalone (ports/config volumes illustrative)
- [x] T034 [US4] Add `scripts/smoke_chat.py` (httpx) asserting HTTP 200 and non-empty completion—wire into CI or document manual run for SC-002
- [x] T035 [US4] Refresh `specs/001-two-phase-llm-api/quickstart.md` and root `README.md` to match final commands and env vars

**Checkpoint**: New integrator can reproduce demo per SC-001/SC-002 intent.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Performance documentation, security warning, final validation.

- [x] T036 [P] Add `scripts/benchmark_latency.py` (or document `curl` timing) recording TTFT/E2E for NFR-001 demo numbers in README
- [x] T037 [P] Add prominent **trusted network only** warning (FR-008) in `README.md`
- [x] T038 Run `ruff check .`, `ruff format .`, and `pytest` from repo root; fix issues

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)** → no dependencies.
- **Phase 2 (Foundational)** → depends on Phase 1; **blocks** all user stories.
- **Phase 3 (US1)** → depends on Phase 2.
- **Phase 4 (US2)** → depends on Phase 3 (reuses inference + routes patterns).
- **Phase 5 (US3)** → depends on Phase 4 split workers (adapter sits on worker path); minimum depends on Phase 2 if integrating LMCache only in single-process first—**preferred order**: complete US2 then US3.
- **Phase 6 (US4)** → depends on Phase 3 at minimum; full demo depends on Phases 5–6 completion.
- **Phase 7** → after feature-complete paths for intended release.

### User Story Dependencies

- **US1 (P1)**: After Foundational only.
- **US2 (P2)**: Extends US1 gateway/inference.
- **US3 (P3)**: Extends US2 worker boundaries (KV crosses processes).
- **US4 (P4)**: Documents and scripts for whatever ships in US1–US3.

### Parallel Opportunities

- T003 after T002; T008, T014 after T007/T013 respectively; T015 parallel with T016 prep; T022 parallel with doc tasks; T036–T037 parallel; unit tests [P] where marked.

---

## Parallel Example: User Story 1 Tests

```bash
# After T017 exists, run contract tests while implementing streaming:
pytest tests/contract/test_chat_completions.py -q
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phases 1–2.
2. Complete Phase 3 (US1)—single-process gateway with real prefill/decode.
3. **STOP and VALIDATE**: curl + contract tests green.

### Incremental Delivery

1. US1 → demo-able OpenAI-compatible endpoint.
2. US2 → split processes for architecture demo.
3. US3 → LMCache KV persistence between stages.
4. US4 → examples + smoke + compose.

---

## Summary

| Metric | Value |
|--------|-------|
| **Total tasks** | 38 |
| **US1** | T015–T021 (7) |
| **US2** | T022–T026 (5) |
| **US3** | T027–T031 (5) |
| **US4** | T032–T035 (4) |
| **Setup + Foundational + Polish** | T001–T014, T036–T038 (17) |

**Suggested MVP scope**: Complete through **T021** (Phase 3 checkpoint).

**Independent test criteria**: Listed per phase **Independent Test** paragraphs above.
