"""T022 split worker health (no model load)."""

import pytest
from fastapi.testclient import TestClient

from testvllm.config import get_settings
from testvllm.workers.decode_service import create_decode_app
from testvllm.workers.prefill_service import create_prefill_app


@pytest.fixture(autouse=True)
def clear_settings() -> None:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_prefill_health(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODEL_PATH", raising=False)
    app = create_prefill_app()
    with TestClient(app) as c:
        r = c.get("/health")
    assert r.status_code == 200
    assert r.json()["role"] == "prefill"


def test_decode_health(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODEL_PATH", raising=False)
    app = create_decode_app()
    with TestClient(app) as c:
        r = c.get("/health")
    assert r.status_code == 200
    assert r.json()["role"] == "decode"
