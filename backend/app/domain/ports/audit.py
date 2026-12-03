"""Output port for the audit log.

The audit log is **append-only**: it is written, never edited or deleted.
"""

from __future__ import annotations

from typing import Protocol

from app.domain.entities.audit import AuditEvent


class AuditRepository(Protocol):
    """Writes to the audit log."""

    async def record(self, event: AuditEvent) -> None:
        """Persist the event in the audit log.

        The event's `user_id` must match the actor; the database policy
        rejects any other value.
        """
        ...
