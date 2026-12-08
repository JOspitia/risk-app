"""The temporary DeepSeek proxy returns the truncation metadata (ADR-94).

The client cannot tell a truncated completion from an invalid one unless the
proxy forwards `finish_reason` and the output tokens. Without them a truncated
answer is retried unchanged and the analysis fails.

No test reaches the provider: the HTTP client of the proxy is replaced, so the
code under test is the response the client receives.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, ClassVar

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.http.routers import inference
from app.config import Config
from app.main import create_app

from .conftest import FakeDatabase

pytestmark = pytest.mark.unit

REQUEST_BODY: dict[str, Any] = {
    "model": "deepseek-chat",
    "messages": [
        {"role": "system", "content": "Return only valid JSON."},
        {"role": "user", "content": "document text that must never be echoed"},
    ],
    "temperature": 0.1,
    "max_tokens": 1536,
}


class FakeProviderClient:
    """The client the proxy opens: it answers with the configured payload."""

    payload: ClassVar[dict[str, Any]] = {}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    async def __aenter__(self) -> FakeProviderClient:
        return self

    async def __aexit__(self, *exception: Any) -> bool:
        return False

    async def post(self, url: str, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("POST", url)
        return httpx.Response(200, json=self.payload, request=request)


@pytest.fixture
def proxy_client(
    database: FakeDatabase,
    test_config: Config,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    """The application with the proxy configured and the provider replaced."""
    config = test_config.model_copy(update={"deepseek_api_key": "test-provider-key"})
    http = httpx.AsyncClient(
        base_url=f"{config.supabase_url}/rest/v1/",
        headers={"apikey": config.supabase_anon_key},
        transport=httpx.MockTransport(database.handle),
    )
    monkeypatch.setattr(
        inference,
        "httpx",
        SimpleNamespace(AsyncClient=FakeProviderClient, HTTPError=httpx.HTTPError),
    )
    with TestClient(create_app(config=config, http_client=http)) as client:
        yield client


def _post(client: TestClient, token: str) -> httpx.Response:
    return client.post(
        "/api/v1/inference/deepseek",
        json=REQUEST_BODY,
        headers={"Authorization": f"Bearer {token}"},
    )


def test_the_proxy_returns_the_finish_reason_and_the_output_tokens(
    proxy_client: TestClient,
    test_token: Any,
) -> None:
    """A truncated completion reaches the client as a truncated completion."""
    FakeProviderClient.payload = {
        "choices": [
            {"message": {"content": '{"summary": "cut'}, "finish_reason": "length"},
        ],
        "usage": {"completion_tokens": 1536},
    }

    data = _post(proxy_client, test_token()).json()["data"]

    assert data["content"] == '{"summary": "cut'
    assert data["finish_reason"] == "length"
    assert data["completion_tokens"] == 1536


def test_the_proxy_keeps_a_complete_answer_complete(
    proxy_client: TestClient,
    test_token: Any,
) -> None:
    FakeProviderClient.payload = {
        "choices": [{"message": {"content": '{"summary": "done"}'}, "finish_reason": "stop"}],
        "usage": {"completion_tokens": 42},
    }

    data = _post(proxy_client, test_token()).json()["data"]

    assert data["finish_reason"] == "stop"
    assert data["completion_tokens"] == 42


def test_the_proxy_reports_absent_metadata_as_null(
    proxy_client: TestClient,
    test_token: Any,
) -> None:
    """A provider that sends no metadata must not break the response."""
    FakeProviderClient.payload = {"choices": [{"message": {"content": '{"summary": "done"}'}}]}

    data = _post(proxy_client, test_token()).json()["data"]

    assert data["finish_reason"] is None
    assert data["completion_tokens"] is None


def test_the_proxy_answers_503_when_the_completion_is_empty(
    proxy_client: TestClient,
    test_token: Any,
) -> None:
    FakeProviderClient.payload = {"choices": [{"message": {"content": ""}}]}

    response = _post(proxy_client, test_token())

    assert response.status_code == 503


def test_the_proxy_never_returns_the_key_or_the_document_text(
    proxy_client: TestClient,
    test_token: Any,
) -> None:
    FakeProviderClient.payload = {
        "choices": [{"message": {"content": '{"summary": "done"}'}, "finish_reason": "stop"}],
        "usage": {"completion_tokens": 12},
    }

    body = _post(proxy_client, test_token()).text

    assert "test-provider-key" not in body
    assert "document text that must never be echoed" not in body
    assert json.loads(body)["success"] is True
