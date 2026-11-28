"""Recursos y peticiones del catalogo de roles.

El Resource es **la frontera de seguridad**: decide que campos salen. Agregar
una columna a la entidad no agrega un campo al Resource, y por eso el
`is_system` de la base no viaja sin decision explicita.

Las peticiones son las de entrada: `extra = "forbid"` es una decision
consciente del proyecto (`SKILL.md` 1.3). Un cliente que manda una clave
desconocida recibe 422 en vez de un 400 silencioso. Por eso un cuerpo con
`rol` dentro es 422 y no "se ignora": en ningun caso el rol se toma del
cuerpo de la peticion (CA-06).
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from app.application.dto.catalogo import CatalogoDTO, PermisosDTO, RolDTO

# El patron de una clave de rol o de permiso: minusculas, palabras separadas
# por punto. Valen `admin` y `documentos.ver`; no valen `admin ` (con espacio
# al final) ni `Documentos.Ver` (CE-04 y CE-05).
PATRON_CLAVE = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$"

Clave = Annotated[str, Field(pattern=PATRON_CLAVE, description="Clave de rol o permiso")]


class RolResource(BaseModel):
    """Un rol del catalogo, con los permisos que tiene concedidos."""

    clave: str
    nombre: str
    descripcion: str | None = None
    is_system: bool = Field(
        description="True cuando el rol viene con el sistema: no se puede tocar.",
    )
    permisos: list[str]

    @classmethod
    def from_model(cls, rol: RolDTO) -> RolResource:
        return cls(
            clave=rol.clave,
            nombre=rol.nombre,
            descripcion=rol.descripcion,
            is_system=rol.is_system,
            permisos=list(rol.permisos),
        )


class CatalogoResource(BaseModel):
    """El catalogo de roles, con los permisos efectivos del usuario.

    `permisos_efectivos` es lo que el usuario puede hacer hoy. No sale de la
    peticion: sale de `organizaciones_miembros` (CA-06).
    """

    roles: list[RolResource]
    permisos_efectivos: list[str]

    @classmethod
    def from_model(cls, catalogo: CatalogoDTO) -> CatalogoResource:
        return cls(
            roles=[RolResource.from_model(rol) for rol in catalogo.roles],
            permisos_efectivos=list(catalogo.permisos_efectivos),
        )


class PermisosResource(BaseModel):
    """Los permisos efectivos del usuario autenticado."""

    permisos: list[str]

    @classmethod
    def from_model(cls, permisos: PermisosDTO) -> PermisosResource:
        return cls(permisos=list(permisos.permisos))


class CrearRolRequest(BaseModel):
    """Alta de un rol del catalogo."""

    clave: Clave
    nombre: str = Field(min_length=1, max_length=120)
    descripcion: str | None = Field(default=None, max_length=500)
    permisos: list[Clave] = Field(
        default_factory=list,
        description="Permisos del rol. Deben existir en el catalogo de permisos.",
    )

    model_config = {"extra": "forbid"}


class ActualizarRolRequest(BaseModel):
    """Modificacion de un rol del catalogo.

    Lo que no viene, se queda. `permisos` es el conjunto **completo**: la
    modificacion reemplaza la matriz, no la fusiona.
    """

    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    descripcion: str | None = Field(default=None, max_length=500)
    permisos: list[Clave] | None = None

    model_config = {"extra": "forbid"}
