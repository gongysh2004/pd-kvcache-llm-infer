"""Proxy OpenAI-shaped chat requests to chat.z.ai /api/v2/chat/completions."""

from __future__ import annotations

import base64
import json
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from testvllm.api.schemas import (
    ChatChoice,
    ChatCompletionChunk,
    ChatCompletionChunkChoice,
    ChatCompletionChunkDelta,
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    Usage,
)
from testvllm.api.zai_signature import (
    DEFAULT_INNER_KEY_CODEPOINTS,
    compute_x_signature,
    normalize_signature_prompt,
    parse_codepoints_env,
    sorted_payload_all_query_params,
    sorted_payload_for_signature,
)
from testvllm.api.zai_signature_bundle import compute_x_signature_via_bundle
from testvllm.config import Settings
from testvllm.logging_conf import get_api_logger


def _b64url_json_segment(segment: str) -> dict[str, Any] | None:
    try:
        pad = "=" * (-len(segment) % 4)
        raw = base64.urlsafe_b64decode(segment + pad)
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def _jwt_payload_dict(token: str) -> dict[str, Any] | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    return _b64url_json_segment(parts[1])


def _resolve_user_id(settings: Settings, bearer: str) -> str:
    if settings.zai_user_id:
        return settings.zai_user_id
    payload = _jwt_payload_dict(bearer)
    if payload and isinstance(payload.get("id"), str):
        return payload["id"]
    raise HTTPException(
        status_code=503,
        detail="Set ZAI_USER_ID or use a JWT that contains an `id` claim.",
    )


def _last_user_text(messages: list[Any]) -> str:
    for m in reversed(messages):
        if getattr(m, "role", None) == "user":
            c = getattr(m, "content", "") or ""
            return c if isinstance(c, str) else str(c)
    return ""


def _variables_block(settings: Settings) -> dict[str, str]:
    tz_name = settings.zai_timezone or "Asia/Shanghai"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = UTC
    now = datetime.now(tz)
    return {
        "{{USER_NAME}}": settings.zai_user_name,
        "{{USER_LOCATION}}": settings.zai_user_location,
        "{{CURRENT_DATETIME}}": now.strftime("%Y-%m-%d %H:%M:%S"),
        "{{CURRENT_DATE}}": now.strftime("%Y-%m-%d"),
        "{{CURRENT_TIME}}": now.strftime("%H:%M:%S"),
        "{{CURRENT_WEEKDAY}}": now.strftime("%A"),
        "{{CURRENT_TIMEZONE}}": tz_name,
        "{{USER_LANGUAGE}}": settings.zai_language,
    }


def _upstream_json_body(
    settings: Settings,
    body: ChatCompletionRequest,
    *,
    chat_id: str,
    request_message_id: str,
    client_request_id: str,
) -> dict[str, Any]:
    sig = normalize_signature_prompt(_last_user_text(body.messages))
    msgs = [m.model_dump() for m in body.messages]
    params: dict[str, Any] = {}
    if body.max_tokens is not None:
        params["max_tokens"] = body.max_tokens
    params["temperature"] = body.temperature
    if body.stop is not None:
        params["stop"] = body.stop

    extra = settings.zai_extra.copy()
    features = settings.zai_features.copy()
    bg = settings.zai_background_tasks.copy()

    return {
        "stream": body.stream,
        "model": body.model,
        "messages": msgs,
        "signature_prompt": sig,
        "params": params,
        "extra": extra,
        "features": features,
        "variables": _variables_block(settings),
        # "chat_id": chat_id,
        "id": client_request_id,
        "current_user_message_id": request_message_id,
        "current_user_message_parent_id": None,
        "background_tasks": bg,
    }


def _build_query_params(
    settings: Settings,
    bearer: str,
    *,
    timestamp_str: str,
    request_id: str,
    chat_id: str | None,
) -> dict[str, str]:
    ts = timestamp_str
    uid = _resolve_user_id(settings, bearer)
    now_utc = datetime.now(UTC)
    local_time = now_utc.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    utc_time = now_utc.strftime("%a, %d %b %Y %H:%M:%S GMT")
    if chat_id:
        current_url = f"https://chat.z.ai/c/{chat_id}"
        pathname = f"/c/{chat_id}"
    else:
        current_url = settings.zai_current_url
        pathname = settings.zai_pathname
    # Mirror browser-style query keys from chat.z.ai (values mostly static).
    return {
        "timestamp": ts,
        "requestId": request_id,
        "user_id": uid,
        "version": settings.zai_client_version,
        "platform": settings.zai_platform,
        "token": bearer,
        "user_agent": settings.zai_user_agent,
        "language": settings.zai_language,
        "languages": settings.zai_languages,
        "timezone": settings.zai_timezone,
        "cookie_enabled": "true",
        "screen_width": settings.zai_screen_width,
        "screen_height": settings.zai_screen_height,
        "screen_resolution": settings.zai_screen_resolution,
        "viewport_height": settings.zai_viewport_height,
        "viewport_width": settings.zai_viewport_width,
        "viewport_size": settings.zai_viewport_size,
        "color_depth": settings.zai_color_depth,
        "pixel_ratio": settings.zai_pixel_ratio,
        "current_url": current_url,
        "pathname": pathname,
        "search": "",
        "hash": "",
        "host": "chat.z.ai",
        "hostname": "chat.z.ai",
        "protocol": "https:",
        "referrer": "",
        "title": settings.zai_page_title,
        "timezone_offset": settings.zai_timezone_offset,
        "local_time": local_time,
        "utc_time": utc_time,
        "is_mobile": "false",
        "is_touch": "false",
        "max_touch_points": "0",
        "browser_name": settings.zai_browser_name,
        "os_name": settings.zai_os_name,
        "signature_timestamp": ts,
    }


def _upstream_headers(settings: Settings, bearer: str, x_signature: str) -> dict[str, str]:
    h: dict[str, str] = {
        "Accept": "*/*",
        "Authorization": f"Bearer {bearer}",
        "Content-Type": "application/json",
        "Origin": "https://chat.z.ai",
        "Referer": "https://chat.z.ai/",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": settings.zai_user_agent,
        "X-FE-Version": settings.zai_x_fe_version,
        "X-Signature": x_signature,
    }
    if settings.zai_cookie:
        h["Cookie"] = settings.zai_cookie
    return h


def _redact_bearer(auth_header: str | None) -> str | None:
    if not auth_header:
        return None
    if not auth_header.lower().startswith("bearer "):
        return "<redacted>"
    tok = auth_header[7:].strip()
    if len(tok) <= 16:
        return "Bearer <redacted>"
    return f"Bearer {tok[:8]}...{tok[-6:]}"


def _redact_cookie(cookie: str | None) -> str | None:
    if not cookie:
        return None
    return f"<cookie len={len(cookie)}>"


def _redact_signature(sig: str | None) -> str | None:
    if not sig:
        return None
    if len(sig) <= 16:
        return sig
    return f"{sig[:10]}...{sig[-6:]}"


def _truncate(s: str, n: int) -> str:
    if len(s) <= n:
        return s
    return s[:n] + "...(truncated)"


def _redact_body_for_log(body: dict[str, Any]) -> dict[str, Any]:
    """Best-effort redact request body for debug logging."""
    out: dict[str, Any] = dict(body)

    # messages: keep roles, truncate content
    msgs = out.get("messages")
    if isinstance(msgs, list):
        safe_msgs: list[dict[str, Any]] = []
        for m in msgs:
            if not isinstance(m, dict):
                continue
            mm = dict(m)
            c = mm.get("content")
            if isinstance(c, str):
                mm["content"] = _truncate(c, 200)
            safe_msgs.append(mm)
        out["messages"] = safe_msgs

    sp = out.get("signature_prompt")
    if isinstance(sp, str):
        out["signature_prompt"] = _truncate(sp, 200)

    # variables often include user name / location; keep keys only.
    vars_ = out.get("variables")
    if isinstance(vars_, dict):
        out["variables"] = {"_keys": sorted(vars_.keys())}

    return out


def _log_upstream_body(
    *,
    url: str,
    strategy: tuple[str, str] | None,
    body: dict[str, Any],
) -> None:
    log = get_api_logger()
    safe = _redact_body_for_log(body)
    log.debug("z.ai upstream url=%s strategy=%s json=%s", url, strategy, safe)


def _as_curl_command(
    *,
    method: str,
    url: str,
    query_params: dict[str, str],
    headers: dict[str, str],
    json_body: dict[str, Any] | None,
) -> str:
    # NOTE: user explicitly requested no redaction. This will log secrets.
    full_url = str(httpx.URL(url).copy_merge_params(query_params))
    parts: list[str] = [f"curl -sS '{full_url}'", f"  -X {method}"]
    for k, v in headers.items():
        parts.append(f"  -H '{k}: {v}'")
    if json_body is not None:
        body_str = json.dumps(json_body, ensure_ascii=False, separators=(",", ":"))
        body_escaped = body_str.replace("'", "'\"'\"'")
        parts.append(f"  --data-raw '{body_escaped}'")
    return " \\\n".join(parts)


def _log_upstream_curl(
    *,
    url: str,
    strategy: tuple[str, str] | None,
    query_params: dict[str, str],
    headers: dict[str, str],
    json_body: dict[str, Any],
) -> None:
    log = get_api_logger()
    curl_cmd = _as_curl_command(
        method="POST",
        url=url,
        query_params=query_params,
        headers=headers,
        json_body=json_body,
    )
    log.info("z.ai upstream curl strategy=%s\n%s", strategy, curl_cmd)


def _signature_strategies(settings: Settings) -> list[tuple[str, str]]:
    """(sorted_payload_mode, outer_hmac_key_mode)."""
    sm = settings.zai_signature_sorted_mode
    om = settings.zai_signature_outer_key
    if sm not in ("auto", "three", "all_params"):
        sm = "auto"
    if om not in ("auto", "hex", "binary"):
        om = "auto"
    if sm == "auto" and om == "auto":
        return [
            ("three", "hex"),
            ("all_params", "hex"),
            ("three", "binary"),
            ("all_params", "binary"),
        ]
    sms = ["three", "all_params"] if sm == "auto" else [sm]
    oms = ["hex", "binary"] if om == "auto" else [om]
    return [(a, b) for a in sms for b in oms]


def _zai_signature_error(status: int, body: str) -> bool:
    if status not in (400, 403):
        return False
    return "Signature" in body or "签名" in body


def _build_sorted_payload(
    mode: str,
    *,
    timestamp_str: str,
    request_id: str,
    user_id: str,
    query_params: dict[str, str],
) -> str:
    if mode == "three":
        return sorted_payload_for_signature(timestamp_str, request_id, user_id)
    if mode == "all_params":
        qn = {k: v for k, v in query_params.items() if k != "signature_timestamp"}
        return sorted_payload_all_query_params(qn, exclude=frozenset())
    raise ValueError(f"unknown sorted payload mode: {mode!r}")


def _map_upstream_to_openai_completion(
    upstream: dict[str, Any],
    *,
    fallback_model: str,
    public_id: str,
) -> ChatCompletionResponse:
    """Best-effort map when upstream returns an OpenAI-like or GLM-like JSON object."""
    created = int(time.time())
    if upstream.get("object") == "chat.completion" and "choices" in upstream:
        choices_raw = upstream["choices"]
        choices: list[ChatChoice] = []
        for i, ch in enumerate(choices_raw):
            msg = ch.get("message") or {}
            content = msg.get("content")
            if content is None and "text" in ch:
                content = ch.get("text")
            if content is None:
                content = ""
            choices.append(
                ChatChoice(
                    index=int(ch.get("index", i)),
                    message=ChatCompletionMessage(content=str(content)),
                    finish_reason=ch.get("finish_reason"),
                )
            )
        usage_in = upstream.get("usage") or {}
        pt = int(usage_in.get("prompt_tokens", 0))
        ct = int(usage_in.get("completion_tokens", 0))
        tt_raw = usage_in.get("total_tokens")
        total_t = int(tt_raw) if tt_raw is not None else pt + ct
        usage = Usage(
            prompt_tokens=pt,
            completion_tokens=ct,
            total_tokens=total_t,
        )
        return ChatCompletionResponse(
            id=str(upstream.get("id", public_id)),
            created=int(upstream.get("created", created)),
            model=str(upstream.get("model", fallback_model)),
            choices=choices,
            usage=usage,
        )

    # Minimal fallback: try common wrappers
    text = None
    if "choices" in upstream and upstream["choices"]:
        c0 = upstream["choices"][0]
        if isinstance(c0, dict):
            text = c0.get("message", {}).get("content") if "message" in c0 else c0.get("content")
    if text is None:
        text = upstream.get("content") or upstream.get("text") or json.dumps(upstream)[:2000]
    return ChatCompletionResponse(
        id=public_id,
        created=created,
        model=fallback_model,
        choices=[
            ChatChoice(
                message=ChatCompletionMessage(content=str(text)),
                finish_reason="stop",
            )
        ],
        usage=Usage(prompt_tokens=0, completion_tokens=0, total_tokens=0),
    )


async def _iter_sse_lines(
    lines: AsyncIterator[str],
    *,
    public_id: str,
    model: str,
) -> AsyncIterator[str]:
    async for raw_line in lines:
        s = raw_line.rstrip("\r")
        if not s or s.startswith(":"):
            continue
        if not s.startswith("data:"):
            yield s + "\n"
            continue
        payload = s[5:].lstrip()
        if payload.strip() == "[DONE]":
            yield "data: [DONE]\n\n"
            continue
        try:
            obj = json.loads(payload)
        except json.JSONDecodeError:
            yield f"data: {payload}\n\n"
            continue
        if obj.get("object") == "chat.completion.chunk":
            obj["id"] = public_id
            obj["model"] = model
            yield f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
            continue
        delta_content = None
        choices_in = obj.get("choices")
        if isinstance(choices_in, list) and choices_in:
            d0 = choices_in[0]
            if isinstance(d0, dict):
                delta = d0.get("delta") or {}
                delta_content = delta.get("content")
        if delta_content is None:
            delta_content = obj.get("content") or obj.get("text")
        if delta_content is not None:
            chunk = ChatCompletionChunk(
                id=public_id,
                created=int(time.time()),
                model=model,
                choices=[
                    ChatCompletionChunkChoice(
                        delta=ChatCompletionChunkDelta(content=str(delta_content)),
                        finish_reason=None,
                    )
                ],
            )
            yield f"data: {chunk.model_dump_json()}\n\n"
            continue
        obj["id"] = public_id
        obj["model"] = model
        yield f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


async def _sse_to_openai_json(
    resp: httpx.Response,
    *,
    public_id: str,
    model: str,
) -> ChatCompletionResponse:
    # Buffer SSE into a final assistant message for non-streaming clients.
    chunks: list[str] = []
    async for raw_line in resp.aiter_lines():
        s = raw_line.rstrip("\r")
        if not s or s.startswith(":"):
            continue
        if not s.startswith("data:"):
            continue
        payload = s[5:].lstrip()
        if payload.strip() == "[DONE]":
            break
        try:
            obj = json.loads(payload)
        except json.JSONDecodeError:
            continue
        delta = None
        if isinstance(obj, dict):
            data = obj.get("data")
            if isinstance(data, dict):
                delta = data.get("delta_content")
        if delta is None and isinstance(obj, dict):
            delta = obj.get("delta_content") or obj.get("content") or obj.get("text")
        if isinstance(delta, str) and delta:
            chunks.append(delta)
    text = "".join(chunks).strip()
    return ChatCompletionResponse(
        id=public_id,
        created=int(time.time()),
        model=model,
        choices=[
            ChatChoice(
                message=ChatCompletionMessage(content=text),
                finish_reason="stop",
            )
        ],
        usage=Usage(prompt_tokens=0, completion_tokens=0, total_tokens=0),
    )


async def proxy_zai_chat_completions(
    settings: Settings,
    body: ChatCompletionRequest,
    public_id: str,
    client_authorization: str | None = None,
) -> JSONResponse | StreamingResponse:
    token = settings.zai_bearer_token
    if client_authorization and client_authorization.lower().startswith("bearer "):
        token = client_authorization[7:].strip() or token
    if not token:
        raise HTTPException(status_code=503, detail="ZAI_BEARER_TOKEN is not set.")

    timestamp_str = str(int(time.time() * 1000))
    request_id = str(uuid.uuid4())
    uid = _resolve_user_id(settings, token)
    sig_prompt = normalize_signature_prompt(_last_user_text(body.messages))
    cp = parse_codepoints_env(settings.zai_signature_key_codepoints)
    key_cp = cp if cp is not None else DEFAULT_INNER_KEY_CODEPOINTS

    url = settings.zai_upstream_url.rstrip("/")
    chat_id = settings.zai_chat_id or str(uuid.uuid4())
    q = _build_query_params(
        settings,
        token,
        timestamp_str=timestamp_str,
        request_id=request_id,
        chat_id=chat_id,
    )
    req_msg_id = str(uuid.uuid4())
    client_req_id = str(uuid.uuid4())
    payload = _upstream_json_body(
        settings,
        body,
        chat_id=chat_id,
        request_message_id=req_msg_id,
        client_request_id=client_req_id,
    )
    timeout = httpx.Timeout(settings.zai_http_timeout_s)

    if settings.zai_x_signature:
        strategies: list[tuple[str, str]] = [("three", "hex")]
    else:
        strategies = _signature_strategies(settings)

    def _headers_for_sig(x_sig: str) -> dict[str, str]:
        return _upstream_headers(settings, token, x_sig)

    if body.stream:
        # StreamingResponse sends 200 before the body iterator runs; never raise
        # HTTPException from inside the iterator — open upstream here and only return
        # StreamingResponse after a successful status code.
        client = httpx.AsyncClient(timeout=timeout)
        last_stream_detail = ""
        try:
            for sm, om in strategies:
                strat = (sm, om)
                if settings.zai_x_signature:
                    x_sig = settings.zai_x_signature
                else:
                    sorted_pl = _build_sorted_payload(
                        sm,
                        timestamp_str=timestamp_str,
                        request_id=request_id,
                        user_id=uid,
                        query_params=q,
                    )
                    if settings.zai_signature_impl in ("bundle", "auto"):
                        try:
                            x_sig = await compute_x_signature_via_bundle(
                                fe_version=settings.zai_x_fe_version,
                                sorted_payload=sorted_pl,
                                signature_prompt=sig_prompt,
                                timestamp_ms_str=timestamp_str,
                                http_timeout_s=10.0,
                            )
                        except Exception:  # noqa: BLE001
                            if settings.zai_signature_impl == "bundle":
                                raise
                            x_sig = compute_x_signature(
                                sorted_payload=sorted_pl,
                                signature_prompt=sig_prompt,
                                timestamp_ms_str=timestamp_str,
                                inner_key_codepoints=key_cp,
                                outer_key_mode=om,
                            )
                    else:
                        x_sig = compute_x_signature(
                            sorted_payload=sorted_pl,
                            signature_prompt=sig_prompt,
                            timestamp_ms_str=timestamp_str,
                            inner_key_codepoints=key_cp,
                            outer_key_mode=om,
                        )
                hdrs = _headers_for_sig(x_sig)
                _log_upstream_curl(
                    url=url,
                    strategy=strat,
                    query_params=q,
                    headers=hdrs,
                    json_body=payload,
                )
                req = client.build_request(
                    "POST",
                    url,
                    params=q,
                    headers=hdrs,
                    json=payload,
                )
                resp = await client.send(req, stream=True)
                if resp.status_code >= 400:
                    err_text = await resp.aread()
                    await resp.aclose()
                    err_s = err_text.decode("utf-8", errors="replace")
                    last_stream_detail = (
                        f"upstream HTTP {resp.status_code}: {err_s[:2000]!r}"
                    )
                    if (
                        not settings.zai_x_signature
                        and _zai_signature_error(resp.status_code, err_s)
                        and (sm, om) != strategies[-1]
                    ):
                        continue
                    await client.aclose()
                    raise HTTPException(status_code=502, detail=last_stream_detail)

                async def gen(
                    sr: httpx.Response = resp,
                    cl: httpx.AsyncClient = client,
                ) -> AsyncIterator[str]:
                    try:
                        async for line in _iter_sse_lines(
                            sr.aiter_lines(),
                            public_id=public_id,
                            model=body.model,
                        ):
                            yield line
                    finally:
                        await sr.aclose()
                        await cl.aclose()

                return StreamingResponse(gen(), media_type="text/event-stream")
            await client.aclose()
            raise HTTPException(
                status_code=502,
                detail=last_stream_detail or "upstream stream failed (all strategies)",
            )
        except HTTPException:
            raise
        except Exception:
            await client.aclose()
            raise

    last_detail = ""
    async with httpx.AsyncClient(timeout=timeout) as client:
        for sm, om in strategies:
            strat = (sm, om)
            if settings.zai_x_signature:
                x_sig = settings.zai_x_signature
            else:
                sorted_pl = _build_sorted_payload(
                    sm,
                    timestamp_str=timestamp_str,
                    request_id=request_id,
                    user_id=uid,
                    query_params=q,
                )
                if settings.zai_signature_impl in ("bundle", "auto"):
                    try:
                        x_sig = await compute_x_signature_via_bundle(
                            fe_version=settings.zai_x_fe_version,
                            sorted_payload=sorted_pl,
                            signature_prompt=sig_prompt,
                            timestamp_ms_str=timestamp_str,
                            http_timeout_s=10.0,
                        )
                    except Exception:  # noqa: BLE001
                        if settings.zai_signature_impl == "bundle":
                            raise
                        x_sig = compute_x_signature(
                            sorted_payload=sorted_pl,
                            signature_prompt=sig_prompt,
                            timestamp_ms_str=timestamp_str,
                            inner_key_codepoints=key_cp,
                            outer_key_mode=om,
                        )
                else:
                    x_sig = compute_x_signature(
                        sorted_payload=sorted_pl,
                        signature_prompt=sig_prompt,
                        timestamp_ms_str=timestamp_str,
                        inner_key_codepoints=key_cp,
                        outer_key_mode=om,
                    )
            hdrs = _headers_for_sig(x_sig)
            _log_upstream_curl(
                url=url,
                strategy=strat,
                query_params=q,
                headers=hdrs,
                json_body=payload,
            )
            resp = await client.post(
                url,
                params=q,
                headers=hdrs,
                json=payload,
            )
            if resp.status_code < 400:
                ct = resp.headers.get("content-type", "")
                if "text/event-stream" in ct:
                    out = await _sse_to_openai_json(resp, public_id=public_id, model=body.model)
                    return JSONResponse(content=out.model_dump())
                try:
                    data = resp.json()
                except json.JSONDecodeError as e:
                    raise HTTPException(
                        status_code=502,
                        detail=f"upstream returned non-JSON: {resp.text[:500]}",
                    ) from e
                out = _map_upstream_to_openai_completion(
                    data, fallback_model=body.model, public_id=public_id
                )
                return JSONResponse(content=out.model_dump())
            last_detail = f"upstream HTTP {resp.status_code}: {resp.text[:2000]}"
            if (
                not settings.zai_x_signature
                and _zai_signature_error(resp.status_code, resp.text)
                and (sm, om) != strategies[-1]
            ):
                continue
            raise HTTPException(status_code=502, detail=last_detail)
        else:
            raise HTTPException(status_code=502, detail=last_detail)
