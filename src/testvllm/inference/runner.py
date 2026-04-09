"""Orchestrate prefill + decode for chat completion (single-process)."""

from __future__ import annotations

from typing import Any

import torch
from transformers import PreTrainedTokenizerBase

from testvllm.cache.prefix_kv_cache import PrefixKVCache
from testvllm.config import Settings
from testvllm.inference.decode import generate_tokens
from testvllm.inference.model_loader import ModelBundle
from testvllm.inference.prefill import prefill_prompt, prefill_prompt_with_prefix_cache
from testvllm.inference.prompt_build import messages_to_prompt_text


def _normalize_stop(stop: str | list[str] | None) -> list[str] | None:
    if stop is None:
        return None
    if isinstance(stop, str):
        return [stop]
    return list(stop)


def run_chat_completion(
    bundle: ModelBundle,
    settings: Settings,
    *,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    stop: str | list[str] | None,
    log_prefix: str = "",
) -> dict[str, Any]:
    """Return a dict suitable for building ChatCompletionResponse (non-stream)."""
    tok: PreTrainedTokenizerBase = bundle.tokenizer
    model = bundle.model
    device = bundle.device

    prompt = messages_to_prompt_text(tok, messages)
    enc = tok(prompt, return_tensors="pt", add_special_tokens=False)
    input_ids = enc["input_ids"].to(device)
    attention_mask = enc["attention_mask"].to(device)

    cap = min(max_tokens, settings.max_tokens_cap)
    # Demo: enable prefix KV reuse by default using KV_STORAGE_DIR as backing store.
    # This can be swapped to LMCache later.
    cache = PrefixKVCache(settings.kv_storage_dir)
    toks = [int(x) for x in input_ids[0].tolist()]
    pkv, first_logits, prompt_n, _reused = prefill_prompt_with_prefix_cache(
        model,
        prompt_tokens=toks,
        device=device,
        cache=cache,
        log_prefix=log_prefix,
    )
    stops = _normalize_stop(stop)
    ids, finish = generate_tokens(
        model,
        tok,
        pkv,
        first_logits,
        max_new_tokens=cap,
        temperature=temperature,
        stop_sequences=stops,
        log_prefix=log_prefix,
    )
    text = tok.decode(ids, skip_special_tokens=True)
    return {
        "content": text,
        "finish_reason": finish,
        "prompt_tokens": prompt_n,
        "completion_tokens": len(ids),
    }


def stream_chat_chunks(
    bundle: ModelBundle,
    settings: Settings,
    *,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    stop: str | list[str] | None,
    log_prefix: str = "",
) -> Any:
    """
    Yield (role_chunk_dict | None, content_delta | None, finish_reason | None) per step.
    First yield may include role assistant.
    """
    tok: PreTrainedTokenizerBase = bundle.tokenizer
    model = bundle.model
    device = bundle.device

    prompt = messages_to_prompt_text(tok, messages)
    enc = tok(prompt, return_tensors="pt", add_special_tokens=False)
    input_ids = enc["input_ids"].to(device)
    attention_mask = enc["attention_mask"].to(device)

    cap = min(max_tokens, settings.max_tokens_cap)
    cache = PrefixKVCache(settings.kv_storage_dir)
    toks = [int(x) for x in input_ids[0].tolist()]
    pkv, first_logits, _prompt_n, _reused = prefill_prompt_with_prefix_cache(
        model,
        prompt_tokens=toks,
        device=device,
        cache=cache,
        log_prefix=log_prefix,
    )
    stops = _normalize_stop(stop)

    # Stream token-by-token (reimplement loop with yields)
    from testvllm.inference.sampling import sample_next_token, should_stop

    stop_ids: set[int] = set()
    if stops:
        for s in stops:
            ids_ = tok.encode(s, add_special_tokens=False)
            if ids_:
                stop_ids.add(ids_[-1])
    eos = tok.eos_token_id
    if eos is not None:
        stop_ids.add(int(eos))

    yield {"role": "assistant", "content": None, "finish": None}

    generated: list[int] = []
    pkv_cur = pkv
    logits = first_logits
    finish = "length"

    for _step in range(cap):
        nid = sample_next_token(logits, temperature)
        generated.append(nid)
        piece = tok.decode([nid], skip_special_tokens=True)
        yield {"role": None, "content": piece, "finish": None}
        if eos is not None and nid == eos:
            finish = "stop"
            break
        if should_stop(nid, stop_ids):
            finish = "stop"
            break
        input_ids_t = torch.tensor([[nid]], device=device, dtype=torch.long)
        with torch.no_grad():
            out = model(
                input_ids=input_ids_t,
                past_key_values=pkv_cur,
                use_cache=True,
            )
        logits = out.logits[0, -1, :]
        pkv_cur = out.past_key_values

    yield {"role": None, "content": None, "finish": finish}
