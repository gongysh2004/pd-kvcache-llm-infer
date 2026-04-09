"""Temperature sampling and stop checks (demo scope)."""

from __future__ import annotations

import torch


def sample_next_token(logits: torch.Tensor, temperature: float) -> int:
    """logits shape [vocab]. Returns next token id."""
    if temperature <= 0:
        return int(torch.argmax(logits, dim=-1).item())
    logits = logits / temperature
    probs = torch.softmax(logits, dim=-1)
    return int(torch.multinomial(probs, num_samples=1).item())


def should_stop(token_id: int, stop_token_ids: set[int]) -> bool:
    return token_id in stop_token_ids
