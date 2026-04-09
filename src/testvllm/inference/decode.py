"""Decode phase: autoregressive generation using past_key_values."""

from __future__ import annotations

from typing import Any

import torch
from transformers import PreTrainedModel, PreTrainedTokenizerBase

from testvllm.config import get_settings
from testvllm.inference.sampling import sample_next_token, should_stop
from testvllm.logging_conf import get_inference_logger


def generate_tokens(
    model: PreTrainedModel,
    tokenizer: PreTrainedTokenizerBase,
    past_key_values: Any,
    first_logits: torch.Tensor,
    *,
    max_new_tokens: int,
    temperature: float,
    stop_sequences: list[str] | None,
    log_prefix: str = "",
) -> tuple[list[int], str]:
    """
    Sample first token from `first_logits` (prefill output at last prompt position), then continue.
    """
    log = get_inference_logger()
    settings = get_settings()
    device = next(model.parameters()).device
    stop_ids: set[int] = set()
    if stop_sequences:
        for s in stop_sequences:
            ids = tokenizer.encode(s, add_special_tokens=False)
            if ids:
                stop_ids.add(ids[-1])
    eos = tokenizer.eos_token_id
    if eos is not None:
        stop_ids.add(int(eos))

    generated: list[int] = []
    pkv = past_key_values
    logits = first_logits
    finish = "length"

    for step in range(max_new_tokens):
        nid = sample_next_token(logits, temperature)
        if settings.log_decode_steps:
            log.info("%sdecode step=%s tok=%s", log_prefix, step, nid)
        generated.append(nid)
        if eos is not None and nid == eos:
            finish = "stop"
            break
        if should_stop(nid, stop_ids):
            finish = "stop"
            break
        # Next forward with single token
        input_ids = torch.tensor([[nid]], device=device, dtype=torch.long)
        with torch.no_grad():
            out = model(
                input_ids=input_ids,
                past_key_values=pkv,
                use_cache=True,
            )
        logits = out.logits[0, -1, :]
        pkv = out.past_key_values

    log.info("%sdecode done new_tokens=%s finish=%s", log_prefix, len(generated), finish)
    return generated, finish
