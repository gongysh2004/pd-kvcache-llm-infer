"""T015 contract tests (no GPU)."""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from testvllm.config import get_settings
from testvllm.main import create_app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    get_settings.cache_clear()
    monkeypatch.delenv("PREFILL_URL", raising=False)
    monkeypatch.delenv("DECODE_URL", raising=False)
    monkeypatch.setenv("MODEL_PATH", "/tmp/testvllm-fake-model")
    def fake_run(*_a: object, **_k: object) -> dict:
        return {
            "content": "hello",
            "finish_reason": "stop",
            "prompt_tokens": 3,
            "completion_tokens": 2,
        }

    monkeypatch.setattr("testvllm.api.routes_chat.run_chat_completion", fake_run)
    monkeypatch.setattr(
        "testvllm.api.routes_chat.get_bundle",
        lambda _request: MagicMock(),
    )
    return TestClient(create_app())


def test_empty_messages_422(client: TestClient) -> None:
    r = client.post("/v1/chat/completions", json={"model": "x", "messages": []})
    assert r.status_code == 422


def test_non_stream_ok(client: TestClient) -> None:
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "default",
            "messages": [{"role": "user", "content": "Hi"}],
            "stream": False,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["choices"][0]["message"]["content"] == "hello"
    assert data["usage"]["prompt_tokens"] == 3


def test_models_list(client: TestClient) -> None:
    r = client.get("/v1/models")
    assert r.status_code == 200
    assert r.json()["object"] == "list"
