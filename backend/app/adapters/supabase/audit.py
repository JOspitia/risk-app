"""Supabase output adapter for the audit log.

Writes use the **user's JWT**: the `audit_log` policy rejects another
person's `user_id`, and the database enforces that constraint.

The audit log is **append-only**: events are inserted, never updated or
deleted.
"""

from __future__ import annotations

import ipaddress
from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.domain.entities.audit import AuditEvent

AUDIT_TABLE = "audit_log"


class SupabaseAuditRepository:
    """Implements the audit port through PostgREST."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def record(self, event: AuditEvent) -> None:
        await self._client.insert(AUDIT_TABLE, _map_event(event))


def _map_event(event: AuditEvent) -> dict[str, Any]:
    """Map a domain event to an `audit_log` row."""
    return {
        "user_id": _uuid_text(event.user_id),
        "organization_id": _uuid_text(event.organization_id),
        "actor": event.actor,
        "action": event.action,
        "entity": event.entity,
        "entity_id": _uuid_text(event.entity_id),
        "details": event.details,
        "ip": _ip_text(event.ip),
        "user_agent": event.user_agent,
    }


def _uuid_text(value: UUID | None) -> str | None:
    return str(value) if value is not None else None


def _ip_text(value: str | None) -> str | None:
    """The `ip` column uses the `inet` type and accepts only valid addresses.

    Without this check, a non-IP `Host` value (such as a proxy name or the
    test client) would fail **the entire** audit-log write.
    """
    if not value:
        return None
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return None
    return value
