"""T014 schema validation."""

import pytest
from pydantic import ValidationError

from testvllm.api.schemas import ChatCompletionRequest, ChatMessage


def test_valid_request() -> None:
    r = ChatCompletionRequest(
        model="m",
        messages=[ChatMessage(role="user", content="hi")],
    )
    assert r.model == "m"
    assert r.stream is False


def test_empty_messages_rejected() -> None:
    with pytest.raises(ValidationError):
        ChatCompletionRequest(model="m", messages=[])
