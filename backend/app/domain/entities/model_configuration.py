"""Domain entity for AI engine configuration.

This represents a row in `model_configurations`: the parameters used by the
engine to analyze a document. It belongs in `domain/` because it is a business
concept, not a table detail.

**The scope is part of the row, not request data.** There is exactly one row
per user and one per organization, with precedence
`user > organization > default` (CA-04). The permission determines the
organization, not the request body (CE-04).

`execution_mode` is an enum, not free text: only `ExecutionMode.LOCAL_BROWSER`
exists in v1 (ADR-06 and ADR-19). A server-side Python mode does not describe a
real mode and is rejected with 422 (CA-11, CE-08).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class ConfigurationScope(StrEnum):
    """Who the configuration applies to.

    `USER` is the personal preference; `ORGANIZATION` is the team policy,
    editable by anyone with `model_configuration.edit` (HU-04 assumption 7).
    """

    USER = "user"
    ORGANIZATION = "organization"


class ExecutionMode(StrEnum):
    """Where the engine runs.

    In v1, the engine runs in the user's browser: there is no model server
    (ADR-06, ADR-19, DP-11).
    """

    LOCAL_BROWSER = "browser_local"


class ConfigurationSource(StrEnum):
    """Source of the effective value.

    `DEFAULT` means no saved configuration exists: the system's default
    values are returned (SP-07).
    """

    USER = "user"
    ORGANIZATION = "organization"
    DEFAULT = "default"


@dataclass(frozen=True)
class EngineConfiguration:
    """A row in `model_configurations`.

    `chunk_size_pages` is **derived** from the model's context window; it
    is never the value requested by the client (CA-02, CE-01).
    """

    user_id: UUID | None
    organization_id: UUID | None
    scope: ConfigurationScope
    model: str
    execution_mode: ExecutionMode
    chunk_size_pages: int
    overlap_pages: int
    context_window: int
    temperature: float
