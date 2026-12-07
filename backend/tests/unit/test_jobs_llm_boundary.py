"""No LLM call leaves the controlled environment (Gate 6).

The proof is **static where the fact is static** and **runtime where the fact
is runtime**:

- The backend has no server-side LLM adapter: `app/adapters/llm` is a
  docstring-only package, so there is no adapter that could reach a provider.
- No module of the backend imports a third-party LLM SDK, and the only
  third-party host named in the backend is the documented opt-in proxy
  (ADR-63 and ADR-66).
- That proxy is opt-in: without `DEEPSEEK_API_KEY` it answers 503 and makes
  **no outbound call**, which the test proves by making any outbound call
  fail.
- The model call happens in the browser: the frontend loads WebLLM in a Web
  Worker, and the backend's only execution mode is `browser_local`.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Config

APP_DIR = Path(__file__).resolve().parents[2] / "app"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_SERVICES = REPOSITORY_ROOT / "frontend" / "src" / "services"
LLM_PACKAGE = APP_DIR / "adapters" / "llm"

# SDKs that would send a prompt or a document to a provider from the server.
THIRD_PARTY_LLM_SDKS = (
    "openai",
    "anthropic",
    "google.generativeai",
    "google",
    "genai",
    "ollama",
    "litellm",
    "llama_cpp",
    "transformers",
    "huggingface_hub",
    "cohere",
    "mistralai",
)

# The only host outside the project's own infrastructure the backend names.
DOCUMENTED_PROXY_HOST = "api.deepseek.com"


def _python_files(root: Path) -> list[Path]:
    """Return the Python files under `root`, ignoring caches."""
    return sorted(path for path in root.rglob("*.py") if "__pycache__" not in path.parts)


def _imported_modules(path: Path) -> set[str]:
    """Return the absolute module names imported by a file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module)
    return imported


def _url_literals(root: Path) -> list[str]:
    """Return the URL literals written in the source of `root`."""
    urls: list[str] = []
    for path in _python_files(root):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.startswith(("http://", "https://"))
            ):
                urls.append(node.value)
    return urls


def test_the_backend_has_no_server_side_llm_adapter() -> None:
    """The LLM port has no adapter: the package holds only its documentation."""
    modules = list(LLM_PACKAGE.glob("*.py"))

    assert [path.name for path in modules] == ["__init__.py"]

    tree = ast.parse((LLM_PACKAGE / "__init__.py").read_text(encoding="utf-8"))
    definitions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]

    assert definitions == []
    assert imports == []


def test_no_module_of_the_backend_imports_a_third_party_llm_sdk() -> None:
    """No provider SDK is reachable from the backend."""
    offenders: list[str] = []
    for path in _python_files(APP_DIR):
        for module in _imported_modules(path):
            root = module.split(".")[0]
            if root in THIRD_PARTY_LLM_SDKS or module in THIRD_PARTY_LLM_SDKS:
                offenders.append(f"{path.relative_to(APP_DIR)} imports {module}")

    assert offenders == []


def test_the_only_third_party_host_named_by_the_backend_is_the_documented_proxy() -> None:
    """The DeepSeek proxy is the single documented exception (ADR-63, ADR-66)."""
    hosts = {url.split("//", 1)[1].split("/", 1)[0] for url in _url_literals(APP_DIR)}

    assert hosts == {DOCUMENTED_PROXY_HOST}


def test_the_deepseek_proxy_is_opt_in_and_makes_no_call_without_a_key(
    client: TestClient,
    test_token: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without `DEEPSEEK_API_KEY` the proxy answers 503 and calls nothing."""
    from app.adapters.http.routers import inference

    class ForbiddenClient:
        """Any outbound attempt fails the test."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError("The proxy attempted an outbound call")

    monkeypatch.setattr(inference.httpx, "AsyncClient", ForbiddenClient)

    response = client.post(
        "/api/v1/inference/deepseek",
        json={
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": "prompt"}],
            "temperature": 0.1,
            "max_tokens": 512,
        },
        headers={"Authorization": f"Bearer {test_token()}"},
    )

    assert response.status_code == 503, response.text
    assert "DeepSeek" in response.json()["message"]


def test_the_deepseek_key_is_not_configured_by_default() -> None:
    """The proxy stays off until an operator configures the key."""
    config = Config(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="pub",
        supabase_service_role_key="srv",
        supabase_jwt_secret="secret",
    )

    assert config.deepseek_api_key is None


def test_the_model_call_happens_in_the_browser() -> None:
    """The browser runs the model: WebLLM in a Web Worker, `browser_local` only."""
    engine = (FRONTEND_SERVICES / "webllmAnalysisEngine.ts").read_text(encoding="utf-8")
    worker = (FRONTEND_SERVICES / "webllm.worker.ts").read_text(encoding="utf-8")
    package = json.loads(
        (REPOSITORY_ROOT / "frontend" / "package.json").read_text(encoding="utf-8")
    )

    assert "@mlc-ai/web-llm" in engine
    assert "new Worker(" in engine
    assert "webllm.worker.ts" in engine
    assert "webllm" in worker.lower()
    assert "@mlc-ai/web-llm" in package["dependencies"]

    # The backend's domain knows a single execution mode, and it is the browser.
    from app.domain.entities.model_configuration import ExecutionMode

    assert [mode.value for mode in ExecutionMode] == ["browser_local"]
