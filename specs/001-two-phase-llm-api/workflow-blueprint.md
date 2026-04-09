# testvllm 工作流蓝图（Project Workflow Blueprint）

**生成方式**: `/project-workflow-analysis-blueprint-generator`  
**配置**: `PROJECT_TYPE` / `ENTRY_POINT` / `PERSISTENCE_TYPE` / `ARCHITECTURE_PATTERN` 均为 Auto-detect；`WORKFLOW_COUNT=3`；`DETAIL_LEVEL=Standard`；工作流说明中含 **Mermaid** 图；`INCLUDE_TEST_PATTERNS=false`（未展开第 9 节）。

---

## 初始检测（Initial detection）

| 维度 | 结论 |
|------|------|
| **PROJECT_TYPE** | Python 3.11+；FastAPI、Uvicorn；PyTorch、Hugging Face `transformers`；Pydantic v2。 |
| **ENTRY_POINT** | HTTP API：`/v1/chat/completions`、`/v1/models`；拆分模式下内部 `POST /v1/internal/prefill`、`POST /v1/internal/decode`。 |
| **PERSISTENCE_TYPE** | 文件系统：`<KV_STORAGE_DIR>/{internal_job_id}.pt` 序列化 KV（`KVAdapter`、`kv_tensor_store`）；无关系型数据库。 |
| **ARCHITECTURE_PATTERN** | 分层：API 路由 → 编排（`runner` 或网关 HTTP 串联）→ `prefill` / `decode` 推理 → 可选文件 KV；非严格 CQRS。 |

### 网关请求路由（总览）

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'primaryColor': '#e0f2fe',
    'primaryTextColor': '#0c4a6e',
    'primaryBorderColor': '#0369a1',
    'secondaryColor': '#fef9c3',
    'secondaryTextColor': '#713f12',
    'secondaryBorderColor': '#ca8a04',
    'tertiaryColor': '#f1f5f9',
    'lineColor': '#1e293b',
    'textColor': '#0f172a',
    'fontSize': '15px',
    'fontFamily': 'ui-sans-serif, system-ui, sans-serif'
  },
  'flowchart': {
    'curve': 'basis',
    'padding': 14,
    'nodeSpacing': 52,
    'rankSpacing': 58,
    'htmlLabels': true,
    'useMaxWidth': true
  }
}}%%
flowchart TD
    A([POST /v1/chat/completions]) --> B{PREFILL_URL 与 DECODE_URL<br/>均已配置?}
    B -->|是| C{stream?}
    C -->|是| D[/HTTP 400 · split 模式不支持流式/]
    C -->|否| E[/split：_split_mode_completion<br/>Prefill HTTP → Decode HTTP/]
    B -->|否| F{app.state.model_bundle<br/>存在?}
    F -->|否| G[/HTTP 503 · Model not loaded/]
    F -->|是| H{stream?}
    H -->|是| I[/SSE：_streaming_response/]
    H -->|否| J[/asyncio.to_thread · run_chat_completion/]

    classDef entry fill:#e0f2fe,stroke:#0369a1,stroke-width:3px,color:#0c4a6e
    classDef decision fill:#fef9c3,stroke:#ca8a04,stroke-width:3px,color:#713f12
    classDef split fill:#ede9fe,stroke:#6d28d9,stroke-width:3px,color:#4c1d95
    classDef stream fill:#d1fae5,stroke:#047857,stroke-width:3px,color:#064e3b
    classDef sync fill:#cffafe,stroke:#0e7490,stroke-width:3px,color:#134e4a
    classDef err fill:#fee2e2,stroke:#b91c1c,stroke-width:3px,color:#7f1d1d

    class A entry
    class B,C,F,H decision
    class D,G err
    class E split
    class I stream
    class J sync

    linkStyle default stroke:#334155,stroke-width:2.5px
```

**源码锚点**: `src/testvllm/api/routes_chat.py`（`chat_completions`）、`src/testvllm/main.py`（`lifespan` 中是否加载本地模型）。

---

## 工作流 1：单进程 — 非流式 Chat Completion

### 1. 概述

| 项 | 说明 |
|----|------|
| **名称** | 单进程两阶段推理（Prefill → Decode）非流式 |
| **目的** | 同一进程加载模型，返回 OpenAI 兼容的完整 JSON |
| **触发** | `stream=false`（或未启用流式），且未同时配置 `PREFILL_URL` 与 `DECODE_URL`，且网关已加载 `MODEL_PATH` |
| **主要路径** | `src/testvllm/main.py`、`src/testvllm/api/routes_chat.py`、`src/testvllm/inference/runner.py`、`src/testvllm/inference/prefill.py`、`src/testvllm/inference/decode.py`、`src/testvllm/inference/prompt_build.py`、`src/testvllm/inference/model_loader.py`、`src/testvllm/jobs/correlation.py` |

### 2. 入口（API）

- **路由**: `chat_completions` → `asyncio.to_thread(_run)`，` _run` 调用 `run_chat_completion(...)`。
- **请求体**: `ChatCompletionRequest`（Pydantic）。
- **鉴权**: 无。

### 3. 服务层

- **依赖**: `get_settings()`；`ModelBundle` 来自 `request.app.state.model_bundle`。
- **关联 ID**: `new_public_request_id()` → 响应 `id`；`new_internal_job_id()` → 日志前缀 `[job_id]`。

### 4. 数据映射

- `body.messages` → `list[dict]` → `messages_to_prompt_text` → tokenize → `prefill_prompt` → `generate_tokens` → 组装 `ChatCompletionResponse`。

### 5. 数据访问

- 无外部持久化；KV 仅在内存中传递。

### 6. 响应

- `ChatCompletionResponse`：`choices[0].message.content`、`usage`（prompt/completion tokens）。

### 7. 错误处理

- 无模型：`get_bundle` → HTTP 503。

### 8. 异步

- 推理在 **线程池**（`asyncio.to_thread`），避免阻塞事件循环。

### 10. 序列图（Mermaid）

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'actorBkg': '#dbeafe',
    'actorBorder': '#1d4ed8',
    'actorTextColor': '#1e3a8a',
    'actorLineColor': '#1e40af',
    'signalColor': '#0f172a',
    'signalTextColor': '#0f172a',
    'labelBoxBkgColor': '#f1f5f9',
    'labelBoxBorderColor': '#475569',
    'loopTextColor': '#334155',
    'activationBkgColor': '#e0e7ff',
    'activationBorderColor': '#4338ca',
    'noteBkgColor': '#fff7ed',
    'noteBorderColor': '#ea580c',
    'noteTextColor': '#431407',
    'fontSize': '15px',
    'fontFamily': 'ui-sans-serif, system-ui, sans-serif'
  }
}}%%
sequenceDiagram
    box rgb(219,234,254) 客户端
        participant Client as Client
    end
    box rgb(224,242,254) 网关与线程
        participant Gateway as routes_chat
        participant Thread as thread pool
    end
    box rgb(236,254,255) 推理
        participant Runner as run_chat_completion
        participant Prefill as prefill_prompt
        participant Decode as generate_tokens
    end

    Client->>Gateway: POST /v1/chat/completions (stream=false)
    Gateway->>Gateway: new_public_request_id, new_internal_job_id
    Gateway->>Thread: asyncio.to_thread(run_chat_completion)
    Thread->>Runner: messages, max_tokens, temperature, stop
    Runner->>Runner: messages_to_prompt_text + tokenize
    Runner->>Prefill: model forward use_cache=True
    Prefill-->>Runner: past_key_values, first_logits, prompt_n
    Runner->>Decode: sample from first_logits, then AR steps
    Decode-->>Runner: token ids, finish_reason
    Runner-->>Thread: dict content, tokens, finish_reason
    Thread-->>Gateway: result
    Gateway->>Client: 200 ChatCompletionResponse JSON
```

### 11. 命名约定

- 对外 `id`: `chatcmpl-{uuid}`。
- 内部 `job_id`: `uuid.uuid4().hex`，仅用于日志与追踪。

### 12. 实现模板（扩展思路）

- 新增参数：先改 `api/schemas.py` → `runner.run_chat_completion` → `generate_tokens` / `prefill_prompt`。

---

## 工作流 2：单进程 — SSE 流式 Chat Completion

### 1. 概述

| 项 | 说明 |
|----|------|
| **名称** | Server-Sent Events 流式输出 |
| **目的** | 按块推送 `text/event-stream`，兼容 OpenAI chunk 形态 |
| **触发** | 同工作流 1 前提，且 **`stream=true`** |
| **主要路径** | `routes_chat.py`（`_streaming_response`）、`inference/runner.py`（`stream_chat_chunks`） |

### 2. 入口

- `StreamingResponse(gen(), media_type="text/event-stream")`；生成器内迭代 `stream_chat_chunks`。

### 3–8. 要点

- 与非流式共享 Prefill 逻辑；decode 在生成器内逐步 `yield` delta，最后 `finish` 与 `[DONE]` 由路由拼接。

### 10. 序列图（Mermaid）

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'actorBkg': '#d1fae5',
    'actorBorder': '#047857',
    'actorTextColor': '#064e3b',
    'actorLineColor': '#059669',
    'signalColor': '#0f172a',
    'signalTextColor': '#0f172a',
    'labelBoxBkgColor': '#ecfdf5',
    'labelBoxBorderColor': '#047857',
    'loopTextColor': '#14532d',
    'activationBkgColor': '#ccfbf1',
    'activationBorderColor': '#0d9488',
    'fontSize': '15px',
    'fontFamily': 'ui-sans-serif, system-ui, sans-serif'
  }
}}%%
sequenceDiagram
    box rgb(219,234,254) 客户端
        participant Client as Client
    end
    box rgb(209,250,229) 网关与流式生成器
        participant Gateway as routes_chat
        participant Stream as stream_chat_chunks
    end
    box rgb(204,251,241) Prefill
        participant Prefill as prefill_prompt
    end

    Client->>Gateway: POST stream=true
    Gateway->>Gateway: _streaming_response
    loop 每个 yield
        Stream->>Prefill: 首次 forward（与非流式相同）
        Stream->>Stream: 逐 token 采样与 forward
        Stream-->>Gateway: chunk dict
        Gateway-->>Client: data: {...}\n\n
    end
    Gateway-->>Client: data: [DONE]\n\n
```

### 限制

- **Split 模式**（同时配置 `PREFILL_URL` 与 `DECODE_URL`）下 **禁止** 流式，返回 HTTP 400。

---

## 工作流 3：拆分 Worker — 网关 orchestrate Prefill → 文件 KV → Decode

### 1. 概述

| 项 | 说明 |
|----|------|
| **名称** | 网关仅 HTTP 编排；Prefill 写 KV；Decode 读 KV 生成 |
| **目的** | 预填充与解码进程分离，经共享目录传递 `past_key_values` |
| **触发** | 环境变量同时设置 `PREFILL_URL` 与 `DECODE_URL`；客户端仍只调网关 `POST /v1/chat/completions`（非流式） |
| **主要路径** | `routes_chat.py`（`_split_mode_completion`）、`workers/prefill_service.py`、`workers/decode_service.py`、`cache/lmcache_adapter.py`、`cache/kv_tensor_store.py`、`workers/schemas_internal.py` |

### 2. 入口

- **网关**: `_split_mode_completion`；`httpx.AsyncClient` 先 `POST .../v1/internal/prefill`，再 `POST .../v1/internal/decode`，**同一 `internal_job_id`**。
- **Prefill worker**: `PrefillRequest`（`internal_job_id`, `messages`）。
- **Decode worker**: `DecodeRequest`（`internal_job_id`, `max_tokens`, `temperature`, `stop`）。

### 3. 服务层

- Prefill：`prefill_prompt` → `KVAdapter.store(job_id, pkv, first_logits, prompt_tokens)`。
- Decode：`KVAdapter.load(job_id)` → `generate_tokens` → `DecodeResponse`。

### 4. 数据映射

- 公开 API 仍为 `ChatCompletionRequest`；内部 DTO 为 `PrefillRequest` / `DecodeResponse`；KV 键为 **`internal_job_id`**（与 OpenAI 响应 `id` 不同）。

### 5. 数据访问

- 路径：`{KV_STORAGE_DIR}/{internal_job_id}.pt`；`torch.save` / `torch.load`（见 `kv_tensor_store.py`）。

### 6. 响应

- Decode JSON → 组装 `ChatCompletionResponse`；`JSONResponse(content=resp.model_dump())`。

### 7. 错误处理

- Prefill/Decode HTTP 异常 → **502**（`detail` 区分 prefill/decode）。
- Decode 找不到文件 → worker **404**（未知或过期 `internal_job_id`）。

### 8. 异步

- 网关：**async httpx**；Worker 端点为同步 `def`，计算由 FastAPI 在线程池运行。

### 10. 序列图（Mermaid）

```mermaid
%%{init: {
  'theme': 'base',
  'themeVariables': {
    'actorBkg': '#ede9fe',
    'actorBorder': '#6d28d9',
    'actorTextColor': '#4c1d95',
    'actorLineColor': '#7c3aed',
    'signalColor': '#0f172a',
    'signalTextColor': '#0f172a',
    'labelBoxBkgColor': '#f5f3ff',
    'labelBoxBorderColor': '#6d28d9',
    'loopTextColor': '#4c1d95',
    'activationBkgColor': '#ddd6fe',
    'activationBorderColor': '#5b21b6',
    'noteBkgColor': '#fff1f2',
    'noteBorderColor': '#e11d48',
    'noteTextColor': '#881337',
    'fontSize': '15px',
    'fontFamily': 'ui-sans-serif, system-ui, sans-serif'
  }
}}%%
sequenceDiagram
    box rgb(219,234,254) 客户端
        participant Client as Client
    end
    box rgb(224,242,254) 网关
        participant Gateway as Gateway
    end
    box rgb(237,233,254) Prefill 进程
        participant PrefillW as Prefill Worker
    end
    box rgb(254,249,195) 共享 KV（文件）
        participant FS as KV dir · .pt
    end
    box rgb(207,250,254) Decode 进程
        participant DecodeW as Decode Worker
    end

    Client->>Gateway: POST /v1/chat/completions
    Gateway->>Gateway: job_id = new_internal_job_id()
    Gateway->>PrefillW: POST /v1/internal/prefill (job_id, messages)
    PrefillW->>PrefillW: prefill_prompt
    PrefillW->>FS: KVAdapter.store(job_id)
    PrefillW-->>Gateway: PrefillResponse
    Gateway->>DecodeW: POST /v1/internal/decode (job_id, max_tokens, ...)
    DecodeW->>FS: KVAdapter.load(job_id)
    alt 文件存在
        FS-->>DecodeW: past_key_values, first_logits, prompt_n
        DecodeW->>DecodeW: generate_tokens
        DecodeW-->>Gateway: DecodeResponse JSON
    else 文件缺失
        DecodeW-->>Gateway: HTTP 404
    end
    Gateway-->>Client: 200 ChatCompletionResponse 或 502
```

### 11. 命名约定

- **internal_job_id**: 网关生成，贯穿 prefill、KV 文件名、decode 请求。
- **public id**（`chatcmpl-...`）: 仅出现在对外 JSON，不作为缓存键。

### 12. 实现模板

- 替换存储：实现与 `KVAdapter` 相同签名的 `store`/`load`，在 `prefill_service` / `decode_service` 的 lifespan 中注入（当前为直接 `KVAdapter(settings)`）。

---

## 实现指南

### 1. 分步扩展顺序

1. `config.py` / 环境变量  
2. `api/schemas.py` 与 `workers/schemas_internal.py`（若影响内部协议）  
3. `inference/prefill.py`、`decode.py` 或 `runner.py`  
4. `routes_chat.py`；若为 split 模式，同步 **prefill + decode** 两个 worker  

### 2. 易踩坑

- Split 模式要求 **prefill 与 decode 能访问同一 `KV_STORAGE_DIR`**（或等价共享存储）。  
- `stream=true` 在 split 下未实现。  
- `generate_tokens` 内通过 `get_settings()` 读取日志等配置，行为依赖进程环境。  

### 3. 扩展点

- `KVAdapter` 可替换为 LMCache 或其它后端，只要 **prefill 写 / decode 读** 的键与载荷约定一致。  
- 网关 `main.py`：若配置了 `PREFILL_URL` 与 `DECODE_URL`，**不**在网关加载本地模型（`model_bundle=None`）。

---

## 结论

为保持与本仓库一致：**对外仅暴露 OpenAI 风格路由与 Pydantic 模型**；**两阶段边界**固定为 prefill 产出 `past_key_values` + 首步 `logits`，decode 只做自回归；**运行模式**由环境变量在「单进程加载模型」与「网关 + 双 Worker + 文件 KV」之间切换；**可观测性**通过 `LOG_INFERENCE` / `LOG_CACHE` / `LOG_DECODE_STEPS` 与 `job_id` 日志前缀统一。
