"""Domain entity for the schema health status.

It represents what the public view `public.health` counts: the number of
loaded roles and permissions. It is not personal business data, so the view
that produces it is readable by everyone.

It lives in `domain/` because it represents a domain concept ("the schema is
applied"), not a table detail.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HealthStatus:
    """What the schema has loaded.

    A zero `roles_cargados` value means the schema **has not been applied**:
    the `roles` table is empty, and there are no role permissions to resolve.
    """

    roles_cargados: int
    permisos_cargados: int
