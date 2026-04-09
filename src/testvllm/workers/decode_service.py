"""Decode-only worker: load KV and generate text."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from testvllm.cache.lmcache_adapter import KVAdapter
from testvllm.config import Settings, get_settings
from testvllm.inference.decode import generate_tokens
from testvllm.inference.model_loader import ModelBundle, load_model_bundle
from testvllm.logging_conf import setup_logging
from testvllm.workers.schemas_internal import DecodeRequest, DecodeResponse


def _normalize_stop(stop: str | list[str] | None) -> list[str] | None:
    if stop is None:
        return None
    if isinstance(stop, str):
        return [stop]
    return list(stop)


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


def create_decode_app() -> FastAPI:
    app = FastAPI(title="testvllm-decode", lifespan=lifespan)

    @app.post("/v1/internal/decode", response_model=DecodeResponse)
    def internal_decode(body: DecodeRequest) -> DecodeResponse:
        bundle: ModelBundle | None = app.state.bundle
        if bundle is None:
            raise HTTPException(status_code=503, detail="Model not loaded (set MODEL_PATH)")
        s: Settings = app.state.settings
        kv: KVAdapter = app.state.kv
        device = bundle.device
        try:
            pkv, first_logits, prompt_n = kv.load(body.internal_job_id, map_location=device)
        except FileNotFoundError:
            raise HTTPException(
                status_code=404,
                detail="Unknown or expired internal_job_id",
            ) from None
        cap = min(body.max_tokens, s.max_tokens_cap)
        ids, finish = generate_tokens(
            bundle.model,
            bundle.tokenizer,
            pkv,
            first_logits,
            max_new_tokens=cap,
            temperature=body.temperature,
            stop_sequences=_normalize_stop(body.stop),
            log_prefix=f"[{body.internal_job_id}] ",
        )
        text = bundle.tokenizer.decode(ids, skip_special_tokens=True)
        return DecodeResponse(
            content=text,
            finish_reason=finish,
            prompt_tokens=prompt_n,
            completion_tokens=len(ids),
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "role": "decode"}

    return app
