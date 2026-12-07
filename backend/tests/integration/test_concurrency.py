"""Concurrency: N simultaneous creations and N writes to one row (Gate 8).

The requests are sent at the same time through the public HTTP interface, so
the database, the HTTP layer, and the use cases all take part in the race.

Two properties are checked:

- **No lost creation**: every simultaneous creation succeeds, produces its own
  document, and every document can be read afterwards.
- **No lost write**: the concurrent writes to one row leave the row with one
  complete write, never with a mixture of two, and the monotonic progress of
  the job keeps the highest value.
"""

from __future__ import annotations

import asyncio
import uuid

import httpx
import pytest

from app.main import create_app

from .conftest import IntegrationUser

pytestmark = pytest.mark.integration

# The number of requests sent at the same time.
CONCURRENT_REQUESTS = 10


def _headers(user: IntegrationUser) -> dict[str, str]:
    """The authentication header of a test user."""
    return {"Authorization": f"Bearer {user.token}"}


def _body(**changes: object) -> dict[str, object]:
    """Build a document registration body with a unique hash."""
    body: dict[str, object] = {
        "file_name": "concurrent-report.pdf",
        "sha256": uuid.uuid4().hex * 2,
        "total_pages": 1,
        "size_bytes": 1024,
        "mime_type": "application/pdf",
        "service": "Example service",
        "service_version": "1.0",
        "evaluation_name": "Concurrent report",
        "default_owner_name": "Test Owner",
        "default_owner_email": "owner@example.com",
    }
    body.update(changes)
    return body


async def test_n_simultaneous_creations_lose_nothing(
    test_user,
    local_config,
) -> None:
    """N documents created at the same time all exist afterwards."""
    user = test_user()
    app = create_app(config=local_config)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            responses = await asyncio.gather(
                *[
                    client.post(
                        "/api/v1/documents",
                        json=_body(file_name=f"concurrent-{index}.pdf"),
                        headers=_headers(user),
                    )
                    for index in range(CONCURRENT_REQUESTS)
                ]
            )

            assert [response.status_code for response in responses] == [201] * (
                CONCURRENT_REQUESTS
            ), [response.text[:200] for response in responses]

            document_ids = [response.json()["data"]["document_id"] for response in responses]
            assert len(set(document_ids)) == CONCURRENT_REQUESTS

            # Every document is readable, and the listing shows all of them.
            reads = await asyncio.gather(
                *[
                    client.get(
                        f"/api/v1/documents/{document_id}",
                        headers=_headers(user),
                    )
                    for document_id in document_ids
                ]
            )
            assert [read.status_code for read in reads] == [200] * CONCURRENT_REQUESTS
            assert {read.json()["data"]["document_id"] for read in reads} == set(document_ids)

            listing = await client.get(
                "/api/v1/documents",
                params={"scope": "my_documents", "size": 100},
                headers=_headers(user),
            )
            assert listing.status_code == 200, listing.text
            listed = {document["document_id"] for document in listing.json()["data"]["documents"]}
            assert set(document_ids) <= listed
    finally:
        http_client = getattr(app.state, "http_client", None)
        if http_client is not None:
            await http_client.aclose()


async def test_n_concurrent_writes_to_one_row_lose_nothing(
    test_user,
    local_config,
) -> None:
    """The concurrent writes to one row leave the row with one complete write."""
    user = test_user()
    app = create_app(config=local_config)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            created = await client.post(
                "/api/v1/documents",
                json=_body(file_name="target-report.pdf"),
                headers=_headers(user),
            )
            assert created.status_code == 201, created.text
            document_id = created.json()["data"]["document_id"]

            # Each write replaces the metadata of the same row.
            writes = [
                {
                    "file_name": f"target-report-{index}.pdf",
                    "sha256": uuid.uuid4().hex * 2,
                    "total_pages": index + 1,
                    "size_bytes": 1024,
                    "mime_type": "application/pdf",
                }
                for index in range(CONCURRENT_REQUESTS)
            ]
            responses = await asyncio.gather(
                *[
                    client.post(
                        f"/api/v1/documents/{document_id}/verify-retry",
                        json=write,
                        headers=_headers(user),
                    )
                    for write in writes
                ]
            )

            assert all(response.status_code < 500 for response in responses), [
                response.text[:200] for response in responses
            ]
            assert all(response.status_code == 200 for response in responses), [
                response.text[:200] for response in responses
            ]

            # The row holds one of the writes, complete: no mixture of two.
            detail = await client.get(
                f"/api/v1/documents/{document_id}",
                headers=_headers(user),
            )
            assert detail.status_code == 200, detail.text
            data = detail.json()["data"]
            written = {(write["file_name"], write["total_pages"]) for write in writes}
            assert (data["file_name"], data["total_pages"]) in written
    finally:
        http_client = getattr(app.state, "http_client", None)
        if http_client is not None:
            await http_client.aclose()


async def test_concurrent_progress_reports_keep_the_highest_value(
    test_user,
    local_config,
) -> None:
    """The concurrent reports of one job keep the highest progress."""
    user = test_user()
    app = create_app(config=local_config)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            created = await client.post(
                "/api/v1/documents",
                json=_body(file_name="progress-report.pdf"),
                headers=_headers(user),
            )
            assert created.status_code == 201, created.text
            document_id = created.json()["data"]["document_id"]

            opened = await client.post(
                "/api/v1/jobs",
                json={"document_id": document_id},
                headers=_headers(user),
            )
            assert opened.status_code == 201, opened.text
            job_id = opened.json()["data"]["id"]

            progresses = [
                round(100 * (index + 1) / CONCURRENT_REQUESTS)
                for index in range(CONCURRENT_REQUESTS)
            ]
            responses = await asyncio.gather(
                *[
                    client.post(
                        f"/api/v1/jobs/{job_id}/progress",
                        json={
                            "status": "in_progress",
                            "progress": progress,
                            "current_step": step,
                        },
                        headers=_headers(user),
                    )
                    for index, progress in enumerate(progresses)
                    for step in [
                        f"Block {index + 1} of {CONCURRENT_REQUESTS} analyzed. Pages 1-1."
                    ]
                ]
            )

            assert all(response.status_code < 500 for response in responses), [
                response.text[:200] for response in responses
            ]
            assert all(response.status_code == 200 for response in responses), [
                response.text[:200] for response in responses
            ]

            final = await client.get(f"/api/v1/jobs/{job_id}", headers=_headers(user))
            assert final.status_code == 200, final.text
            assert final.json()["data"]["progress"] == max(progresses)
    finally:
        http_client = getattr(app.state, "http_client", None)
        if http_client is not None:
            await http_client.aclose()
