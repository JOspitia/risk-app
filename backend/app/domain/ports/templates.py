"""Port for extraction templates.

The browser uses the template to build the prompt and JSON Schema: its
`instruccion` says what to extract, and its `esquema` specifies required
fields. Therefore, the backend needs it **before** validating the result;
without an active template, there is nothing to validate against (HU-07, 7.3).

**Versioning.** The version is a **column in the same table**, not a separate
table: each edit inserts a new row with `version = version_anterior + 1`, and
previous rows are retained with `activa = false`. Therefore, a template is
identified by the pair **(organizacion_id, nombre)**: there is no column that
groups versions; the name does that (HU-11, S2).

This object lives here rather than in `domain/entities/` because it is data
returned by the port and has no business rules of its own: it is organization
data.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class PlantillaExtraccion:
    """A row in `plantillas_extraccion`: **one version** of a template.

    A null `organizacion_id` identifies a **system template**: every
    organization can see it, and it is the fallback for organizations that
    have not defined their own. It cannot be edited in the interface (SP-07).

    `activa` indicates whether this version is in use. A template may have
    **no active version** (EC-06): this is valid, and analysis returns an
    explicit 422 if the template is used.
    """

    id: UUID
    organization_id: UUID | None
    name: str
    version: int
    instruccion: str
    esquema: dict[str, Any]
    active: bool = True
    creado_en: datetime | None = None


class PlantillaRepository(Protocol):
    """Templates visible to the actor.

    The returned database rows are already filtered by RLS: the actor's
    organization templates and system templates.
    """

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        """Active versions visible to the actor.

        This is what the pipeline needs: the template to use for analysis.
        """
        ...

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        """All versions visible to the actor, active or not.

        The difference from `listar_activas` is significant: an organization
        template **masks** the system template even when it has no active
        version (HU-11, S10). Inactive versions must also be included to
        determine this.
        """
        ...

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        """The version with this identifier, or `None` if not visible.

        "Not visible" and "does not exist" are equivalent: the RLS policy has
        already filtered out rows from another organization (SP-06).
        """
        ...

    async def contar_analisis(self, plantilla_ids: Sequence[UUID]) -> dict[UUID, int]:
        """Number of analyses that used each version.

        Count only analyses **visible to the actor**: the RLS policy on
        `analisis_documentos`, not application code, determines visibility.
        """
        ...

    async def create(
        self,
        *,
        organization_id: UUID,
        name: str,
        version: int,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Create a template version.

        The server assigns the version and `activa`; the client does not
        choose them (CE-01, CE-02).
        """
        ...

    async def editar(
        self,
        *,
        plantilla_id: UUID,
        esquema: dict[str, Any],
        instruccion: str,
    ) -> PlantillaExtraccion:
        """Create a new version and deactivate the previously active one.

        This is **one atomic operation**: if insertion fails, the previous
        version remains active (CA-06). The PostgreSQL function guarantees
        atomicity, not the backend (`SKILL.md` 6.1).
        """
        ...

    async def cambiar_version_activa(
        self,
        *,
        plantilla_id: UUID,
        version: int,
        activar: bool,
    ) -> PlantillaExtraccion:
        """Activate or deactivate a template version.

        This is also one atomic operation: activation deactivates the current
        version and activates the selected one (SP-10).
        """
        ...
