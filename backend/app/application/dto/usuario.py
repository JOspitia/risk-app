"""DTO del usuario de una organizacion.

El caso de uso devuelve **DTOs**, no entidades crudas: la frontera de la API
decide que campos salen, y esa decision no se puede cambiar por accidente
agregando una columna a la entidad (`SKILL.md` 1.8).

La diferencia con `PerfilDTO` es `activo`: el estado de la cuenta es parte de
la administracion de usuarios (se desactiva y se reactiva), y no del perfil
que el usuario ve de si mismo.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.domain.entities.perfil import Membresia, Perfil


@dataclass(frozen=True)
class CrearUsuarioCommand:
    """El alta de un usuario de la organizacion.

    `organizacion_id` viaja en la peticion porque el formulario la manda
    precargada, pero el caso de uso lo contrasta con la del actor: la
    organizacion la determina quien hace la peticion, no el cuerpo (CE-02).
    """

    nombres: str
    apellido_1: str
    apellido_2: str | None
    correo: str
    rol: str
    organizacion_id: UUID


@dataclass(frozen=True)
class ModificarUsuarioCommand:
    """El cambio de rol, de organizacion o de estado de un usuario.

    Lo que no viene, se queda: cada campo es opcional y solo se escribe lo
    que se pidio.
    """

    usuario_id: UUID
    rol: str | None = None
    organizacion_id: UUID | None = None
    activo: bool | None = None


@dataclass(frozen=True)
class ReenviarCredencialCommand:
    """El reenvio de la credencial temporal de un usuario existente."""

    usuario_id: UUID


@dataclass(frozen=True)
class UsuarioDTO:
    """Un usuario de la organizacion, con su rol y su estado."""

    id: UUID
    nombres: str
    apellido_1: str
    apellido_2: str | None
    display_name: str | None
    correo: str
    rol: str
    organizacion_id: UUID | None
    debe_cambiar_contrasena: bool
    activo: bool


def usuario_a_dto(perfil: Perfil, membresia: Membresia | None) -> UsuarioDTO:
    """La entidad de dominio, al DTO de salida.

    El rol y la organizacion efectivos salen de la **membresia** (ADR-33), no
    de `perfiles`: el perfil guarda una copia, y la membresia es la fuente de
    verdad del aislamiento.
    """
    return UsuarioDTO(
        id=perfil.id,
        nombres=perfil.nombres,
        apellido_1=perfil.apellido_1,
        apellido_2=perfil.apellido_2,
        display_name=perfil.display_name,
        correo=perfil.correo,
        rol=membresia.rol if membresia else perfil.rol,
        organizacion_id=(
            membresia.organizacion_id if membresia else perfil.organizacion_id
        ),
        debe_cambiar_contrasena=perfil.debe_cambiar_contrasena,
        activo=perfil.activo,
    )
