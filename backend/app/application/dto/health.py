"""Output DTO for service availability.

The use case returns **DTOs**, not raw entities: the API boundary decides which
fields are exposed, and that decision cannot change accidentally when a column
is added to an entity.

DTOs are not Pydantic models; they are plain data. The input adapter converts
them to a `Resource`, which is an API model.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DisponibilidadDTO:
    """Information about the service available to the readiness probe.

    `estado` is `"ok"` when the service can receive traffic. The counts belong
    to the system catalog; they do not describe any person.
    """

    status: str
    roles_cargados: int
    permisos_cargados: int
