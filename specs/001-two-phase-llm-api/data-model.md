# Data Model: Two-Phase LLM Inference Service

**Feature**: `001-two-phase-llm-api`  
**Date**: 2026-04-01

## External (OpenAI-shaped, public API)

Aligned with spec: no LMCache fields on the public surface.

### ChatCompletionRequest (subset)

| Field | Type | Notes |
|-------|------|--------|
| `model` | string | Must match server-configured model id (e.g. alias for local path). |
| `messages` | array | `{role, content}` items; system/user/assistant as supported. |
| `max_tokens` | int, optional | Generation cap; server may enforce upper bound. |
| `temperature` | float, optional | Default documented. |
| `stream` | bool, optional | If true, SSE-style chunks. |
| `stop` | string \| array, optional | Stop sequences. |

### ChatCompletionResponse / Stream chunk

| Field | Type | Notes |
|-------|------|--------|
| `id` | string | Correlation id returned to client (OpenAI-like). |
| `choices` | array | `message` or `delta`, `finish_reason`. |
| `usage` | object | `prompt_tokens`, `completion_tokens` when available. |

---

## Internal entities

### InternalRequestContext

| Field | Type | Notes |
|-------|------|--------|
| `public_request_id` | string (UUID) | Returned as `id` in responses; trace correlation. |
| `internal_job_id` | string | Links prefill → decode → LMCache; **never** exposed as a required client field. |
| `model_id` | string | Resolved model config. |
| `messages` | normalized chat list | After tokenization prep. |

### PrefillResult

| Field | Type | Notes |
|-------|------|--------|
| `internal_job_id` | string | Same as context. |
| `prompt_token_count` | int | For usage / logs. |
| `kv_handle` | opaque | Reference for LMCache (or in-memory handoff in single-process mode). |
| `past_key_values_ref` | implementation | Serialized pointer or LMCache key—**opaque to HTTP client**. |

### DecodeResult

| Field | Type | Notes |
|-------|------|--------|
| `internal_job_id` | string | Matches prefill. |
| `generated_token_ids` | list[int] | Until stop/EOS/max_tokens. |
| `finish_reason` | string | `stop`, `length`, `error`, etc. |

### KVCacheRecord (internal)

| Field | Type | Notes |
|-------|------|--------|
| `cache_key` | string | Server-generated; maps to LMCache storage. |
| `model_revision` | string | Optional; detect skew between prefill/decode. |
| `tensor_meta` | object | Dtype, shapes, layer count—for validation on load. |

---

## State transitions (logical)

1. **Request accepted** → validate → allocate `internal_job_id`.
2. **Prefill** → compute KV → **store** in LMCache (or fail fast).
3. **Decode** → **load** KV → autoregressive steps → stream/return completion.
4. **Terminal** → release ephemeral resources; cache retention per LMCache policy.

## Validation rules

- `messages` non-empty after server rules.
- `max_tokens` within server cap.
- `internal_job_id` required for decode stage RPC after prefill in split mode.
