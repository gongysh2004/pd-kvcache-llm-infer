# Feature Specification: Two-Phase LLM Inference Service (OpenAI-Compatible)

**Feature Branch**: `001-two-phase-llm-api`  
**Created**: 2026-04-01  
**Status**: Draft  
**Input**: User description: "开发一个文本大语言模型推理服务平台。它提供兼容的OpenAI API v1/chat/completions 接口，分为明显的prefill和decode阶段，支持lmcache kv cache。这个阶段主要用于demo，体现独立的两阶段，两阶段可以独立部署和运行。提供使用example"

**Constitution**: Non-functional expectations (code quality, testing depth, UX consistency, performance) MUST follow `.specify/memory/constitution.md`. Call out any feature-specific budgets, accessibility needs, or testing exemptions explicitly in Requirements or Success Criteria.

## Clarifications

### Session 2026-04-01

- Q: What is the default authentication model for the HTTP API in this demo release? → A: No authentication; service is intended only for trusted local/demo networks (Option A).
- Q: How do prefill and decode correlate for KV / LMCache—does the client pass cache keys? → A: **No.** Clients use only the standard OpenAI-shaped `chat/completions` request; **prefill and decode (and any gateway)** derive and use LMCache keys **internally**. Operators may inspect internal correlation via documentation, logs, or traces—**not** via extra client request fields.
- Q: Use mature inference servers (vLLM, etc.) or implement inference in-house? → A: **Self-implemented** generation loop (prefill/decode, KV) for teaching clarity; **do not** use vLLM, SGLang, TGI, or similar as the **execution engine** for this release (see FR-009).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Chat completions via OpenAI-compatible API (Priority: P1)

An API integrator (developer or automation) sends a multi-turn chat request to the service using the same request and response conventions as OpenAI’s `v1/chat/completions` so existing clients or scripts can be pointed at this service with minimal changes.

**Why this priority**: Without a compatible chat completions experience, the platform does not deliver its primary integration value.

**Independent Test**: Send a non-streaming and a streaming chat completion request with sample messages; verify responses follow the expected message shape and finish reasons. Delivers a working “talk to the model” path without requiring two-phase deployment.

**Acceptance Scenarios**:

1. **Given** a valid model identifier and a list of chat messages, **When** the integrator calls the chat completions endpoint with streaming disabled, **Then** the service returns a completion payload consistent with OpenAI-compatible chat completions (role, content, usage fields as applicable).
2. **Given** the same, **When** the integrator requests streaming output, **Then** the service emits incremental chunks until the completion finishes with a clear end-of-stream signal.
3. **Given** an invalid request (e.g., empty message list where not allowed), **When** the integrator calls the endpoint, **Then** the service returns a structured error that an API client can interpret.

---

### User Story 2 - Separately deployable prefill and decode (Priority: P2)

An operator or demo presenter runs **prefill** (prompt processing / KV preparation) and **decode** (token generation) as distinct runnable units so the two stages are visible and can be deployed and scaled independently for demonstration purposes.

**Why this priority**: The feature explicitly targets a demo that proves a two-stage pipeline, not only a single opaque server.

**Independent Test**: Start only the prefill unit and verify it accepts work appropriate to that stage; start only the decode unit and verify it accepts work appropriate to that stage; run both and verify an end-to-end completion still succeeds. Delivers demonstrable separation without requiring LMCache first.

**Acceptance Scenarios**:

1. **Given** deployment artifacts for prefill and decode, **When** each is started with documented configuration, **Then** each stage can run in a separate process or container without sharing an address space.
2. **Given** both stages are running, **When** a chat completion is requested through the gateway or documented entrypoint, **Then** prefill work completes before decode proceeds for that request (order visible in logs or traces provided for demo).
3. **Given** one stage is stopped, **When** a request is made, **Then** the system fails with a clear error indicating which stage is unavailable (no silent hang beyond a documented timeout).

---

### User Story 3 - LMCache-backed KV cache between stages (Priority: P3)

The platform stores and retrieves key-value cache material between the prefill and decode stages using LMCache so repeated or continued generation can reuse prior computation when the demo scenario requires it.

**Why this priority**: KV reuse across stages is a core part of the requested architecture and differentiates the demo from a naive single-box inference.

**Independent Test**: Run a scenario where prefill populates cache and decode consumes it; repeat with a cache miss path documented. Delivers measurable cache behavior without requiring full production load.

**Acceptance Scenarios**:

1. **Given** a request that completes prefill, **When** decode runs for the same logical chat completion, **Then** KV material is read from LMCache using **server-side** keys and correlation established by prefill/decode (the client does not supply cache keys or LMCache identifiers).
2. **Given** cache storage is unavailable or misses, **When** decode runs, **Then** behavior is defined (e.g., full recompute or controlled failure) and documented so the demo remains deterministic.

---

### User Story 4 - Runnable usage examples (Priority: P4)

A new integrator follows shipped examples (commands or minimal scripts) to obtain a first successful completion against the service.

**Why this priority**: Demo value depends on others reproducing the setup quickly.

**Independent Test**: Follow the example from a clean environment per README; verify at least one streaming and one non-streaming call succeeds. Delivers onboarding without reading internal design docs.

**Acceptance Scenarios**:

1. **Given** the repository or release bundle, **When** the integrator runs the documented example steps, **Then** they receive a successful chat completion response.
2. **Given** the two-phase layout, **When** the integrator follows the “split deployment” example, **Then** they can start prefill and decode per instructions and complete a request.

---

### Edge Cases

- Very long prompts or max-token settings: service enforces documented limits and returns errors when exceeded.
- Concurrent requests: behavior is defined for demo scope (e.g., best-effort fairness or serial per model) and documented.
- Client disconnects during streaming: server stops or completes according to documented semantics without resource leaks in the demo environment.
- Cache inconsistency or version skew between prefill and decode: detected or documented fallback behavior.
- Model or backend unavailable: clear error, no empty success responses.
- Service reachable on a network without perimeter controls: **out of scope** for this release; operators MUST rely on documentation warnings and external controls if exposure beyond trusted demo networks is ever required.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST expose an HTTP API that implements chat completions behavior aligned with OpenAI `v1/chat/completions` for request/response fields that this release claims to support (document any intentional subset).
- **FR-002**: The system MUST support both non-streaming and streaming chat completions for supported clients, unless explicitly documented as out of scope for the initial demo.
- **FR-003**: The system MUST separate **prefill** and **decode** into identifiable stages that can be packaged and deployed independently.
- **FR-004**: The system MUST integrate **LMCache** for KV cache storage and retrieval between prefill and decode for the demo flows described in documentation.
- **FR-005**: The system MUST ship runnable **examples** (e.g., shell commands, small scripts, or compose definitions) that demonstrate calling the API and, separately, running two-phase deployment.
- **FR-006**: **Cache keys and LMCache identifiers MUST be managed entirely inside the service** (gateway, prefill, decode). The public HTTP API MUST remain standard OpenAI-compatible `chat/completions` with **no** required fields for clients to pass cache keys. Documentation MUST explain **internal** correlation (for operators and debugging), not client-supplied cache tokens.
- **FR-007**: The system MUST return errors for unsupported operations or misconfiguration in a form consistent with the chosen API conventions (structured error body or status codes as documented).
- **FR-008**: The HTTP API in this release MUST NOT require client authentication. Documentation MUST state that deployments are intended for **trusted local or demo networks** and that exposing the service on untrusted networks without additional controls is out of scope for this release.
- **FR-009**: **Token generation MUST be implemented in this project** via an explicit **prefill** pass and **decode** loop (e.g., PyTorch + Transformers or equivalent libraries loading Hugging Face–compatible weights). The system MUST **NOT** delegate inference execution to **vLLM, SGLang, Text Generation Inference (TGI), or other packaged inference servers** as the engine for this demo release. Using **library primitives** (PyTorch, Transformers, tokenizers) is allowed; embedding those servers as the runtime is **out of scope**.

### Key Entities *(include if feature involves data)*

- **Chat completion request**: Model id, messages, generation parameters (temperature, max tokens, stop sequences, stream flag); optional fields only where consistent with the supported OpenAI-compatible surface—**no** LMCache or KV cache key fields on the public API.
- **Completion response / chunk**: Delta or full message content, finish reason, usage summary when applicable.
- **Prefill job / outcome**: Input context and outputs required by decode (including references to cached KV as defined by the implementation).
- **Decode job / outcome**: Stream or final text segments until completion.
- **KV cache record (internal)**: Server-side association between LMCache keys, prefill output, and decode consumption—**opaque to API clients**.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: At least **90%** of trial integrators in internal or pilot testing complete a **first successful non-streaming** chat completion using only the published example steps, without support escalation (sample size ≥ 5 for demo scope).
- **SC-002**: **100%** of documented “happy path” example runs in CI or a scripted smoke check complete with a valid completion payload (automated gate for releases).
- **SC-003**: Operators can bring up **prefill-only** and **decode-only** deployments following documentation and demonstrate a **labeled** prefill-then-decode trace or log sequence for a single request in under **30 minutes** from clean checkout (demo rehearsal target).
- **SC-004**: A **cache hit** scenario (reuse of KV via LMCache between stages) and a **cache miss** scenario are each reproducible using documented steps, with outcomes verifiable from logs or metrics provided for the demo.

### Non-functional (demo scope)

- **NFR-001**: For the reference demo workload (documented prompt length and concurrency), time-to-first-token and end-to-end latency are measured and reported in the demo materials; numeric budgets are **demo-quality** (not production SLA) and listed in the implementation plan.

## Assumptions

- Primary users are **developers and operators** integrating or demoing the service; end-user consumers interact only via integrators’ applications.
- **Demo scope** is prioritized over full production hardening (security hardening, multi-tenant isolation, and extreme scale) unless explicitly added later.
- **Model weights** (e.g., a local Hugging Face–style directory such as `/opt/data/model_scope/Qwen/Qwen3-4B`) and **GPU drivers** are configured at deployment time. **Inference execution is first-party code** (see **FR-009**): prefill/decode and KV handling are implemented in-repo for transparency, not outsourced to vLLM/SGLang/TGI-class servers.
- **Authentication** for the HTTP API is **absent by design** for this demo release; integrators assume **trusted local or demo networks**. API keys, OAuth, or mutual TLS are **out of scope** unless added by a follow-up feature.
- **LMCache** is used as the KV cache mechanism named by stakeholders; compatibility follows LMCache’s supported deployment modes for the chosen version. **Key derivation and storage are internal** to the serving stack; clients interact only via the documented HTTP chat API.
