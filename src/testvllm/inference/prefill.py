"""Prefill phase: full prompt forward, populate KV cache."""

from __future__ import annotations

from typing import Any

import torch
from transformers import PreTrainedModel

from testvllm.cache.prefix_kv_cache import PrefixKVCache
from testvllm.logging_conf import get_inference_logger


def prefill_prompt(
    model: PreTrainedModel,
    input_ids: torch.Tensor,
    attention_mask: torch.Tensor,
    *,
    log_prefix: str = "",
) -> tuple[Any, torch.Tensor, int]:
    """
    Run one forward over the prompt with use_cache=True.

    Returns (past_key_values, logits_at_last_position, prompt_token_count).
    Logits are used to sample the first generated token without an extra forward.
    """
    log = get_inference_logger()
    log.info("%sprefill start seq_len=%s", log_prefix, input_ids.shape[-1])
    with torch.no_grad():
        out = model(
            input_ids=input_ids,
            attention_mask=attention_mask,
            use_cache=True,
        )
    pkv = out.past_key_values
    logits_first = out.logits[0, -1, :].clone()
    n = int(input_ids.shape[-1])
    log.info("%sprefill done prompt_tokens=%s", log_prefix, n)
    return pkv, logits_first, n


def prefill_prompt_with_prefix_cache(
    model: PreTrainedModel,
    *,
    prompt_tokens: list[int],
    device: torch.device,
    cache: PrefixKVCache,
    log_prefix: str = "",
) -> tuple[Any, torch.Tensor, int, int]:
    """
    Prefill with prefix reuse:
      - If a cached prompt is a prefix of current prompt tokens, load its past_key_values
        and only run the model on the suffix.
      - Always stores the full prompt KV into cache.

    Returns (past_key_values, logits_at_last_position, total_prompt_len, reused_prefix_len).
    """
    log = get_inference_logger()

    hit = cache.find_longest_prefix(prompt_tokens)
    if hit is None or hit.matched_prefix_len <= 0:
        enc_ids = torch.tensor([prompt_tokens], device=device, dtype=torch.long)
        enc_mask = torch.ones_like(enc_ids, device=device, dtype=torch.long)
        pkv, logits_first, n = prefill_prompt(
            model,
            enc_ids,
            enc_mask,
            log_prefix=log_prefix,
        )
        cache.store(prompt_tokens, pkv, logits_first, prompt_tokens=n)
        return pkv, logits_first, n, 0

    cached_tokens, pkv_prefix, _fl_prefix, cached_n = cache.load(hit.key, map_location=device)
    prefix_len = len(cached_tokens)
    if prefix_len != cached_n:
        # Metadata mismatch; fall back to full prefill.
        enc_ids = torch.tensor([prompt_tokens], device=device, dtype=torch.long)
        enc_mask = torch.ones_like(enc_ids, device=device, dtype=torch.long)
        pkv, logits_first, n = prefill_prompt(model, enc_ids, enc_mask, log_prefix=log_prefix)
        cache.store(prompt_tokens, pkv, logits_first, prompt_tokens=n)
        return pkv, logits_first, n, 0

    suffix = prompt_tokens[prefix_len:]
    if not suffix:
        # Exact match; reuse everything.
        _toks, pkv, fl, n = cache.load(hit.key, map_location=device)
        return pkv, fl.to(device), n, prefix_len

    log.info(
        "%sprefix cache hit prefix_len=%s total_len=%s",
        log_prefix,
        prefix_len,
        len(prompt_tokens),
    )
    input_ids = torch.tensor([suffix], device=device, dtype=torch.long)
    # Many HF causal LMs expect attention_mask to cover past+present when past_key_values is supplied.
    attn = torch.ones((1, prefix_len + len(suffix)), device=device, dtype=torch.long)
    with torch.no_grad():
        out = model(
            input_ids=input_ids,
            attention_mask=attn,
            past_key_values=pkv_prefix,
            use_cache=True,
        )
    pkv = out.past_key_values
    logits_last = out.logits[0, -1, :].clone()
    n_total = int(prefix_len + len(suffix))
    cache.store(prompt_tokens, pkv, logits_last, prompt_tokens=n_total)
    log.info("%sprefill done prompt_tokens=%s (reused=%s)", log_prefix, n_total, prefix_len)
    return pkv, logits_last, n_total, prefix_len
