"""Prefill-only worker: compute KV + store for decode."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from testvllm.cache.lmcache_adapter import KVAdapter
from testvllm.config import get_settings
from testvllm.inference.model_loader import ModelBundle, load_model_bundle
from testvllm.inference.prefill import prefill_prompt
from testvllm.inference.prompt_build import messages_to_prompt_text
from testvllm.logging_conf import get_cache_logger, setup_logging
from testvllm.workers.schemas_internal import PrefillRequest, PrefillResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    s = get_settings()
    if s.model_path is None:
        app.state.bundle = None
    else:
        app.state.bundle = load_model_bundle(str(s.model_path))
    app.state.settings = s
    app.state.kv = KVAdapter(s)
    yield
    app.state.bundle = None


def create_prefill_app() -> FastAPI:
    app = FastAPI(title="testvllm-prefill", lifespan=lifespan)

    @app.post("/v1/internal/prefill", response_model=PrefillResponse)
    def internal_prefill(body: PrefillRequest) -> PrefillResponse:
        bundle: ModelBundle | None = app.state.bundle
        if bundle is None:
            raise HTTPException(status_code=503, detail="Model not loaded (set MODEL_PATH)")
        kv: KVAdapter = app.state.kv
        msgs = [m.model_dump() for m in body.messages]
        tok = bundle.tokenizer
        device = bundle.device
        prompt = messages_to_prompt_text(tok, msgs)
        enc = tok(prompt, return_tensors="pt", add_special_tokens=False)
        input_ids = enc["input_ids"].to(device)
        attention_mask = enc["attention_mask"].to(device)
        pkv, first_logits, prompt_n = prefill_prompt(
            bundle.model,
            input_ids,
            attention_mask,
            log_prefix=f"[{body.internal_job_id}] ",
        )
        kv.store(
            body.internal_job_id,
            pkv,
            first_logits,
            prompt_tokens=prompt_n,
        )
        get_cache_logger().info("prefill stored job=%s tokens=%s", body.internal_job_id, prompt_n)
        return PrefillResponse(internal_job_id=body.internal_job_id)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "role": "prefill"}

    return app
