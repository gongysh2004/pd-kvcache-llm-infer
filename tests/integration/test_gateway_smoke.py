"""T016 optional GPU smoke — skipped without MODEL_PATH."""

import os

import pytest

pytestmark = pytest.mark.gpu


@pytest.mark.skipif(not os.environ.get("MODEL_PATH"), reason="MODEL_PATH not set")
def test_real_model_one_completion() -> None:
    from fastapi.testclient import TestClient

    from testvllm.main import create_app

    app = create_app()
    client = TestClient(app)
    r = client.post(
        "/v1/chat/completions",
        json={
            "model": "default",
            "messages": [{"role": "user", "content": "Say hi in one word."}],
            "max_tokens": 16,
            "stream": False,
        },
    )
    assert r.status_code == 200
    assert r.json()["choices"][0]["message"]["content"]
