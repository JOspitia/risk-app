"""RPC error mapping for the Supabase extraction-template adapter."""

from __future__ import annotations

from typing import Any

import pytest

from app.adapters.supabase.templates import PlantillaRepositorySupabase
from app.domain.errors import ForbiddenError, NotFoundError, UnexpectedError


class RpcClient:
    def __init__(self, error: UnexpectedError) -> None:
        self.error = error

    async def call_rpc(self, _function: str, _body: dict[str, Any]) -> Any:
        raise self.error


@pytest.mark.parametrize(
    ("marker", "expected_error"),
    [
        ("template_not_found", NotFoundError),
        ("system_template_not_editable", ForbiddenError),
        ("version_not_found", NotFoundError),
        ("template_edit_permission_required", ForbiddenError),
    ],
)
@pytest.mark.asyncio
async def test_rpc_markers_map_to_domain_errors(
    marker: str,
    expected_error: type[Exception],
) -> None:
    repository = PlantillaRepositorySupabase(RpcClient(UnexpectedError(detail=marker)))

    with pytest.raises(expected_error):
        await repository._llamar("edit_template", {})


@pytest.mark.asyncio
async def test_unrecognized_rpc_error_is_propagated() -> None:
    rpc_error = UnexpectedError(detail="unrecognized_database_failure")
    repository = PlantillaRepositorySupabase(RpcClient(rpc_error))

    with pytest.raises(UnexpectedError) as raised:
        await repository._llamar("edit_template", {})

    assert raised.value is rpc_error
