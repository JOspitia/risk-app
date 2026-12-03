"""Registered private document for analysis."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID


@dataclass(frozen=True)
class Document:
    """Persisted metadata; PDF content is never part of the domain."""

    id: UUID
    user_id: UUID
    organization_id: UUID | None
    file_name: str
    hash_sha256: str
    total_pages: int
    size_bytes: int
    storage_path: str | None = None
    mime_type: str = "application/pdf"
    archived_at: datetime | None = None
    status: str = "in_progress"
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    service: str | None = None
    service_version: str | None = None
    assessment_name: str | None = None
    default_owner_name: str | None = None
    default_owner_email: str | None = None
    report_date: date | None = None
    expiration_date: date | None = None
    source_pentest_id: UUID | None = None
