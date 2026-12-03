"""Query results: document list, details, analysis, and chunks (HU-09)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from .conftest import IntegrationUser, SupabaseAdmin

pytestmark = pytest.mark.integration


def _register(client: TestClient, user: IntegrationUser, **changes: object):
    body: dict[str, object] = {
        "file_name": "report.pdf",
        "sha256": uuid.uuid4().hex * 2,
        "total_pages": 3,
        "size_bytes": 256,
        "mime_type": "application/pdf",
        "service": "Example service",
        "service_version": "1.0",
        "evaluation_name": "Example report",
        "default_owner_name": "Test Owner",
        "default_owner_email": "owner@example.com",
    }
    body.update(changes)
    return client.post(
        "/api/v1/documents",
        json=body,
        headers={"Authorization": f"Bearer {user.token}"},
    )


def _listar(client: TestClient, user: IntegrationUser, **query: object):
    parametros = {key: str(valor) for key, valor in query.items()}
    return client.get(
        "/api/v1/documents",
        params=parametros,
        headers={"Authorization": f"Bearer {user.token}"},
    )


def test_listing_returns_documents_and_page_metadata(
    client: TestClient,
    test_user,
) -> None:
    """CA-03: the page includes the metadata required by the UI."""
    user = test_user()
    assert _register(client, user).status_code == 201
    assert _register(client, user, file_name="otro.pdf").status_code == 201

    response = _listar(client, user)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["success"] is True
    assert body["page"] == 1
    assert body["size"] == 20
    assert body["total"] >= 2
    assert body["totalPages"] >= 1
    assert body["hasNext"] is False
    assert body["hasPrevious"] is False
    assert len(body["data"]["documents"]) >= 2


def test_pagination_is_clamped_instead_of_rejected(
    client: TestClient,
    test_user,
) -> None:
    """SP-05, SP-06, and SP-07: out-of-range parameters are clamped."""
    user = test_user()

    response = _listar(client, user, page=0, size=500)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["page"] == 1
    assert body["size"] == 100

    vacio = _listar(client, user, page=999, size=10)
    assert vacio.status_code == 200, vacio.text
    assert vacio.json()["data"]["documents"] == []
    assert vacio.json()["totalPages"] == 0
    assert vacio.json()["hasNext"] is False


def test_listing_does_not_expose_bucket_path(
    client: TestClient,
    test_user,
) -> None:
    """CA-14: the private bucket path is not exposed by the API."""
    user = test_user()
    assert _register(client, user).status_code == 201

    response = _listar(client, user)

    assert response.status_code == 200, response.text
    assert "file_path" not in response.text
    assert "sha256_hash" not in response.text


def test_personal_document_without_organization_is_listed(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """The organization_id column is nullable even for organization members."""
    user = test_user()
    admin.insert(
        "documents",
        {
            "user_id": user.id,
            "organization_id": None,
            "file_name": "personal.pdf",
            "sha256_hash": uuid.uuid4().hex * 2,
            "total_pages": 1,
            "size_bytes": 128,
            "processing_mode": "browser_local",
            "status": "completed",
        },
    )

    response = _listar(client, user)

    assert response.status_code == 200, response.text
    assert [
        document["file_name"] for document in response.json()["data"]["documents"]
    ] == ["personal.pdf"]


def test_analyst_without_view_all_permission_sees_only_own_documents_with_organization_filter(
    client: TestClient,
    test_user,
) -> None:
    """SP-04: without permission, the organization filter does not widen the query."""
    user = test_user()
    companero = test_user(organization_id=user.organization_id)
    propio = _register(client, user, file_name="propio.pdf")
    foreign_user = _register(client, companero, file_name="companero.pdf")
    assert propio.status_code == 201, propio.text
    assert foreign_user.status_code == 201, foreign_user.text

    response = _listar(client, user, scope="organization")

    assert response.status_code == 200, response.text
    documents = response.json()["data"]["documents"]
    assert [document["file_name"] for document in documents] == ["owned.pdf"]


def test_details_show_job_progress(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-10: the details include the job's progress and current step."""
    user = test_user()
    registro = _register(client, user)
    document_id = registro.json()["data"]["document_id"]
    admin.insert(
        "jobs",
        {
            "document_id": document_id,
            "user_id": user.id,
            "type": "analysis",
            "status": "in_progress",
            "progress": 40,
            "current_step": "Analyzing chunk 7 of 34",
            "mode": "browser_local",
        },
    )

    response = client.get(
        f"/api/v1/documents/{document_id}",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 200, response.text
    job = response.json()["data"]["trabajo"]
    assert job["progress"] == 40
    assert job["current_step"] == "Analyzing chunk 7 of 34"


def test_status_filter_clamps_listing(
    client: TestClient,
    test_user,
) -> None:
    user = test_user()
    assert _register(client, user).status_code == 201

    response = _listar(client, user, status="completed")

    assert response.status_code == 200, response.text
    assert response.json()["data"]["documents"] == []


def test_document_from_another_organization_returns_404(
    client: TestClient,
    test_user,
) -> None:
    """SP-02: the response does not confirm that the identifier exists."""
    user = test_user()
    otro_user = test_user()
    registro = _register(client, otro_user)
    otro_id = registro.json()["data"]["document_id"]

    detalle = client.get(
        f"/api/v1/documents/{otro_id}",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert detalle.status_code == 404, detalle.text


def test_missing_document_view_permission_returns_403(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """SP-03: a missing permission is denied."""
    user = test_user()
    admin.delete("role_permissions", {"role": "eq.analyst", "permission": "eq.documents.view"})
    try:
        response = _listar(client, user)

        assert response.status_code == 403, response.text
        assert response.json()["errors"][0]["codigo"] == "forbidden"
    finally:
        admin.insert("role_permissions", {"role": "analyst", "permission": "documents.view"})


def test_details_are_denied_before_lookup_without_document_view_permission(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-02: without read permission, details return 403 even when the document exists."""
    user = test_user()
    registro = _register(client, user)
    document_id = registro.json()["data"]["document_id"]
    admin.delete("role_permissions", {"role": "eq.analyst", "permission": "eq.documents.view"})
    try:
        response = client.get(
            f"/api/v1/documents/{document_id}",
            headers={"Authorization": f"Bearer {user.token}"},
        )

        assert response.status_code == 403, response.text
        assert response.json()["errors"][0]["codigo"] == "forbidden"
    finally:
        admin.insert("role_permissions", {"role": "analyst", "permission": "documents.view"})


def test_document_without_analysis_returns_404(
    client: TestClient,
    test_user,
) -> None:
    """SP-11: never return an empty analysis."""
    user = test_user()
    registro = _register(client, user)
    document_id = registro.json()["data"]["document_id"]

    response = client.get(
        f"/api/v1/documents/{document_id}/analysis",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 404, response.text


def test_analysis_is_retrieved_without_exposing_bucket_path(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """The analysis is returned through the DTO: our wrapper contains template-defined `data`."""
    user = test_user()
    registro = _register(client, user)
    document_id = registro.json()["data"]["document_id"]
    admin.insert(
        "document_analyses",
        {
            "document_id": document_id,
            "user_id": str(user.id),
            "template_id": None,
            "template_version": 1,
            "model": "prueba",
            "total_chunks": 1,
            "executive_summary": "Test executive summary.",
            "risks": [
                {
                    "key": "r-1",
                    "title": "Finding",
                    "description": "Verifiable description.",
                    "data": {"categoria": "operativo"},
                    "evidence": {"paginas": [1], "cita": "Literal quote"},
                    "confidence": "alta",
                    "user_id": str(user.id),
                    "sha256_hash": "no-debe-salir",
                    "file_path": "organizations/privado/documento.pdf",
                }
            ],
            "summaries": [{"chunk_index": 0, "paginas": "1-3", "resumen": "Chunk summary."}],
        },
    )

    response = client.get(
        f"/api/v1/documents/{document_id}/analysis",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["total_chunks"] == 1
    assert data["executive_summary"] == "Test executive summary."
    assert data["risks"][0]["key"] == "r-1"
    assert data["summaries"][0]["pages"] == "1-3"
    assert "file_path" not in response.text
    assert "user_id" not in response.text


def test_chunks_identify_the_source_page_of_each_value(
    client: TestClient,
    test_user,
    admin: SupabaseAdmin,
) -> None:
    """CA-09: each chunk's details identify the page each piece of data came from."""
    user = test_user()
    registro = _register(client, user)
    document_id = registro.json()["data"]["document_id"]
    for chunk_index, (inicio, fin) in enumerate(((1, 3), (3, 5))):
        admin.insert(
            "chunks",
            {
                "document_id": document_id,
                "user_id": str(user.id),
                "chunk_index": chunk_index,
                "start_page": inicio,
                "end_page": fin,
                "summary": f"Chunk summary {chunk_index}.",
                "structured_data": [],
            },
        )

    response = client.get(
        f"/api/v1/documents/{document_id}/chunks",
        headers={"Authorization": f"Bearer {user.token}"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    chunks = body["data"]["chunks"]
    assert [chunk["pages"] for chunk in chunks] == ["1-3", "3-5"]
    assert chunks[0]["summary"] == "Chunk summary 0."
