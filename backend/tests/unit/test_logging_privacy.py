"""No document content or extracted text reaches the logs (Gate 2 and Gate 10).

The proof has two halves:

- **Backend, at runtime**: the HTTP middleware and the error handlers are
  exercised with a request that carries a marker standing for the document
  text. No log record may contain the marker.
- **Browser, statically**: the pipeline services write nothing through the
  browser console, so the extracted text cannot leave the page that way. The
  browser has no telemetry or analytics SDK either.

The marker is a fake secret, not a document: it never leaves the test.
"""

from __future__ import annotations

import ast
import json
import logging
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.http.deps import list_jobs_use_case
from app.config import Config
from app.main import create_app

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
FRONTEND_SERVICES = REPOSITORY_ROOT / "frontend" / "src" / "services"
BACKEND_APP = Path(__file__).resolve().parents[2] / "app"

# Stands for the extracted text of a document.
MARKER = "CONFIDENTIAL-EXTRACTED-TEXT-8f21c0"

# The services that read the document and produce the analysis.
PIPELINE_SERVICES = (
    "pdfPipeline.ts",
    "textPipeline.ts",
    "analysisPipeline.ts",
    "analysisOutbox.ts",
    "analysisQueue.ts",
    "browserAnalysisEngine.ts",
    "webllmAnalysisEngine.ts",
    "documentUpload.ts",
    "deepseekAnalysisEngine.ts",
)

# Libraries that would carry a trace or a metric out of the process.
OBSERVABILITY_LIBRARIES = (
    "opentelemetry",
    "prometheus_client",
    "sentry_sdk",
    "datadog",
    "newrelic",
    "elasticapm",
    "loguru",
)


@pytest.fixture
def logging_client(
    database: Any,
    test_config: Config,
) -> Iterator[TestClient]:
    """The real application, with the unexpected errors kept as responses.

    `raise_server_exceptions=False` lets the global error handler answer the
    request instead of the test client re-raising: the handler is part of what
    the test exercises.
    """
    http = httpx.AsyncClient(
        base_url=f"{test_config.supabase_url}/rest/v1/",
        headers={"apikey": test_config.supabase_anon_key},
        transport=httpx.MockTransport(database.handle),
    )
    with TestClient(
        create_app(config=test_config, http_client=http),
        raise_server_exceptions=False,
    ) as client:
        yield client


def _log_text(records: list[logging.LogRecord]) -> str:
    """Render the records the way a log handler would."""
    return "\n".join(record.getMessage() for record in records)


def test_no_document_text_reaches_the_logs(
    logging_client: TestClient,
    test_token: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The middleware and the error handlers never log the document text."""
    caplog.set_level(logging.DEBUG)

    # 1. The authentication filter rejects a token and logs the reason only.
    rejected = logging_client.get(
        "/api/v1/jobs",
        headers={"Authorization": f"Bearer {MARKER}"},
    )
    assert rejected.status_code == 401

    # 2. The request schema refuses free text in a progress message.
    free_text = logging_client.post(
        "/api/v1/jobs/33333333-3333-4333-8333-333333333333/progress",
        json={
            "status": "in_progress",
            "progress": 10,
            "current_step": "Extracting text",
            "activities": [
                {
                    "report_id": MARKER,
                    "type": "chunk",
                    "message": MARKER,
                    "start_page": 1,
                    "end_page": 1,
                    "duration_ms": 10,
                }
            ],
        },
        headers={"Authorization": f"Bearer {test_token()}"},
    )
    assert free_text.status_code == 422
    assert MARKER not in free_text.text

    # 3. The document registration carries the marker as metadata.
    registration = logging_client.post(
        "/api/v1/documents",
        json={
            "file_name": f"{MARKER}.pdf",
            "sha256": "a" * 64,
            "total_pages": 1,
            "size_bytes": 1024,
            "mime_type": "application/pdf",
            "service": MARKER,
            "service_version": "1.0",
            "evaluation_name": MARKER,
            "default_owner_name": MARKER,
            "default_owner_email": "owner@example.com",
        },
        headers={"Authorization": f"Bearer {test_token()}"},
    )
    assert registration.status_code < 500

    # 3b. The analysis registration carries the extracted text of the browser.
    analysis = logging_client.post(
        "/api/v1/documents/55555555-5555-4555-8555-555555555555/analysis",
        json={
            "template_id": "66666666-6666-4666-8666-666666666666",
            "template_version": 1,
            "executive_summary": MARKER,
            "risks": [],
            "summaries": [
                {
                    "index": 0,
                    "start_page": 1,
                    "end_page": 1,
                    "summary": MARKER,
                    "items": [],
                }
            ],
        },
        headers={"Authorization": f"Bearer {test_token()}"},
    )
    assert analysis.status_code < 500

    # 4. The global error handler answers an unexpected failure.
    def failing_dependency() -> None:
        raise RuntimeError("the dependency failed")

    logging_client.app.dependency_overrides[list_jobs_use_case] = failing_dependency
    try:
        unexpected = logging_client.get(
            "/api/v1/jobs",
            headers={"Authorization": f"Bearer {test_token()}"},
        )
    finally:
        logging_client.app.dependency_overrides.clear()
    assert unexpected.status_code == 500

    assert caplog.records, "the exercised paths logged nothing at all"
    logged = _log_text(caplog.records)
    # The two logging paths really ran: the test is not vacuous.
    assert "Token rejected" in logged
    assert "Unhandled failure" in logged
    assert MARKER not in logged
    assert MARKER not in caplog.text


def test_the_backend_has_no_trace_or_metrics_exporter() -> None:
    """Nothing in the backend sends a trace or a metric outside the process."""
    imported: set[str] = set()
    for path in BACKEND_APP.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                imported.add(node.module.split(".")[0])

    assert sorted(imported & set(OBSERVABILITY_LIBRARIES)) == []


def _code_without_comments(source: str) -> str:
    """Remove the comments, so a mention in a comment is not a call."""
    without_blocks = re.sub(r"/\*.*?\*/", " ", source, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", " ", without_blocks)


def test_the_pipeline_services_do_not_write_through_the_console() -> None:
    """The browser pipeline writes nothing to the console.

    The console is the one sink a browser application cannot audit later: a
    message written there leaves the page and lands in the user's device
    tools. The pipeline services must not call it, so the extracted text
    cannot travel that way.
    """
    offenders: list[str] = []
    for name in PIPELINE_SERVICES:
        source = _code_without_comments((FRONTEND_SERVICES / name).read_text(encoding="utf-8"))
        for number, line in enumerate(source.splitlines(), start=1):
            if re.search(r"\bconsole\s*\.", line):
                offenders.append(f"{name}:{number}")

    assert offenders == []


def test_the_frontend_has_no_telemetry_or_analytics_dependency() -> None:
    """The browser sends no trace and no metric to a third party."""
    package = json.loads(
        (REPOSITORY_ROOT / "frontend" / "package.json").read_text(encoding="utf-8")
    )
    dependencies = {
        name.lower()
        for name in (*package.get("dependencies", {}), *package.get("devDependencies", {}))
    }

    forbidden = (
        "@sentry",
        "opentelemetry",
        "prom-client",
        "datadog",
        "newrelic",
        "bugsnag",
        "logrocket",
        "mixpanel",
        "amplitude",
        "google-analytics",
    )

    assert [name for name in dependencies if any(item in name for item in forbidden)] == []
