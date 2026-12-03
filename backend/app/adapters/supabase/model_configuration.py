"""AI engine configuration output adapter.

Reading uses two PostgREST queries (one per scope) with the **user's JWT**:
the RLS policy, not application code, determines which rows are visible.

Writes use **RPC**: creation and updates to the same row must happen in **one
atomic operation**, because the partial unique index per scope ensures there
are no duplicate personal configurations (`SKILL.md` 6.1). With two requests
(one to query and one to write), simultaneous saves could create duplicate rows.

The repository maps rows, not policies: the use case checks permissions
(`SKILL.md` 9.1).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.adapters.supabase.columns import MODEL_CONFIGURATION_COLUMNS
from app.domain.entities.model_configuration import (
    AmbitoConfiguracion,
    ConfiguracionMotor,
    ModoEjecucion,
)

TABLA_CONFIGURACION_MOTOR = "model_configurations"

# Database RPC functions that write the configuration.
NOMBRE_FUNCION_GUARDAR = "save_model_configuration"
NOMBRE_FUNCION_ELIMINAR = "delete_model_configuration"


class ConfiguracionMotorRepositorySupabase:
    """Implement the engine-configuration port through PostgREST."""

    def __init__(self, cliente: DataClient) -> None:
        self._cliente = cliente

    async def obtener_por_usuario(self, user_id: UUID) -> ConfiguracionMotor | None:
        """Return the actor's personal configuration, or `None` if absent."""
        rows = await self._cliente.seleccionar(
            TABLA_CONFIGURACION_MOTOR,
            MODEL_CONFIGURATION_COLUMNS,
            {
                "user_id": f"eq.{user_id}",
                "scope": "eq.user",
                "deleted_at": "is.null",
            },
            limite=1,
        )
        if not rows:
            return None
        return _a_configuracion(rows[0])

    async def obtener_por_organizacion(self, organization_id: UUID) -> ConfiguracionMotor | None:
        """Return the organization's configuration, or `None` if absent."""
        rows = await self._cliente.seleccionar(
            TABLA_CONFIGURACION_MOTOR,
            MODEL_CONFIGURATION_COLUMNS,
            {
                "organization_id": f"eq.{organization_id}",
                "scope": "eq.organization",
                "deleted_at": "is.null",
            },
            limite=1,
        )
        if not rows:
            return None
        return _a_configuracion(rows[0])

    async def save(self, configuration: ConfiguracionMotor) -> None:
        """Save configuration for a scope in one operation."""
        await self._cliente.llamar_rpc(
            NOMBRE_FUNCION_GUARDAR,
            {
                "p_user_id": _uuid_texto(configuration.user_id),
                "p_organization_id": _uuid_texto(configuration.organization_id),
                "p_scope": _scope_to_database(configuration.scope),
                "p_model": configuration.modelo,
                "p_execution_mode": "browser_local",
                "p_chunk_size_pages": configuration.tamano_chunk_paginas,
                "p_overlap_pages": configuration.overlap_paginas,
                "p_context_window": configuration.ventana_contexto,
                "p_temperature": configuration.temperatura,
            },
        )

    async def eliminar_la_personal(self) -> None:
        """Delete the actor's personal configuration.

        Deletion is **explicit**: the organization configuration applies again
        after deletion (EC-06). This is not a silent fallback.
        """
        await self._cliente.llamar_rpc(NOMBRE_FUNCION_ELIMINAR, {})


def _a_configuracion(row: dict[str, Any]) -> ConfiguracionMotor:
    """Map a `model_configurations` row to a domain entity."""
    return ConfiguracionMotor(
        user_id=_uuid_de_texto(row.get("user_id")),
        organization_id=_uuid_de_texto(row.get("organization_id")),
        scope=AmbitoConfiguracion(_scope_from_database(str(row["scope"]))),
        modelo=str(row["model"]),
        modo_ejecucion=ModoEjecucion(
            {"browser_local": "navegador_local"}.get(
                str(row["execution_mode"]), str(row["execution_mode"])
            )
        ),
        tamano_chunk_paginas=int(row["chunk_size_pages"]),
        overlap_paginas=int(row["overlap_pages"]),
        ventana_contexto=int(row["context_window"]),
        # `numeric` may be returned as text depending on the PostgREST version:
        # compare the number, not its representation.
        temperatura=float(row["temperature"]),
    )


def _uuid_texto(value: UUID | None) -> str | None:
    return str(value) if value is not None else None


def _uuid_de_texto(value: Any) -> UUID | None:
    if value is None:
        return None
    return UUID(str(value))


def _scope_to_database(scope: AmbitoConfiguracion) -> str:
    return {
        AmbitoConfiguracion.USUARIO: "user",
        AmbitoConfiguracion.ORGANIZACION: "organization",
    }[scope]


def _scope_from_database(scope: str) -> str:
    return {"user": "usuario", "organization": "organizacion"}.get(scope, scope)
