# `examples/disagg_prefill` 执行逻辑蓝图

本文档基于仓库内 `examples/disagg_prefill` 代码，说明 **LMCache + vLLM** 在 **1 Prefiller + 1 Decoder（1p1d）** 模式下的进程编排、网络端口与单次推理在代理层的编排逻辑。分析范围：`disagg_proxy_server.py`、`1p1d/disagg_example_1p1d.sh`、`1p1d/disagg_vllm_launcher.sh` 及配套 YAML 配置。

---

## 1. 技术栈与目录角色

| 维度 | 检测结果 |
|------|----------|
| **项目类型** | Python：Shell 编排 + FastAPI 代理 + vLLM 推理进程 |
| **入口** | 运维入口：`1p1d/disagg_example_1p1d.sh`；API 入口：代理 `POST /v1/completions`、`POST /v1/chat/completions` |
| **持久化** | 无业务数据库；KV 通过 LMCache **NIXL/UCX** 在 Prefiller 与 Decoder GPU 间传输 |
| **架构** | 三进程：ZMQ 协调 + HTTP 代理 + 双 vLLM（producer/consumer 连接器） |

**涉及文件（仓库内相对路径）**

- `examples/disagg_prefill/disagg_proxy_server.py`
- `examples/disagg_prefill/1p1d/disagg_example_1p1d.sh`
- `examples/disagg_prefill/1p1d/disagg_vllm_launcher.sh`
- `examples/disagg_prefill/1p1d/configs/lmcache-prefiller-config.yaml`
- `examples/disagg_prefill/1p1d/configs/lmcache-decoder-config.yaml`

---

## 2. 工作流一：进程编排与端口拓扑（`disagg_example_1p1d.sh` + `disagg_vllm_launcher.sh`）

### 2.1 概述

**目的**：在一台多 GPU 机器上同时启动 **代理**、**Decoder 侧 vLLM**、**Prefiller 侧 vLLM**，并保证 `PYTHONHASHSEED` 一致以便跨进程 KV 哈希一致（launcher 内已 `export PYTHONHASHSEED=0`）。

**触发**：在 `1p1d` 目录执行 `bash disagg_example_1p1d.sh`。

**启动顺序（脚本内实际顺序）**

1. 后台启动 `disagg_proxy_server.py`（HTTP + ZMQ）。
2. 后台启动 `disagg_vllm_launcher.sh decoder`。
3. 后台启动 `disagg_vllm_launcher.sh prefiller`。
4. 轮询等待 `7200`、`7100`、`9100` 端口可连（对根路径发 HTTP，能连即认为就绪）。

### 2.2 端口与 LMCache PD 角色

| 端口 / 通道 | 组件 | 说明 |
|-------------|------|------|
| **9100** | 代理 FastAPI | 对外 OpenAI 兼容 API |
| **7500** | ZMQ（`tcp://proxy_host:proxy_port`） | 代理 **PULL**；LMCache 发 **Prefill 完成** 类通知（`ProxyNotif`） |
| **7100** | Prefiller `vllm serve` | `kv_role`: **kv_producer**；LMCache `pd_role`: **sender** |
| **7200** | Decoder `vllm serve` | `kv_role`: **kv_consumer**；LMCache `pd_role`: **receiver** |
| **7300 / 7400** | Decoder 进程监听 | 与 YAML 中 `pd_peer_init_port` / `pd_peer_alloc_port` 对齐，供 `disagg_spec` 传给 Prefill 请求 |
| **GPU** | `CUDA_VISIBLE_DEVICES` | 默认 Prefiller=**0**，Decoder=**1**（可用环境变量覆盖） |

### 2.3 流程图（部署拓扑）

下图使用 **Mermaid `flowchart`**，并通过 **`classDef` / `style`** 区分代理、Prefiller、Decoder 与传输路径颜色。

```mermaid
%%{init: {'theme':'base', 'themeVariables': {'fontFamily':'inherit'}}}%%
flowchart TB
    subgraph Client["🌐 调用方"]
        U[HTTP 客户端<br/>curl / OpenAI SDK]
    end

    subgraph ProxyLayer["代理层 · #1565C0"]
        P[disagg_proxy_server.py<br/>:9100 FastAPI]
        Z[ZMQ PULL<br/>:7500]
    end

    subgraph PrefillGPU["Prefiller · GPU 0 · #EF6C00"]
        VF[vllm serve :7100<br/>LMCacheConnectorV1 · kv_producer]
        CF[(lmcache-prefiller-config.yaml<br/>pd_role: sender · nixl)]
    end

    subgraph DecodeGPU["Decoder · GPU 1 · #6A1B9A"]
        VD[vllm serve :7200<br/>LMCacheConnectorV1 · kv_consumer]
        CD[(lmcache-decoder-config.yaml<br/>pd_role: receiver · nixl)]
        PI[:7300 init]
        PA[:7400 alloc]
    end

    subgraph Nixl["KV 传输 · NIXL / UCX · #2E7D32"]
        NIX((NIXL 通道<br/>UCX_TLS=cuda_ipc,cuda_copy,tcp))
    end

    U -->|POST /v1/completions| P
    P --> Z
    VF --- CF
    VD --- CD
    PI --- CD
    PA --- CD
    VF <-->|KV blocks| NIX
    VD <-->|KV blocks| NIX

    classDef proxy fill:#E3F2FD,stroke:#1565C0,stroke-width:2px,color:#0D47A1
    classDef prefill fill:#FFF3E0,stroke:#EF6C00,stroke-width:2px,color:#E65100
    classDef decode fill:#F3E5F5,stroke:#6A1B9A,stroke-width:2px,color:#4A148C
    classDef nixl fill:#E8F5E9,stroke:#2E7D32,stroke-width:2px,color:#1B5E20
    classDef client fill:#ECEFF1,stroke:#455A64,stroke-width:2px,color:#263238

    class P,Z proxy
    class VF,CF prefill
    class VD,CD,PI,PA decode
    class NIX nixl
    class U client
```

### 2.4 Shell 层要点

- **依赖检查**：`lmcache`、`nixl`、`pandas`、`datasets`、`vllm` 必须可被项目 `.venv` 的 Python 导入。
- **清理**：`INT/TERM/USR1` 时杀掉记录的子进程，并对进程组做兜底 `kill`。
- **日志**：`proxy.log`、`decoder.log`、`prefiller.log` 由 `tee` 写出。

---

## 3. 工作流二：单次 `/v1/completions` 在代理内的逻辑（`disagg_proxy_server.py`）

### 3.1 概述

**目的**：将用户的一次补全请求拆成 **Prefill（仅 1 token + KV 传出）** 与 **Decode（流式续写）**，并通过 **ZMQ 通知** 保证 Decoder 侧 KV 就绪后再开始流式输出。

**触发**：`POST http://<proxy>:9100/v1/completions`（或 chat 变体）。

**核心状态**

- `app.state.prefill_clients` / `app.state.decode_clients`：`httpx.AsyncClient` 池。
- `app.state.finished_reqs`：键为 `req_id`，值为已完成 Prefill 通知计数；与 `num_tp_rank` 配合。
- 后台协程 `zmq_pull_server`：解析 `PDMsg` / **`ProxyNotif`**，对对应 `req_id` 做 `finished_reqs[req_id] += 1`。

### 3.2 入口与客户端选择

- **路由**：`@app.post("/v1/completions")` → `handle_completions`。
- **客户端三元组**：`pick_up_clients(request)`  
  - 默认 **轮询**：`round_robin_pick_clients()` 从 `total_clients`（prefill+decode 列表）里取 **tokenization** 客户端，并分别取 **prefill**、**decode** 客户端。  
  - 可选 **会话绑定**：环境变量 `CLIENT_BOUND=true` 且请求头 `session-id`（可用 `CLIENT_BOUND_KEY` 改字段名）时，同一 session 复用同一组客户端。

### 3.3 服务层步骤（ completions ）

1. **计数生成 `req_id`**：全局 `counter` 自增并转字符串。
2. **Tokenize**：向选中的 `tokenization_client` 发 `POST /tokenize`，得到 `tokens`。
3. **改写请求**：`max_tokens` 暂设为 **1**，`prompt` 换成 token 列表；注入  
   `kv_transfer_params = { ret_first_tok: true, disagg_spec: { req_id, receiver_host, receiver_init_port, receiver_alloc_port } }`。
4. **Prefill**：`POST` 到 **prefiller** 的 `/v1/completions`，**非流式**；等待 JSON 返回（内含首 token 与 KV 传输参数片段）。
5. **TTFT 统计**：`stats_calculator.add(et - st)`。
6. **组装 Decode 请求**：恢复 `max_tokens`（原值 **减 1**），把 Prefill 返回的 **first token** 追加到 `prompt` 末尾，去掉 `kv_transfer_params`，`stream=True`。
7. **流式响应**：先发一段 **合成 head chunk**（含 Prefill 已产出的文本），再 **`await wait_decode_kv_ready(req_id, num_tp_rank)`**，最后 **`stream_service_response`** 到 Decoder 的 `/v1/completions`。

`wait_decode_kv_ready`：自旋等待 `finished_reqs[req_id] >= num_tp_rank`，然后 `pop` 该 `req_id`。这与 **张量并行 rank 数** 一致：多 rank 时会收到多条通知。

### 3.4 序列图（单次 completions）

采用 **彩色生命线分组**（`rect`）与注释，区分 HTTP 与 ZMQ。

```mermaid
%%{init: {'theme':'base', 'themeVariables': {'actorBkg':'#E3F2FD','actorBorder':'#1565C0','actorTextColor':'#0D47A1'}}}%%
sequenceDiagram
    autonumber
    participant C as 客户端
    participant PR as 代理 :9100
    participant T as Tokenize 目标<br/>(任一 vLLM)
    participant PF as Prefiller :7100
    participant LM as LMCache / NIXL
    participant DC as Decoder :7200
    participant Z as ZMQ :7500

    rect rgb(227, 242, 253)
    Note over C,PR: HTTP · 代理编排
    C->>+PR: POST /v1/completions JSON
    PR->>+T: POST /tokenize {prompt}
    T-->>-PR: tokens
    end

    rect rgb(255, 243, 224)
    Note over PR,PF: Prefill 仅 1 token + KV 传出
    PR->>+PF: POST /v1/completions<br/>max_tokens=1 + kv_transfer_params
    PF->>LM: 产出 KV + first_tok
    LM-->>DC: NIXL 传 KV
    PF-->>-PR: JSON（含 first_tok 等）
    end

    rect rgb(232, 245, 233)
    Note over LM,Z: 异步通知
    LM-)Z: ProxyNotif(req_id)
    Z->>PR: finished_reqs[req_id]++
    end

    rect rgb(243, 229, 245)
    Note over PR,DC: 等待就绪后 Decode 流式
    PR->>PR: wait_decode_kv_ready
    PR->>+DC: POST /v1/completions stream
    DC-->>-PR: SSE chunks
    PR-->>-C: 合成 head + 转发流
    end
```

### 3.5 `/v1/chat/completions` 差异（简述）

- Tokenize 使用 `messages` 而非 `prompt`。
- 流式首段额外构造 **chat.completion.chunk** 形态（含 `delta.role` 与首字内容），随后同样 `wait_decode_kv_ready` 再转发 Decoder 流。

### 3.6 错误处理

- 业务异常在 `handle_completions` / `handle_chat_completions` 中 **打印堆栈后重新抛出**，由 FastAPI 转换为 HTTP 错误响应。
- ZMQ 侧：非 `ProxyNotif` 或解码失败会 **记录日志并忽略**，不阻塞主请求路径。

### 3.7 异步与并发

- **ZMQ**：`zmq_pull_server` 在 `lifespan` 里以 `asyncio.create_task` 启动，与请求处理并发。
- **Prefill → Decode 同步**：同一请求在代理内 **先同步完成 Prefill HTTP**，再通过 **ZMQ 计数** 与 Decode **流** 对齐，避免 Decoder 在 KV 未就绪时读缓存。

---

## 4. 数据与配置映射

| 配置项 | Prefiller YAML | Decoder YAML |
|--------|----------------|--------------|
| PD | `enable_pd: True` | 同左 |
| 通道 | `transfer_channel: nixl` | 同左 |
| 角色 | `pd_role: sender` | `pd_role: receiver` |
| 代理地址 | `pd_proxy_host/port` → 7500 | — |
| Peer | — | `pd_peer_host` + init/alloc 端口 7300/7400 |
| NIXL | `nixl_backends: [UCX]` | 同左 |

vLLM 侧通过 `--kv-transfer-config` 选择 **`LMCacheConnectorV1`** 及 **producer/consumer** 角色，与上述 YAML 共同构成端到端 PD 路径。

---

## 5. 命名与扩展约定

| 类别 | 约定 |
|------|------|
| 脚本 | `disagg_*` 表示离散 Prefill/Decode；`1p1d` 表示一预填一解码示例 |
| 环境 | `LMCACHE_CONFIG_FILE` 指向各角色的 YAML；`UCX_TLS` 限制传输后端 |
| 代理参数 | `--prefiller-port`、`--decoder-port` 等为 CSV 列表，支持扩展多实例 |
| 会话粘性 | `CLIENT_BOUND` + `session-id` 头（可改 `CLIENT_BOUND_KEY`） |

**扩展新端点**：优先仿照 `handle_completions` 的 tokenize → 改 `kv_transfer_params` → prefill HTTP → 等 ZMQ → decode stream 模式；注意 **`req_id`** 与 **`num_tp_rank`** 一致。

---

## 6. 实现时注意点（ pitfalls ）

1. **PYTHONHASHSEED**：多进程 KV 哈希需一致（launcher 已设 `0`）。
2. **端口**：Prefill 必须能把 `disagg_spec` 中的 **decoder 主机与 7300/7400** 指到真实 receiver；单机多为 `localhost`。
3. **Tokenize 客户端**：轮询时可能命中 Prefiller 或 Decoder；两者均为 vLLM，需都提供 `/tokenize`。
4. **vLLM CLI 变更**：若 `--disable-log-requests` 不可用，应使用当前版本等价项（例如 `--no-enable-log-requests`）。
5. **ZMQ 与 TP**：`num_tp_rank` 来自 `decode_client.init_port` 列表长度；TP>1 时必须收到足够条 `ProxyNotif` 才会进入 Decode 流式阶段。

---

## 7. 结论

本目录实现的是 **「HTTP 代理编排 + LMCache NIXL KV 搬运 + 双 vLLM 角色」** 的参考部署：Shell 负责 **进程与 GPU 绑定**，YAML + `kv-transfer-config` 负责 **PD 与连接器角色**，`disagg_proxy_server.py` 负责 **请求拆分、首 token 拼接、ZMQ 就绪等待与流式拼接**。后续若增加 XpYd 或多 Prefiller，应重点扩展 **`pair_hosts_and_ports`** 与 **`round_robin_pick_clients`** 的配对策略，并保持 **`disagg_spec` 与 LMCache 端口配置** 一致。
