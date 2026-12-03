from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts import seed_synthetic_portfolio as seeder
from scripts.seed_synthetic_portfolio import (
    FINDINGS,
    _build_chunks,
    _build_risks,
    _build_summaries,
    _check_local_supabase,
)


def test_fixture_transcribes_six_findings_without_inventing_confidence() -> None:
    risks = _build_risks("a" * 64)

    assert len(FINDINGS) == len(risks) == 6
    assert [risk["data"]["code"] for risk in risks] == [
        "C.1",
        "C.2",
        "C.3",
        "C.4",
        "C.5",
        "C.6",
    ]
    assert [risk["data"]["score"] for risk in risks] == [
        9.1,
        8.1,
        7.4,
        5.9,
        4.8,
        2.7,
    ]
    assert all(risk["confidence"] is None for risk in risks)
    assert len({risk["key"] for risk in risks}) == 6
    assert all(risk["data"]["code"] != risk["key"] for risk in risks)


def test_build_chunks_preserve_report_pages_quotes_and_summaries() -> None:
    risks = _build_risks("b" * 64)
    chunks = _build_chunks(risks)
    summaries = _build_summaries(chunks)

    assert [(b["start_page"], b["end_page"]) for b in chunks] == [
        (1, 3),
        (4, 6),
        (7, 9),
        (10, 10),
    ]
    assert [r["evidence"]["pages"][0] for r in risks] == [4, 5, 6, 7, 8, 9]
    assert sum(len(b["structured_data"]) for b in chunks) == 6
    assert len(summaries) == len(chunks)
    assert "synthetic" in summaries[0]["summary"]


def test_fixture_payloads_match_the_current_schema_contract() -> None:
    risks = _build_risks("c" * 64)
    chunks = _build_chunks(risks)

    assert set(risks[0]) == {"key", "title", "description", "data", "evidence", "confidence"}
    assert set(risks[0]["evidence"]) == {"pages", "quote"}
    assert set(chunks[0]) == {"chunk_index", "start_page", "end_page", "summary", "structured_data"}
    assert set(chunks[1]["structured_data"][0]) == {
        "key",
        "title",
        "description",
        "data",
        "evidence",
        "confidence",
    }


def test_direct_postgrest_requests_use_current_english_schema(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    user_id = "00000000-0000-0000-0000-000000000001"
    organization_id = "00000000-0000-0000-0000-000000000002"
    template_id = "00000000-0000-0000-0000-000000000003"
    calls: list[tuple[str, str, dict[str, object]]] = []

    class FakeResponse:
        is_success = True
        status_code = 200
        text = ""

        def __init__(self, data: object = None) -> None:
            self.data = data

        def json(self) -> object:
            return self.data

    class FakeClient:
        def __init__(self, *, timeout: float) -> None:
            assert timeout == 60.0

        def __enter__(self) -> FakeClient:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def get(self, url: str, **kwargs: object) -> FakeResponse:
            calls.append(("GET", url, kwargs))
            if url.endswith("/profiles"):
                return FakeResponse(
                    [
                        {
                            "id": user_id,
                            "organization_id": organization_id,
                            "role": "admin",
                            "first_name": "Demo",
                            "last_name": "Admin",
                            "second_last_name": None,
                            "email": "administrator@example.test",
                        }
                    ]
                )
            if url.endswith("/extraction_templates"):
                params = kwargs["params"]
                if params["organization_id"] == f"eq.{organization_id}":
                    return FakeResponse([])
                if params["organization_id"] == "is.null":
                    return FakeResponse(
                        [
                            {
                                "id": template_id,
                                "name": "Generic v1",
                                "version": 1,
                                "schema": {},
                                "instruction": "Do not invent values.",
                            }
                        ]
                    )
            raise AssertionError(f"Unexpected GET {url}")

        def patch(self, url: str, **kwargs: object) -> FakeResponse:
            calls.append(("PATCH", url, kwargs))
            return FakeResponse()

        def post(self, url: str, **kwargs: object) -> FakeResponse:
            calls.append(("POST", url, kwargs))
            return FakeResponse()

    monkeypatch.setattr(
        seeder,
        "get_config",
        lambda: SimpleNamespace(
            supabase_url="http://127.0.0.1:54321",
            supabase_service_role_key="local-service-role-key",
        ),
    )
    monkeypatch.setattr(seeder.httpx, "Client", FakeClient)
    pdf = tmp_path / "synthetic.pdf"
    pdf.write_bytes(b"synthetic fixture bytes")

    seeder.run(pdf, "administrator@example.test")

    table_names = {url.rsplit("/", maxsplit=1)[-1] for _, url, _ in calls if "/rest/v1/" in url}
    assert table_names == {
        "profiles",
        "extraction_templates",
        "documents",
        "document_analyses",
        "chunks",
        "risks",
        "jobs",
        "job_activities",
    }
    payloads = {
        (method, url.rsplit("/", maxsplit=1)[-1]): kwargs.get("json")
        for method, url, kwargs in calls
        if "/rest/v1/" in url and kwargs.get("json") is not None
    }
    assert set(payloads[("POST", "documents")]) == {
        "id",
        "user_id",
        "organization_id",
        "file_name",
        "sha256_hash",
        "file_path",
        "size_bytes",
        "mime_type",
        "total_pages",
        "processing_mode",
        "status",
        "archived_at",
        "service",
        "service_version",
        "evaluation_name",
        "default_owner_name",
        "default_owner_email",
        "report_date",
        "due_date",
    }
    analysis = payloads[("POST", "document_analyses")]
    assert {
        "document_id",
        "user_id",
        "template_id",
        "template_version",
        "model",
        "total_chunks",
        "executive_summary",
        "risks",
        "summaries",
    } <= set(analysis)
    assert set(analysis["summaries"][0]) == {"index", "pages", "summary", "structured_data"}
    assert {
        "document_id",
        "user_id",
        "chunk_index",
        "start_page",
        "end_page",
        "summary",
        "structured_data",
    } == set(payloads[("POST", "chunks")][0])
    assert {
        "document_id",
        "analysis_id",
        "key",
        "title",
        "description",
        "confidence",
        "evidence",
        "data",
        "detected_in_analysis",
    } <= set(payloads[("POST", "risks")][0])
    assert {
        "document_id",
        "user_id",
        "type",
        "status",
        "progress",
        "current_step",
        "mode",
        "started_at",
        "finished_at",
        "duration_ms",
    } <= set(payloads[("POST", "jobs")])
    assert {"job_id", "report_id", "type", "message", "duration_ms"} <= set(
        payloads[("POST", "job_activities")]
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://example.supabase.co",
        "http://127.0.0.1:54322",
        "http://localhost:54321/path",
    ],
)
def test_seeder_rejects_non_local_supabase_targets(url: str) -> None:
    with pytest.raises(RuntimeError, match="only writes to local Supabase"):
        _check_local_supabase(url)


def test_seeder_accepts_local_stack_url() -> None:
    _check_local_supabase("http://127.0.0.1:54321")
