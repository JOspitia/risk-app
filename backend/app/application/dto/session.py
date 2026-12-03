"""Output DTOs for sessions and credential changes."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class CierreSesionDTO:
    """Confirmation that the session was revoked."""

    session_id: str
    revocado: bool


@dataclass(frozen=True)
class CambioContrasenaDTO:
    """Confirmation that the credential change was recorded.

    `usuario_id` es el del actor: la credencial que cambio es la suya, y la
    bandera que se limpio es la de su fila.
    """

    user_id: UUID
    confirmado: bool
