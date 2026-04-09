"""Build model prompt from chat messages (Qwen / generic chat template)."""

from __future__ import annotations

from typing import Any


def messages_to_prompt_text(tokenizer: Any, messages: list[dict[str, str]]) -> str:
    """Return prompt string; prefer `apply_chat_template` when available."""
    if hasattr(tokenizer, "apply_chat_template"):
        try:
            return tokenizer.apply_chat_template(
                messages,
                tokenize=False,
                add_generation_prompt=True,
            )
        except (TypeError, ValueError):
            pass
    # Fallback: simple concat
    parts: list[str] = []
    for m in messages:
        role, content = m.get("role", "user"), m.get("content", "")
        parts.append(f"{role}: {content}\n")
    parts.append("assistant:")
    return "".join(parts)
