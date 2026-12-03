"""Domain entity for an audit event.

The audit log answers "who did what, when, and from where." It is an
**append-only record**: it is written, never edited or deleted.

It lives in `domain/` because it is a business concept, not a table detail:
the adapter decides how it is persisted, not what is persisted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class AuditEvent:
    """A fact recorded in the audit log."""

    actor: str
    action: str
    entity: str
    user_id: UUID | None = None
    entidad_id: UUID | None = None
    organization_id: UUID | None = None
    details: dict[str, Any] | None = None
    ip: str | None = None
    user_agent: str | None = None


# Compatibility alias for existing consumers.
EventoAuditoria = AuditEvent
