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

TABLA_AUDITORIA = "audit_log"


class SupabaseAuditRepository:
    """Implements the audit port through PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def record(self, evento: AuditEvent) -> None:
        await self._cliente.insertar(TABLA_AUDITORIA, _mapear_evento(evento))


def _mapear_evento(evento: AuditEvent) -> dict[str, Any]:
    """Map a domain event to an `audit_log` row."""
    return {
        "user_id": _uuid_texto(evento.user_id),
        "organization_id": _uuid_texto(evento.organization_id),
        "actor": evento.actor,
        "action": evento.action,
        "entity": evento.entity,
        "entity_id": _uuid_texto(evento.entidad_id),
        "details": evento.details,
        "ip": _ip_texto(evento.ip),
        "user_agent": evento.user_agent,
    }


def _uuid_texto(value: UUID | None) -> str | None:
    return str(value) if value is not None else None


def _ip_texto(value: str | None) -> str | None:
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


# Compatibility alias for existing consumers.
AuditoriaRepositorySupabase = SupabaseAuditRepository
