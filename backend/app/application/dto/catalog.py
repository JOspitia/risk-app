"""DTOs for the role catalog and effective permissions.

DTOs are not Pydantic models; they are plain data. The input adapter converts
them to a `Resource`, which is an API model.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RolDTO:
    """A role in the catalog, with its granted permissions."""

    key: str
    name: str
    description: str | None
    is_system: bool
    permissions: tuple[str, ...]


@dataclass(frozen=True)
class CatalogoDTO:
    """The role catalog and the user's effective permissions.

    `permisos_efectivos` describes what the user can do **now**. It does not
    come from the request or a header; it comes from `organizaciones_miembros`
    (CA-06).
    """

    roles: tuple[RolDTO, ...]
    permisos_efectivos: tuple[str, ...]


@dataclass(frozen=True)
class PermissionsDTO:
    """Effective permissions for the authenticated user."""

    permissions: tuple[str, ...]


@dataclass(frozen=True)
class CrearRolCommand:
    """Input data for creating a role."""

    key: str
    name: str
    description: str | None = None
    permissions: tuple[str, ...] = ()


@dataclass(frozen=True)
class ActualizarRolCommand:
    """Input data for updating a role.

    `nombre`, `descripcion`, and `permisos` set to `None` mean "leave
    unchanged". `permisos` is the role's **complete** permission set: the
    update replaces the matrix rather than merging it.
    """

    key: str
    name: str | None = None
    description: str | None = None
    permissions: tuple[str, ...] | None = None
