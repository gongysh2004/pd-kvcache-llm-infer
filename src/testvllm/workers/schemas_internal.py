"""JSON bodies for prefill/decode workers (not public OpenAI API)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from testvllm.api.schemas import ChatMessage


class PrefillRequest(BaseModel):
    internal_job_id: str = Field(min_length=8)
    messages: list[ChatMessage] = Field(min_length=1)


class PrefillResponse(BaseModel):
    ok: bool = True
    internal_job_id: str


class DecodeRequest(BaseModel):
    internal_job_id: str = Field(min_length=8)
    max_tokens: int = Field(default=256, ge=1)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    stop: str | list[str] | None = None


class DecodeResponse(BaseModel):
    content: str
    finish_reason: str
    prompt_tokens: int
    completion_tokens: int
