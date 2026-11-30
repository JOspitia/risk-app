"""Caso de uso: obtener el perfil de un miembro de la organizacion.

Es el caso de uso de `GET /api/v1/usuarios/{usuario_id}`. Su regla propia es el
**orden de las comprobaciones** (ADR-30):

1. El permiso se comprueba **primero**: sin `usuarios.gestionar` la respuesta
   es 403 y la fila **ni se consulta** (CA-04).
2. La fila se consulta **despues**: si no aparece (no existe, o es de otra
   organizacion y RLS la filtro), la respuesta es 404 (CA-04b, CA-11).

La regla que lo rodea: **el permiso decide la accion, no la propiedad**
(CA-10). Un usuario sin permisos sigue viendo su propio perfil: la
visibilidad no depende del permiso, la accion si.

La HU-02 usa este recurso para validar el mecanismo con `perfiles`, que es el
recurso con RLS por organizacion que ya existe. El recurso concreto de cada
modulo (documentos, plantillas) llega con su HU.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO, perfil_a_dto
from app.domain.errors import NoEncontradoError
from app.domain.ports.perfiles import PerfilRepository

# El permiso que exige ver el perfil de otra persona.
PERMISO_VER_MIEMBROS = "usuarios.gestionar"


@dataclass(frozen=True)
class ObtenerMiembro:
    """Devuelve el perfil de un miembro de la organizacion del actor."""

    perfiles: PerfilRepository

    async def ejecutar(self, usuario_id: UUID, ctx: AuditContext) -> PerfilDTO:
        """El perfil del miembro.

        403 cuando al actor le falta el permiso, 404 cuando el miembro no
        existe o es de otra organizacion.
        """
        ctx.exige(PERMISO_VER_MIEMBROS)

        perfil = await self.perfiles.obtener(usuario_id)
        if perfil is None:
            raise NoEncontradoError("The user does not exist in this organization")

        membresia = await self.perfiles.membresia_actual(usuario_id)
        return perfil_a_dto(perfil, membresia)
