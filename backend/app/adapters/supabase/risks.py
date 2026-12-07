"""PostgREST adapter for the portfolio and risk management (HU-13)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.adapters.supabase.client import DataClient
from app.domain.errors import NotFoundError
from app.domain.ports.risks import (
    DashboardLayoutRepository,
    RiskMetricsRepository,
    RiskRepository,
)

RISK_COLUMNS = (
    "id,document_id,analysis_id,key,title,description,confidence,evidence,data,"
    "detected_in_analysis,status,assignee,target_date,decision,decision_at,"
    "notes,created_at,updated_at,documents!inner(file_name,service,service_version,"
    "evaluation_name,default_owner_name,default_owner_email,due_date)"
)
RISK_HISTORY_COLUMNS = (
    "id,risk_id,user_id,user_name,type,note,previous_status,new_status,created_at"
)


def _map_risk_row(row: dict[str, Any]) -> dict[str, Any]:
    mapped = dict(row)
    mapped["documents"] = _single_relation(row.get("documents"))
    return mapped


def _map_history_row(row: dict[str, Any]) -> dict[str, Any]:
    return dict(row)


PENTEST_COLUMNS = (
    "id,service,service_version,evaluation_name,default_owner_name,"
    "default_owner_email,report_date,due_date"
)


def _single_relation(value: Any) -> dict[str, Any]:
    """Normalize a PostgREST many-to-one relation to one mapping."""
    if isinstance(value, list):
        value = value[0] if value else {}
    return value if isinstance(value, dict) else {}


def _map_response_file(row: dict[str, Any]) -> dict[str, Any]:
    """Map response-file columns from the English database contract."""
    return {
        "id": row["id"],
        "file_name": row["file_name"],
        "file_path": row["file_path"],
        "size_bytes": row["size_bytes"],
        "created_at": row["created_at"],
    }


class RiskRepositorySupabase(RiskRepository):
    """Risk repository using the actor's JWT; RLS inherits document visibility."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def record_pentest_follow_up(
        self,
        document_id: UUID,
        risk_ids: list[UUID],
        note: str,
        recipients: list[str],
    ) -> UUID:
        result = await self._client.call_rpc(
            "record_pentest_followup",
            {
                "p_document_id": str(document_id),
                "p_risk_ids": [str(risk_id) for risk_id in risk_ids],
                "p_note": note,
                "p_recipients": recipients,
            },
        )
        return UUID(str(result))

    async def get_pentest_follow_up_data(
        self, document_id: UUID, risk_ids: list[UUID]
    ) -> dict[str, Any]:
        documents = await self._client.select(
            "documents",
            "service,service_version,evaluation_name,default_owner_name,default_owner_email",
            {"id": f"eq.{document_id}", "deleted_at": "is.null"},
            limit=1,
        )
        risks = await self._client.select(
            "risks",
            "id,key,title",
            {
                "document_id": f"eq.{document_id}",
                "id": f"in.({','.join(str(risk_id) for risk_id in risk_ids)})",
                "detected_in_analysis": "eq.true",
            },
            limit=200,
        )
        document = documents[0] if documents else {}
        return {"document": document, "risks": risks}

    async def update_follow_up_email_status(self, followup_id: UUID, status: str) -> None:
        await self._client.call_rpc(
            "update_followup_email_status",
            {"p_followup_id": str(followup_id), "p_status": status},
        )

    async def list_pentest_follow_ups(self, document_id: UUID | None) -> list[dict[str, Any]]:
        filters = {"document_id": f"eq.{document_id}"} if document_id else {}
        return await self._client.select(
            "pentest_followups",
            "id,document_id,user_id,note,recipients,email_status,created_at,"
            "documents(service,service_version,evaluation_name,file_name),"
            "pentest_followup_risks(risk_id,risks(key,title,data))",
            filters,
            order="created_at.desc",
            limit=200,
        )

    async def register_risk_response(self, risk_id: UUID, path: str, name: str, size: int) -> UUID:
        result = await self._client.call_rpc(
            "register_risk_response",
            {
                "p_risk_id": str(risk_id),
                "p_file_path": path,
                "p_file_name": name,
                "p_size_bytes": size,
            },
        )
        return UUID(str(result))

    async def list_risk_responses(self, risk_id: UUID) -> list[dict[str, Any]]:
        result = await self._client.call_rpc("list_risk_responses", {"p_risk_id": str(risk_id)})
        return [_map_response_file(row) for row in (result or [])]

    async def list_pentest_responses(self, document_id: UUID) -> list[dict[str, Any]]:
        rows = await self._client.select(
            "risk_responses",
            "id,file_name,file_path,size_bytes,created_at,"
            "risks!inner(id,key,title,data,document_id)",
            {"risks.document_id": f"eq.{document_id}"},
            order="created_at.desc",
            limit=500,
        )
        resources = []
        for row in rows:
            risk = _single_relation(row.get("risks"))
            resources.append(
                {
                    **_map_response_file(row),
                    "risks": {
                        "id": risk.get("id"),
                        "key": risk.get("key"),
                        "title": risk.get("title"),
                        "data": risk.get("data"),
                    },
                }
            )
        return resources

    async def register_pentest_response_file(
        self, document_id: UUID, path: str, name: str, size: int
    ) -> UUID:
        result = await self._client.call_rpc(
            "register_pentest_response_file",
            {
                "p_document_id": str(document_id),
                "p_file_path": path,
                "p_file_name": name,
                "p_size_bytes": size,
            },
        )
        return UUID(str(result))

    async def list_pentest_response_files(self, document_id: UUID) -> list[dict[str, Any]]:
        result = await self._client.call_rpc(
            "list_pentest_response_files", {"p_document_id": str(document_id)}
        )
        return [_map_response_file(row) for row in (result or [])]

    async def list_response_file_paths(self, document_id: UUID) -> list[str]:
        """Return the Storage paths of the PDF responses of a document.

        The report and its findings may carry private PDF responses. The paths
        are read before the rows are removed, because deleting the report
        removes the rows (HU-13).
        """
        paths = [
            str(row.get("file_path"))
            for row in await self.list_pentest_responses(document_id)
            if row.get("file_path")
        ]
        paths.extend(
            str(row.get("file_path"))
            for row in await self.list_pentest_response_files(document_id)
            if row.get("file_path")
        )
        return paths

    async def list_risks(
        self, filters: dict[str, str], page: int, size: int
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = await self._client.select_paginated(
            "risks",
            RISK_COLUMNS,
            filters,
            order="updated_at.desc",
            page=page,
            size=size,
        )
        return [_map_risk_row(row) for row in rows], total

    async def list_all(self, filters: dict[str, str]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        page = 1
        while True:
            items, total = await self._client.select_paginated(
                "risks",
                RISK_COLUMNS,
                filters,
                order="updated_at.desc",
                page=page,
                size=100,
            )
            rows.extend(items)
            if not items or len(rows) >= total:
                return [_map_risk_row(row) for row in rows]
            page += 1

    async def get(self, risk_id: UUID) -> dict[str, Any] | None:
        rows = await self._client.select("risks", RISK_COLUMNS, {"id": f"eq.{risk_id}"}, limit=1)
        return _map_risk_row(rows[0]) if rows else None

    async def update_pentest(
        self, document_id: UUID, changes: dict[str, Any]
    ) -> dict[str, Any] | None:
        affected_rows = await self._client.update(
            "documents",
            {"id": f"eq.{document_id}", "deleted_at": "is.null"},
            changes,
        )
        if not affected_rows:
            return None
        rows = await self._client.select(
            "documents",
            PENTEST_COLUMNS,
            {"id": f"eq.{document_id}", "deleted_at": "is.null"},
            limit=1,
        )
        if not rows:
            return None
        return rows[0]

    async def get_history(self, risk_id: UUID) -> list[dict[str, Any]]:
        rows = await self._client.select(
            "risk_history",
            RISK_HISTORY_COLUMNS,
            {"risk_id": f"eq.{risk_id}"},
            order="created_at.desc,id.desc",
        )
        return [_map_history_row(row) for row in rows]

    async def follow_ups_since(
        self, risk_ids: list[UUID], since: str
    ) -> dict[UUID, list[dict[str, Any]]]:
        if not risk_ids:
            return {}
        result: dict[UUID, list[dict[str, Any]]] = {risk_id: [] for risk_id in risk_ids}
        for start_index in range(0, len(risk_ids), 100):
            ids = ",".join(str(risk_id) for risk_id in risk_ids[start_index : start_index + 100])
            rows = await self._client.select(
                "risk_history",
                RISK_HISTORY_COLUMNS,
                {
                    "risk_id": f"in.({ids})",
                    "type": "eq.followup",
                    "created_at": f"gte.{since}",
                },
                order="created_at.desc,id.desc",
            )
            for row in rows:
                result.setdefault(UUID(str(row["risk_id"])), []).append(_map_history_row(row))
        return result

    async def update(
        self, risk_id: UUID, changes: dict[str, Any], actor_id: UUID
    ) -> dict[str, Any]:
        existing = await self.get(risk_id)
        if existing is None:
            raise NotFoundError("The vulnerability does not exist")
        row = await self._client.call_rpc(
            "update_risk_management",
            {
                "p_risk_id": str(risk_id),
                "p_status": changes["status"],
                "p_assignee": changes["assignee"],
                "p_target_date": changes["target_date"],
                "p_decision": changes["decision"],
                "p_decision_at": changes["decision_at"],
                "p_notes": changes["notes"],
                "p_history_note": changes["history_note"],
            },
        )
        if not isinstance(row, dict):
            raise NotFoundError("The vulnerability does not exist")
        updated_row = await self.get(risk_id)
        if updated_row is None:
            raise NotFoundError("The vulnerability does not exist")
        return updated_row

    async def record_follow_up(self, risk_id: UUID, note: str, actor_id: UUID) -> dict[str, Any]:
        row = await self._client.call_rpc(
            "record_risk_followup",
            {"p_risk_id": str(risk_id), "p_note": note},
        )
        if not isinstance(row, dict):
            raise NotFoundError("The vulnerability does not exist")
        return _map_history_row(row)


class RiskMetricsRepositorySupabase(RiskMetricsRepository):
    """Counts the findings with the database function (ADR-88).

    The aggregate never leaves the database: the function returns the buckets
    and the total, not the rows it counted.
    """

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def count_metrics(
        self,
        *,
        metric: str,
        dimension: str,
        scope: str,
        period_days: int,
        threshold_days: int,
        service: str | None,
    ) -> dict[str, Any]:
        payload = await self._client.call_rpc(
            "risk_metrics",
            {
                "p_metric": metric,
                "p_dimension": dimension,
                "p_scope": scope,
                "p_period_days": period_days,
                "p_threshold_days": threshold_days,
                "p_service": service,
            },
        )
        return payload if isinstance(payload, dict) else {}


class DashboardLayoutRepositorySupabase(DashboardLayoutRepository):
    """The layout of each user, isolated by the row level security (ADR-88)."""

    def __init__(self, client: DataClient) -> None:
        self._client = client

    async def get_layout(self, user_id: UUID) -> dict[str, Any] | None:
        rows = await self._client.select(
            "dashboard_layouts",
            "layout,updated_at",
            {"user_id": f"eq.{user_id}", "name": "eq.default"},
            limit=1,
        )
        return rows[0] if rows else None

    async def save_layout(
        self, user_id: UUID, organization_id: UUID, layout: list[dict[str, Any]]
    ) -> None:
        changes = {
            "layout": layout,
            "organization_id": str(organization_id),
            "updated_at": datetime.now(UTC).isoformat(),
        }
        affected = await self._client.update(
            "dashboard_layouts",
            {"user_id": f"eq.{user_id}", "name": "eq.default"},
            changes,
        )
        if affected == 0:
            await self._client.insert(
                "dashboard_layouts",
                {
                    "user_id": str(user_id),
                    "organization_id": str(organization_id),
                    "name": "default",
                    "layout": layout,
                },
            )
