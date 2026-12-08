"""Authorize and maintain saved filter criteria without querying findings."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.application.audit.context import AuditContext
from app.domain.errors import ForbiddenError, NotFoundError, UnauthenticatedError
from app.domain.ports.profiles import ProfileRepository
from app.domain.ports.saved_risk_views import (
    RiskViewFilters,
    SavedRiskView,
    SavedRiskViewRepository,
    SavedRiskViewScope,
)


@dataclass(frozen=True)
class SavedRiskViews:
    views: SavedRiskViewRepository
    profiles: ProfileRepository

    async def list(
        self, ctx: AuditContext, page: int, size: int
    ) -> tuple[Sequence[SavedRiskView], int]:
        return await self.views.list(await self._scope(ctx), page, size)

    async def create(self, ctx: AuditContext, name: str, filters: RiskViewFilters) -> SavedRiskView:
        scope = await self._scope(ctx)
        view = SavedRiskView(uuid4(), name, filters)
        await self.views.create(scope, view)
        return view

    async def update(
        self, ctx: AuditContext, view_id: UUID, name: str, filters: RiskViewFilters
    ) -> SavedRiskView:
        scope = await self._scope(ctx)
        view = SavedRiskView(view_id, name, filters)
        if not await self.views.update(scope, view):
            raise NotFoundError("Saved risk view not found")
        return view

    async def _scope(self, ctx: AuditContext) -> SavedRiskViewScope:
        if ctx.user_id is None:
            raise UnauthenticatedError()
        ctx.require("documents.view")
        # The profile DTO can fall back to a legacy organization. Do not use
        # that fallback as authorization to store or read personal preferences.
        membership = await self.profiles.current_membership(ctx.user_id)
        if membership is None or membership.organization_id != ctx.organization_id:
            raise ForbiddenError("The user does not belong to an organization")
        return SavedRiskViewScope(ctx.user_id, membership.organization_id)
