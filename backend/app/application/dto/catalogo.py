"""DTOs del catalogo de roles y de los permisos efectivos.

Los DTOs no son modelos de Pydantic: son datos puros. El adaptador de entrada
los convierte en `Resource`, que si es un modelo de la API.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RolDTO:
    """Un rol del catalogo, con los permisos que tiene concedidos."""

    clave: str
    nombre: str
    descripcion: str | None
    is_system: bool
    permisos: tuple[str, ...]


@dataclass(frozen=True)
class CatalogoDTO:
    """El catalogo de roles, con los permisos efectivos del usuario.

    `permisos_efectivos` es lo que el usuario puede hacer **hoy**. No sale de
    la peticion ni de un header: sale de `organizaciones_miembros` (CA-06).
    """

    roles: tuple[RolDTO, ...]
    permisos_efectivos: tuple[str, ...]


@dataclass(frozen=True)
class PermisosDTO:
    """Los permisos efectivos del usuario autenticado."""

    permisos: tuple[str, ...]


@dataclass(frozen=True)
class CrearRolCommand:
    """Lo que se pide al crear un rol."""

    clave: str
    nombre: str
    descripcion: str | None = None
    permisos: tuple[str, ...] = ()


@dataclass(frozen=True)
class ActualizarRolCommand:
    """Lo que se pide al modificar un rol.

    `nombre`, `descripcion` y `permisos` a `None` significan "dejar como
    esta". `permisos` es el conjunto **completo** de permisos del rol: la
    modificacion reemplaza la matriz, no la fusiona.
    """

    clave: str
    nombre: str | None = None
    descripcion: str | None = None
    permisos: tuple[str, ...] | None = None
