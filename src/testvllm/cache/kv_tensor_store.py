"""Serialize past_key_values + first-step logits for split prefill/decode (server-side)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch


def save_prefill_state(
    path: Path,
    past_key_values: Any,
    first_logits: torch.Tensor,
    *,
    prompt_tokens: int,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "past_key_values": past_key_values,
            "first_logits": first_logits,
            "prompt_tokens": prompt_tokens,
        },
        path,
    )


def load_prefill_state(
    path: Path,
    map_location: str | torch.device,
) -> tuple[Any, torch.Tensor, int]:
    d = torch.load(path, map_location=map_location, weights_only=False)
    return d["past_key_values"], d["first_logits"], int(d.get("prompt_tokens", 0))
