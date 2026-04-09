"""FastAPI gateway entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from testvllm.api.routes_chat import router as chat_router
from testvllm.config import get_settings
from testvllm.inference.model_loader import load_model_bundle
from testvllm.logging_conf import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    s = get_settings()
    # Single-process mode: load model when MODEL_PATH is set and split URLs are not both set.
    if s.prefill_url and s.decode_url:
        app.state.model_bundle = None
    elif s.model_path is not None:
        app.state.model_bundle = load_model_bundle(str(s.model_path))
    else:
        app.state.model_bundle = None
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="testvllm", lifespan=lifespan)
    app.include_router(chat_router)
    return app


app = create_app()
