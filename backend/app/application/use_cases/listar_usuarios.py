"""Caso de uso: listar los usuarios de la organizacion.

Es el caso de uso de `GET /api/v1/usuarios`. La regla propia es **de donde
sale el rol**: de la membresia, no de `perfiles` (ADR-33). El perfil guarda
una copia del rol, y la membresia es la fuente de verdad del aislamiento: un
usuario puede tener una copia distinta y el que cuenta es el de la membresia.

La lista sale de **dos** consultas y no de una: las membresias dicen de quien
es cada fila, y los perfiles dicen como se llama. La peticion lleva el JWT
del actor, asi que RLS decide que miembros son visibles: los de otra
organizacion no aparecen.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.audit.contexto import AuditContext
from app.application.dto.usuario import UsuarioDTO, usuario_a_dto
from app.application.use_cases.administracion_usuarios import (
    PERMISO_GESTIONAR_USUARIOS,
    organizacion_del_actor,
)
from app.domain.ports.membresias import MembresiaRepository
from app.domain.ports.perfiles import PerfilRepository


@dataclass(frozen=True)
class ListarUsuarios:
    """Los miembros de la organizacion del actor, con su rol y su estado."""

    perfiles: PerfilRepository
    membresias: MembresiaRepository

    async def ejecutar(self, ctx: AuditContext) -> list[UsuarioDTO]:
        """Los usuarios de la organizacion.

        403 sin el permiso `usuarios.gestionar`.
        """
        ctx.exige(PERMISO_GESTIONAR_USUARIOS)
        organizacion_id = organizacion_del_actor(ctx)

        membresias = await self.membresias.listar(organizacion_id)
        if not membresias:
            return []

        perfiles = await self.perfiles.listar(
            [membresia.usuario_id for membresia in membresias]
        )
        roles = {membresia.usuario_id: membresia for membresia in membresias}

        return [
            usuario_a_dto(perfil, roles.get(perfil.id))
            for perfil in perfiles
            if perfil.id in roles
        ]
