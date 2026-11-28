"""Contexto de auditoria: quien esta haciendo la peticion.

Lo construye el middleware antes del handler y lo reciben los casos de uso.
Los casos de uso **nunca ven el token**: ven esto, que es la forma segura de
transportar la identidad.

Las credenciales invalidas, vencidas o revocadas producen un contexto
**anonimo**, no un 401 inmediato: el 401 lo levanta el guard de la ruta
protegida (`SKILL.md` 9).

El contexto lleva tambien los **permisos efectivos** del actor, resueltos una
vez por peticion. La comprobacion del permiso se hace **en el caso de uso**
(`ctx.exige(...)`), no en el router: un router que consulta el permiso y un
caso de uso que no lo comprueba es un agujero (`SKILL.md` 9.1).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.errors import ProhibidoError
from app.domain.services.permisos import Permisos


@dataclass(frozen=True)
class AuditContext:
    """Identidad de la peticion en curso."""

    usuario_id: UUID | None = None
    nombre: str | None = None
    session_id: str | None = None
    rol: str | None = None
    organizacion_id: UUID | None = None
    accion: str | None = None
    ip: str | None = None
    user_agent: str | None = None
    permisos: Permisos = field(default_factory=Permisos.vacios)

    @property
    def es_anonimo(self) -> bool:
        """True cuando la peticion no esta identificada."""
        return self.usuario_id is None

    def exige(self, permiso: str) -> None:
        """Comprueba el permiso del actor. Es 403 cuando falta.

        El orden es el de ADR-30: primero el permiso, despues la fila. Por
        eso esta comprobacion va **antes** de cualquier consulta: si falta el
        permiso, la respuesta es 403 sin haber consultado nada, y no se
        filtra si el recurso existe.

        Un usuario sin organizacion no puede tener permisos de organizacion:
        el mensaje lo dice, en vez de dejar un "falta el permiso" que no
        explica nada (SP-02 de la HU-02).
        """
        if self.organizacion_id is None:
            raise ProhibidoError("El usuario no pertenece a ninguna organizacion")
        self.permisos.exige(permiso)

    def exige_alguno(self, *permisos: str) -> None:
        """Como `exige`, pero basta con **uno** de los permisos.

        El orden es el de ADR-30: primero el permiso, despues la fila.
        """
        if self.organizacion_id is None:
            raise ProhibidoError("El usuario no pertenece a ninguna organizacion")
        self.permisos.exige_alguno(*permisos)
