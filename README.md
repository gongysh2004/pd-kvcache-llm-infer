# testvllm

OpenAI-compatible `POST /v1/chat/completions` demo with **explicit prefill + decode** (PyTorch + Transformers, no vLLM engine). KV between workers uses a **file-backed adapter** compatible with LMCache follow-up (`specs/001-two-phase-llm-api/notes/lmcache-spike.md`).

## Security (FR-008)

**Deploy only on trusted local or lab networks.** This release has **no API authentication** and is not hardened for public internet exposure.

## Environment

- Python **3.11+** (`.venv` may use 3.13).
- `MODEL_PATH`: directory with Hugging Face–style weights (e.g. Qwen3).
- `KV_STORAGE_DIR`: shared directory for prefill→decode tensor files (default `/tmp/testvllm_kv`).

PyPI defaults to the **Tsinghua mirror** via `[tool.uv.index]` in `pyproject.toml`.

```bash
uv pip install -e ".[dev]"
# or: pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -e ".[dev]"
```

## Single-process gateway (simplest)

```bash
export MODEL_PATH=/opt/data/model_scope/Qwen/Qwen3-4B
export MODEL_ID=qwen3-4b
uvicorn testvllm.main:app --host 0.0.0.0 --port 8000
```

- Streaming SSE: `stream: true` (not available when using split workers below).
- Logs: `LOG_INFERENCE=1`, `LOG_CACHE=1`, `LOG_DECODE_STEPS=1`.

## Split workers (prefill / decode)

Use the **same** `MODEL_PATH` and **same** `KV_STORAGE_DIR` on all processes (shared volume in Docker).

```bash
# Terminal 1 — prefill
uvicorn testvllm.workers.prefill_service:create_prefill_app --factory --host 0.0.0.0 --port 8001

# Terminal 2 — decode
uvicorn testvllm.workers.decode_service:create_decode_app --factory --host 0.0.0.0 --port 8002

# Terminal 3 — gateway
export PREFILL_URL=http://127.0.0.1:8001
export DECODE_URL=http://127.0.0.1:8002
# MODEL_PATH unset on gateway is OK in split mode
uvicorn testvllm.main:app --host 0.0.0.0 --port 8000
```

Split mode requires **non-streaming** requests (`stream: false`).

## Examples & smoke

```bash
bash examples/curl_chat.sh
python scripts/smoke_chat.py   # optional: SMOKE_URL, SMOKE_MODEL
python scripts/benchmark_latency.py
```

Docker illustration: `examples/docker-compose.demo.yml` (adjust mounts and images).

## Docs

- Spec / plan / tasks: `specs/001-two-phase-llm-api/`

## Integration web zhipu

```
cd /root/testvllm/src
ZAI_BEARER_TOKEN='你的BearerToken(optional)' \
ZAI_PROXY_ENABLED=1 \
ZAI_SIGNATURE_IMPL=bundle \
ZAI_X_FE_VERSION=prod-fe-1.1.6 \
/root/testvllm/.venv/bin/uvicorn testvllm.main:app --host 0.0.0.0 --port 8000

```

```
export ZAI_BEARER_TOKEN="$(curl -sS 'https://chat.z.ai/api/v1/auths/' -H 'Accept: application/json' -H 'Accept-Language: zh-CN' -H 'Connection: keep-alive' -H 'Content-Type: application/json' | jq -r .token)"

curl -sS "http://127.0.0.1:8000/v1/chat/completions"   -H "Content-Type: application/json" \
   -H "Authorization: Bearer $ZAI_BEARER_TOKEN" \
   -d '{
    "model": "GLM-5v-Turbo",
    "stream":false,
    "messages": [{"role": "user", "content": "用一句话介绍你自己"}],
    "max_tokens": 256,
    "temperature": 0.7
  }' | jq .
```


```
   curl -sS "http://127.0.0.1:8000/v1/chat/completions"   -H "Content-Type: application/json"  \
   -H "Authorization: Bearer $ZAI_BEARER_TOKEN" \
   -d '{
    "model": "GLM-5v-Turbo",
    "stream":true,
    "messages": [{"role": "user", "content": "用一句话介绍你自己"}],
    "max_tokens": 256,
    "temperature": 0.7
  }'
```