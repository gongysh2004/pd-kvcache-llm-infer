"""OpenAI-compatible /v1/chat/completions and /v1/models."""

from __future__ import annotations

import asyncio
import time
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from testvllm.api.schemas import (
    ChatChoice,
    ChatCompletionChunk,
    ChatCompletionChunkChoice,
    ChatCompletionChunkDelta,
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ModelsResponse,
    Usage,
)
from testvllm.api.zai_proxy import proxy_zai_chat_completions
from testvllm.config import Settings, get_settings
from testvllm.inference.model_loader import ModelBundle
from testvllm.inference.runner import run_chat_completion, stream_chat_chunks
from testvllm.jobs.correlation import new_internal_job_id, new_public_request_id
from testvllm.logging_conf import get_api_logger
from testvllm.workers.schemas_internal import DecodeRequest, PrefillRequest

router = APIRouter()


def get_bundle(request: Request) -> ModelBundle:
    b = getattr(request.app.state, "model_bundle", None)
    if b is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Model not loaded. Set MODEL_PATH or use split mode with "
                "PREFILL_URL and DECODE_URL."
            ),
        )
    return b


@router.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    body: ChatCompletionRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Any:
    log = get_api_logger()
    public_id = new_public_request_id()
    job_id = new_internal_job_id()
    log.info(
        "chat request id=%s job=%s model=%s stream=%s",
        public_id,
        job_id,
        body.model,
        body.stream,
    )

    if settings.zai_proxy_enabled:
        auth = request.headers.get("authorization")
        return await proxy_zai_chat_completions(
            settings,
            body,
            public_id,
            client_authorization=auth,
        )

    max_tokens = body.max_tokens or 256
    if settings.prefill_url and settings.decode_url:
        if body.stream:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Streaming is not supported in split-worker mode in this release; "
                    "use stream=false."
                ),
            )
        return await _split_mode_completion(
            settings,
            body,
            public_id,
            job_id,
            max_tokens,
        )

    bundle = get_bundle(request)
    if body.stream:
        return _streaming_response(
            bundle,
            settings,
            body,
            public_id,
            job_id,
            max_tokens,
        )

    def _run() -> dict[str, Any]:
        return run_chat_completion(
            bundle,
            settings,
            messages=[m.model_dump() for m in body.messages],
            max_tokens=max_tokens,
            temperature=body.temperature,
            stop=body.stop,
            log_prefix=f"[{job_id}] ",
        )

    result = await asyncio.to_thread(_run)
    created = int(time.time())
    return ChatCompletionResponse(
        id=public_id,
        created=created,
        model=body.model,
        choices=[
            ChatChoice(
                message=ChatCompletionMessage(content=result["content"]),
                finish_reason=result["finish_reason"],
            )
        ],
        usage=Usage(
            prompt_tokens=result["prompt_tokens"],
            completion_tokens=result["completion_tokens"],
            total_tokens=result["prompt_tokens"] + result["completion_tokens"],
        ),
    )


async def _split_mode_completion(
    settings: Settings,
    body: ChatCompletionRequest,
    public_id: str,
    job_id: str,
    max_tokens: int,
) -> JSONResponse:
    prefill_url = settings.prefill_url.rstrip("/")
    decode_url = settings.decode_url.rstrip("/")
    timeout = httpx.Timeout(600.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            pr = await client.post(
                f"{prefill_url}/v1/internal/prefill",
                json=PrefillRequest(
                    internal_job_id=job_id,
                    messages=body.messages,
                ).model_dump(),
            )
            pr.raise_for_status()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"prefill worker error: {e}") from e
        try:
            dr = await client.post(
                f"{decode_url}/v1/internal/decode",
                json=DecodeRequest(
                    internal_job_id=job_id,
                    max_tokens=max_tokens,
                    temperature=body.temperature,
                    stop=body.stop,
                ).model_dump(),
            )
            dr.raise_for_status()
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"decode worker error: {e}") from e

    data = dr.json()
    created = int(time.time())
    resp = ChatCompletionResponse(
        id=public_id,
        created=created,
        model=body.model,
        choices=[
            ChatChoice(
                message=ChatCompletionMessage(content=data["content"]),
                finish_reason=data["finish_reason"],
            )
        ],
        usage=Usage(
            prompt_tokens=data["prompt_tokens"],
            completion_tokens=data["completion_tokens"],
            total_tokens=data["prompt_tokens"] + data["completion_tokens"],
        ),
    )
    return JSONResponse(content=resp.model_dump())


def _streaming_response(
    bundle: ModelBundle,
    settings: Settings,
    body: ChatCompletionRequest,
    public_id: str,
    job_id: str,
    max_tokens: int,
) -> StreamingResponse:
    def gen() -> Any:
        created = int(time.time())
        for part in stream_chat_chunks(
            bundle,
            settings,
            messages=[m.model_dump() for m in body.messages],
            max_tokens=max_tokens,
            temperature=body.temperature,
            stop=body.stop,
            log_prefix=f"[{job_id}] ",
        ):
            fin = part.get("finish")
            if fin is not None:
                chunk = ChatCompletionChunk(
                    id=public_id,
                    created=created,
                    model=body.model,
                    choices=[
                        ChatCompletionChunkChoice(
                            delta=ChatCompletionChunkDelta(),
                            finish_reason=fin,
                        )
                    ],
                )
                yield f"data: {chunk.model_dump_json()}\n\n"
                yield "data: [DONE]\n\n"
                return
            delta = ChatCompletionChunkDelta(
                role=part.get("role"),
                content=part.get("content"),
            )
            chunk = ChatCompletionChunk(
                id=public_id,
                created=created,
                model=body.model,
                choices=[ChatCompletionChunkChoice(delta=delta)],
            )
            yield f"data: {chunk.model_dump_json()}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/v1/models")
def list_models(settings: Annotated[Settings, Depends(get_settings)]) -> ModelsResponse:
    if settings.zai_proxy_enabled:
        ids = [x.strip() for x in settings.zai_model_list.split(",") if x.strip()]
        if not ids:
            ids = ["GLM-5v-Turbo"]
        return ModelsResponse(
            data=[{"id": i, "object": "model", "owned_by": "z.ai"} for i in ids],
        )
    mid = settings.model_id_alias
    return ModelsResponse(
        data=[{"id": mid, "object": "model", "owned_by": "local"}],
    )
