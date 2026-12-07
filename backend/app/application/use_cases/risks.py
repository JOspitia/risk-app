"""Use cases for the risk portfolio and lifecycle (HU-13)."""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from app.application.audit.context import AuditContext
from app.application.dto.risks import (
    DashboardLayoutDTO,
    FollowUpCommand,
    ManageRiskCommand,
    MetricBucketDTO,
    MetricResultDTO,
    MetricWidgetDTO,
    PentestCommand,
    PentestDTO,
    PentestSummaryDTO,
    RiskDetailDTO,
    RiskDTO,
    RiskHistoryDTO,
    RiskPageDTO,
    RiskSummaryDTO,
)
from app.domain.errors import (
    DomainValidationError,
    ForbiddenError,
    InvalidOperationError,
    NotFoundError,
)
from app.domain.ports.notifier import EmailNotifier
from app.domain.ports.risks import (
    DashboardLayoutRepository,
    RiskMetricsRepository,
    RiskRepository,
)
from app.domain.services.metric_rules import (
    MetricWidget,
    default_layout,
    validate_layout,
    validate_widget,
)
from app.domain.services.risk_rules import (
    RISK_STATUSES,
    date_from_value,
    is_acceptance_current,
    is_overdue,
    needs_follow_up,
    sanitize_search,
    validate_risk_management,
)

VIEW_DOCUMENTS_PERMISSION = "documents.view"
MANAGE_RISKS_PERMISSION = "risks.manage"
_OWNER_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
REPORT_STATUSES = {
    "open": "open",
    "in_remediation": "in_remediation",
    "pending_retest": "pending_retest",
    "pending_validation": "pending_validation",
    "accepted": "accepted",
    "closed": "closed",
}
DATABASE_STATUSES = {
    "open": "open",
    "in_remediation": "in_remediation",
    "pending_retest": "pending_retest",
    "pending_validation": "pending_validation",
    "accepted": "accepted",
    "closed": "closed",
}


def _to_date(value: Any) -> date | None:
    return date_from_value(value)


def _to_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return datetime.min.replace(tzinfo=UTC)


def _today_utc() -> date:
    return datetime.now(UTC).date()


def _month_start(today: date) -> str:
    return date(today.year, today.month, 1).isoformat()


def _to_risk_dto(row: dict[str, Any], today: date) -> RiskDTO:
    document = row.get("documents") or {}
    if isinstance(document, list):
        document = document[0] if document else {}
    return RiskDTO(
        id=UUID(str(row["id"])),
        document_id=UUID(str(row["document_id"])),
        document_name=str(document.get("file_name") or "Document"),
        service=document.get("service"),
        service_version=document.get("service_version"),
        evaluation_name=document.get("evaluation_name"),
        default_owner_name=document.get("default_owner_name"),
        default_owner_email=document.get("default_owner_email"),
        pentest_due_date=_to_date(document.get("due_date")),
        analysis_id=UUID(str(row["analysis_id"])) if row.get("analysis_id") else None,
        key=str(row["key"]),
        title=str(row["title"]),
        description=row.get("description"),
        confidence=row.get("confidence"),
        evidence=row.get("evidence"),
        data=row.get("data") or {},
        detected_in_analysis=bool(row.get("detected_in_analysis", True)),
        status=str(row.get("status", "open")),
        assignee=row.get("assignee"),
        target_date=_to_date(row.get("target_date")),
        decision=row.get("decision"),
        decision_at=_to_date(row.get("decision_at")),
        notes=row.get("notes"),
        overdue=is_overdue(row, today),
        created_at=_to_datetime(row.get("created_at")),
        updated_at=_to_datetime(row.get("updated_at")),
    )


def _to_history_dto(row: dict[str, Any]) -> RiskHistoryDTO:
    return RiskHistoryDTO(
        id=UUID(str(row["id"])),
        user_id=UUID(str(row["user_id"])) if row.get("user_id") else None,
        user_name=row.get("user_name"),
        type=str(row["type"]),
        note=row.get("note"),
        previous_status=row.get("previous_status"),
        new_status=row.get("new_status"),
        created_at=_to_datetime(row.get("created_at")),
    )


@dataclass(frozen=True)
class ListRisks:
    risks: RiskRepository

    async def execute(
        self,
        ctx: AuditContext,
        *,
        page: int = 1,
        size: int = 20,
        search: str | None = None,
        status: str | None = None,
        service: str | None = None,
        service_version: str | None = None,
        document_id: UUID | None = None,
    ) -> RiskPageDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        if status and status not in RISK_STATUSES:
            raise InvalidOperationError("The status filter is invalid")
        page = max(1, page)
        size = min(100, max(1, size))
        filters: dict[str, str] = {}
        if status:
            filters["status"] = f"eq.{DATABASE_STATUSES[status]}"
        if search and search.strip():
            text = sanitize_search(search)
            if text:
                filters["or"] = (
                    f"(key.ilike.*{text}*,title.ilike.*{text}*,assignee.ilike.*{text}*,"
                    f"data->>code.ilike.*{text}*)"
                )
        clean_service = sanitize_search(service) if service else ""
        if clean_service:
            filters["documents.service"] = f"eq.{clean_service}"
        clean_version = sanitize_search(service_version) if service_version else ""
        if clean_version:
            filters["documents.service_version"] = f"eq.{clean_version}"
        if document_id is not None:
            filters["document_id"] = f"eq.{document_id}"
        rows, total = await self.risks.list_risks(filters, page, size)
        today = _today_utc()
        return RiskPageDTO([_to_risk_dto(row, today) for row in rows], page, size, total)


@dataclass(frozen=True)
class GetRisk:
    risks: RiskRepository

    async def execute(self, risk_id: UUID, ctx: AuditContext) -> RiskDetailDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        row = await self.risks.get(risk_id)
        if row is None:
            raise NotFoundError("The vulnerability does not exist")
        history = await self.risks.get_history(risk_id)
        return RiskDetailDTO(
            _to_risk_dto(row, _today_utc()),
            [_to_history_dto(item) for item in history],
        )


@dataclass(frozen=True)
class UpdateRisk:
    risks: RiskRepository

    async def execute(self, risk_id: UUID, cmd: ManageRiskCommand, ctx: AuditContext) -> RiskDTO:
        ctx.require(MANAGE_RISKS_PERMISSION)
        validate_risk_management(
            status=cmd.status,
            decision=cmd.decision,
            decision_date=cmd.decision_at,
            closure_note=cmd.history_note or cmd.notes,
        )
        if ctx.user_id is None:
            raise NotFoundError("The vulnerability does not exist")
        row = await self.risks.update(
            risk_id,
            {
                "status": cmd.status,
                "assignee": cmd.assignee,
                "target_date": cmd.target_date.isoformat() if cmd.target_date else None,
                "decision": cmd.decision,
                "decision_at": cmd.decision_at.isoformat() if cmd.decision_at else None,
                "notes": cmd.notes,
                "history_note": cmd.history_note,
            },
            ctx.user_id,
        )
        return _to_risk_dto(row, _today_utc())


@dataclass(frozen=True)
class UpdatePentest:
    """Update editable pentest/document metadata."""

    risks: RiskRepository

    async def execute(
        self, document_id: UUID, cmd: PentestCommand, ctx: AuditContext
    ) -> PentestDTO:
        ctx.require(MANAGE_RISKS_PERMISSION)
        owner_email = cmd.default_owner_email.strip().lower()
        values = {
            "service": cmd.service.strip(),
            "service_version": cmd.service_version.strip(),
            "evaluation_name": cmd.evaluation_name.strip(),
            "default_owner_name": cmd.default_owner_name.strip(),
            "default_owner_email": owner_email,
            "report_date": cmd.report_date.isoformat() if cmd.report_date else None,
            "due_date": (cmd.due_date.isoformat() if cmd.due_date else None),
        }
        required_fields = (
            "service",
            "service_version",
            "evaluation_name",
            "default_owner_name",
        )
        if any(not values[field] for field in required_fields) or not owner_email:
            raise InvalidOperationError("Service, version, report name and owner are required")
        if _OWNER_EMAIL.fullmatch(owner_email) is None:
            raise InvalidOperationError("The owner email address is invalid")
        row = await self.risks.update_pentest(document_id, values)
        if row is None:
            raise NotFoundError("The pentest does not exist")
        return PentestDTO(
            document_id=document_id,
            service=str(row["service"]),
            service_version=str(row["service_version"]),
            evaluation_name=str(row["evaluation_name"]),
            default_owner_name=str(row["default_owner_name"]),
            default_owner_email=str(row["default_owner_email"]),
            report_date=_to_date(row.get("report_date")),
            due_date=_to_date(row.get("due_date")),
        )


@dataclass(frozen=True)
class RecordRiskFollowUp:
    risks: RiskRepository

    async def execute(
        self, risk_id: UUID, cmd: FollowUpCommand, ctx: AuditContext
    ) -> RiskHistoryDTO:
        ctx.require(MANAGE_RISKS_PERMISSION)
        note = cmd.note.strip()
        if not note:
            raise InvalidOperationError("A follow-up requires a note")
        if ctx.user_id is None:
            raise NotFoundError("The vulnerability does not exist")
        row = await self.risks.record_follow_up(risk_id, note, ctx.user_id)
        return _to_history_dto(row)


@dataclass(frozen=True)
class PentestFollowUpResult:
    follow_up_id: UUID
    email_status: str


@dataclass(frozen=True)
class RecordPentestFollowUp:
    """Store an append-only follow-up associated with multiple vulnerabilities."""

    risks: RiskRepository
    notifier: EmailNotifier

    async def execute(
        self,
        document_id: UUID,
        risk_ids: list[UUID],
        note: str,
        recipients: list[str],
        ctx: AuditContext,
    ) -> PentestFollowUpResult:
        ctx.require(MANAGE_RISKS_PERMISSION)
        clean_note = note.strip()
        if not clean_note or len(clean_note) > 10000:
            raise InvalidOperationError(
                "The follow-up note is required and cannot exceed 10,000 characters"
            )
        if not risk_ids or len(set(risk_ids)) != len(risk_ids):
            raise InvalidOperationError("Select one or more distinct vulnerabilities")
        emails = [email.strip().lower() for email in recipients]
        if any(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) is None for email in emails):
            raise InvalidOperationError("Each recipient must be a valid email address")
        data = await self.risks.get_pentest_follow_up_data(document_id, risk_ids)
        if len(data["risks"]) != len(risk_ids):
            raise NotFoundError("The selected vulnerabilities do not belong to this pentest")
        follow_up_id = await self.risks.record_pentest_follow_up(
            document_id, risk_ids, clean_note, emails
        )
        if not emails:
            return PentestFollowUpResult(follow_up_id, "not_requested")

        document = data["document"]
        name = str(document.get("evaluation_name") or "Pentest report")
        subject = f"Follow-up - {name}"
        try:
            await self.notifier.send_message(emails, subject, clean_note)
            status = "sent"
        except Exception:
            status = "error"
        await self.risks.update_follow_up_email_status(follow_up_id, status)
        return PentestFollowUpResult(follow_up_id, status)


@dataclass(frozen=True)
class ListPentestFollowUps:
    risks: RiskRepository

    async def execute(self, document_id: UUID | None, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        return await self.risks.list_pentest_follow_ups(document_id)


@dataclass(frozen=True)
class RecordRiskResponse:
    risks: RiskRepository

    async def execute(
        self,
        risk_id: UUID,
        path: str,
        name: str,
        size: int,
        ctx: AuditContext,
    ) -> UUID:
        ctx.require(MANAGE_RISKS_PERMISSION)
        if not name.strip() or len(name.strip()) > 255:
            raise InvalidOperationError("The PDF file name is invalid")
        if not 1 <= size <= 50 * 1024 * 1024:
            raise InvalidOperationError("The PDF must be 50 MB or smaller")
        if not path.startswith(f"{ctx.user_id}/{risk_id}/") or not path.endswith(".pdf"):
            raise InvalidOperationError("The private response file path is invalid")
        return await self.risks.register_risk_response(risk_id, path, name.strip(), size)


@dataclass(frozen=True)
class ListRiskResponses:
    risks: RiskRepository

    async def execute(self, risk_id: UUID, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        risk = await self.risks.get(risk_id)
        if risk is None:
            raise NotFoundError("The vulnerability does not exist")
        return await self.risks.list_risk_responses(risk_id)


@dataclass(frozen=True)
class ListPentestResponses:
    risks: RiskRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        return await self.risks.list_pentest_responses(document_id)


@dataclass(frozen=True)
class RecordPentestResponseFile:
    risks: RiskRepository

    async def execute(
        self,
        document_id: UUID,
        path: str,
        name: str,
        size: int,
        ctx: AuditContext,
    ) -> UUID:
        ctx.require(MANAGE_RISKS_PERMISSION)
        if not name.strip() or len(name.strip()) > 255:
            raise InvalidOperationError("The PDF file name is invalid")
        if not 1 <= size <= 50 * 1024 * 1024:
            raise InvalidOperationError("The PDF must be 50 MB or smaller")
        if not path.startswith(f"{ctx.user_id}/pentest/{document_id}/") or not path.endswith(
            ".pdf"
        ):
            raise InvalidOperationError("The private response file path is invalid")
        return await self.risks.register_pentest_response_file(
            document_id, path, name.strip(), size
        )


@dataclass(frozen=True)
class ListPentestResponseFiles:
    risks: RiskRepository

    async def execute(self, document_id: UUID, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        return await self.risks.list_pentest_response_files(document_id)


@dataclass(frozen=True)
class ListRiskFollowUps:
    risks: RiskRepository

    async def execute(self, ctx: AuditContext) -> list[RiskDTO]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        rows = await self.risks.list_all({"status": "neq.closed"})
        today = _today_utc()
        ids = [UUID(str(f["id"])) for f in rows]
        histories = await self.risks.follow_ups_since(ids, _month_start(today))
        pending_risks = [
            f for f in rows if needs_follow_up(f, histories.get(UUID(str(f["id"])), []), today)
        ]
        pending_risks.sort(
            key=lambda f: (not is_overdue(f, today), f.get("target_date") or "9999-12-31")
        )
        return [_to_risk_dto(f, today) for f in pending_risks]


@dataclass(frozen=True)
class ListRiskAcceptances:
    risks: RiskRepository

    async def execute(self, ctx: AuditContext) -> list[RiskDTO]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        rows = await self.risks.list_all({"status": "eq.accepted", "decision": "not.is.null"})
        today = _today_utc()
        return [_to_risk_dto(f, today) for f in rows if f.get("decision")]


@dataclass(frozen=True)
class GetRiskSummary:
    risks: RiskRepository

    async def execute(self, ctx: AuditContext) -> RiskSummaryDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        rows = await self.risks.list_all({})
        today = _today_utc()
        ids = [UUID(str(f["id"])) for f in rows]
        histories = await self.risks.follow_ups_since(ids, _month_start(today))
        open_risks = [row for row in rows if row.get("status") != "closed"]
        overdue_count = [f for f in rows if is_overdue(f, today)]
        acceptances = [f for f in rows if is_acceptance_current(f, today)]
        pending_risks = [
            row
            for row in open_risks
            if needs_follow_up(row, histories.get(UUID(str(row["id"])), []), today)
        ]
        pending_risks.sort(
            key=lambda f: (not is_overdue(f, today), f.get("target_date") or "9999-12-31")
        )
        status_counts = dict.fromkeys(RISK_STATUSES, 0)
        for row in rows:
            if row.get("status") in status_counts:
                status_counts[row["status"]] += 1
        attention_ids = {UUID(str(row["id"])) for row in pending_risks} | {
            UUID(str(row["id"])) for row in overdue_count
        }
        attention_risks = [row for row in rows if UUID(str(row["id"])) in attention_ids]
        attention_risks.sort(
            key=lambda f: (
                not is_overdue(f, today),
                f.get("target_date") or "9999-12-31",
            )
        )
        return RiskSummaryDTO(
            open=len(open_risks),
            overdue_count=len(overdue_count),
            pending_follow_ups=len(pending_risks),
            current_acceptances=len(acceptances),
            requiring_attention=[_to_risk_dto(f, today) for f in attention_risks[:5]],
            by_status=status_counts,
            by_pentest=_summarize_pentests(rows),
        )


def _summarize_pentests(rows: list[dict[str, Any]]) -> list[PentestSummaryDTO]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        document = row.get("documents") or {}
        if isinstance(document, list):
            document = document[0] if document else {}
        document_id = str(row["document_id"])
        group = groups.setdefault(
            document_id,
            {
                "document": document,
                "total": 0,
                "by_status": dict.fromkeys(RISK_STATUSES, 0),
            },
        )
        group["total"] += 1
        status = str(row.get("status", "open"))
        if status in group["by_status"]:
            group["by_status"][status] += 1

    result = []
    for document_id, group in groups.items():
        document = group["document"]
        result.append(
            PentestSummaryDTO(
                document_id=UUID(document_id),
                service=document.get("service"),
                service_version=document.get("service_version"),
                evaluation_name=str(
                    document.get("evaluation_name") or document.get("file_name") or "Report"
                ),
                document_name=str(document.get("file_name") or "Document"),
                owner=document.get("default_owner_name"),
                due_date=_to_date(document.get("due_date")),
                total_vulnerabilities=group["total"],
                by_status=group["by_status"],
            )
        )
    return sorted(
        result,
        key=lambda item: (
            (item.service or "").casefold(),
            (item.service_version or "").casefold(),
            item.evaluation_name.casefold(),
        ),
    )


@dataclass(frozen=True)
class GenerateRiskReport:
    risks: RiskRepository

    async def execute(self, report_kind: str, ctx: AuditContext) -> list[dict[str, Any]]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        rows = await self.risks.list_all({"detected_in_analysis": "eq.true"})
        today = _today_utc()
        if report_kind == "general":
            return [
                {
                    "service": pentest.service or "",
                    "service_version": pentest.service_version or "",
                    "report": pentest.evaluation_name,
                    "document": pentest.document_name,
                    "owner": pentest.owner or "",
                    "due_date": (pentest.due_date.isoformat() if pentest.due_date else ""),
                    "vulnerabilities": pentest.total_vulnerabilities,
                    **{
                        f"status_{REPORT_STATUSES[status]}": count
                        for status, count in pentest.by_status.items()
                    },
                }
                for pentest in _summarize_pentests(rows)
            ]
        return [
            _detailed_report(row, today)
            for row in sorted(
                rows,
                key=lambda item: (
                    str(item.get("document_id") or ""),
                    str(item.get("title") or "").casefold(),
                ),
            )
        ]


def _detailed_report(row: dict[str, Any], today: date) -> dict[str, Any]:
    dto = _to_risk_dto(row, today)
    vulnerability_code = dto.data.get("code")
    visible_identifier = (
        str(vulnerability_code).strip()
        if isinstance(vulnerability_code, str) and vulnerability_code.strip()
        else ""
    )
    decision = {"acceptance": "Risk acceptance", "remediation": "Remediation"}.get(
        dto.decision or "", ""
    )
    return {
        "service": dto.service or "",
        "service_version": dto.service_version or "",
        "report": dto.evaluation_name or dto.document_name,
        "document": dto.document_name,
        "owner": dto.default_owner_name or "",
        "due_date": dto.pentest_due_date.isoformat() if dto.pentest_due_date else "",
        "vulnerability": visible_identifier,
        "title": dto.title,
        "description": dto.description or "",
        "status": REPORT_STATUSES.get(dto.status, dto.status),
        "responsible": dto.assignee or "",
        "target_date": dto.target_date.isoformat() if dto.target_date else "",
        "decision": decision,
        "decision_expiry": dto.decision_at.isoformat() if dto.decision_at else "",
        # XLSX readers localize boolean display (for example, FALSE in Spanish Excel).
        # Explicit English values keep the exported report language stable.
        "overdue": "Yes" if dto.overdue else "No",
        "score": dto.data.get("score", ""),
        "severity": dto.data.get("severity", ""),
        "recommendation": dto.data.get("recommendation", ""),
        "evidence_pages": (dto.evidence or {}).get("pages", []),
        "evidence_quote": (dto.evidence or {}).get("quote", ""),
    }


# =============================================================================
# Interactive metrics workspace (ADR-88)
# =============================================================================


def _widget_dtos(widgets: list[MetricWidget]) -> list[MetricWidgetDTO]:
    """Translate the domain widgets into their public DTO."""
    return [
        MetricWidgetDTO(
            metric=widget.metric,
            dimension=widget.dimension,
            scope=widget.scope,
            period_days=widget.period_days,
            threshold_days=widget.threshold_days,
            service=widget.service,
        )
        for widget in widgets
    ]


def _widgets_from_payload(payload: Any) -> list[MetricWidget] | None:
    """Read the widgets of a stored layout. Return None when it is not usable."""
    if not isinstance(payload, list):
        return None
    widgets: list[MetricWidget] = []
    for item in payload:
        if not isinstance(item, dict):
            return None
        try:
            widgets.append(
                MetricWidget(
                    metric=str(item.get("metric", "")),
                    dimension=str(item.get("dimension", "none")),
                    scope=str(item.get("scope", "organization")),
                    period_days=int(item.get("period_days", 0)),
                    threshold_days=int(item.get("threshold_days", 0)),
                    service=(str(item["service"]) if item.get("service") is not None else None),
                )
            )
        except TypeError, ValueError:
            return None
    return widgets


def _require_user(ctx: AuditContext) -> UUID:
    """Return the authenticated user of the request."""
    if ctx.user_id is None:
        raise ForbiddenError("The request has no authenticated user")
    return ctx.user_id


def _require_organization(ctx: AuditContext) -> UUID:
    """Return the organization of the request."""
    if ctx.organization_id is None:
        raise ForbiddenError("The user does not belong to an organization")
    return ctx.organization_id


@dataclass(frozen=True)
class QueryRiskMetrics:
    """Count the findings of a batch of widgets (ADR-88).

    The count happens in the database. The batch is bounded by the rules of
    the domain, so one request cannot ask for an unbounded amount of work.
    """

    metrics: RiskMetricsRepository

    async def execute(
        self, ctx: AuditContext, widgets: list[MetricWidgetDTO]
    ) -> list[MetricResultDTO]:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        if not widgets:
            return []
        domain_widgets = [
            MetricWidget(
                metric=widget.metric,
                dimension=widget.dimension,
                scope=widget.scope,
                period_days=widget.period_days,
                threshold_days=widget.threshold_days,
                service=widget.service,
            )
            for widget in widgets
        ]
        for widget in domain_widgets:
            validate_widget(widget)
        payloads = await asyncio.gather(
            *(
                self.metrics.count_metrics(
                    metric=widget.metric,
                    dimension=widget.dimension,
                    scope=widget.scope,
                    period_days=widget.period_days,
                    threshold_days=widget.threshold_days,
                    service=widget.service,
                )
                for widget in domain_widgets
            )
        )
        results: list[MetricResultDTO] = []
        for requested, payload in zip(widgets, payloads, strict=True):
            data = payload if isinstance(payload, dict) else {}
            buckets = data.get("buckets")
            results.append(
                MetricResultDTO(
                    widget=requested,
                    total=int(data.get("total") or 0),
                    truncated=bool(data.get("truncated")),
                    buckets=[
                        MetricBucketDTO(
                            bucket=str(bucket.get("bucket", "")),
                            count=int(bucket.get("count") or 0),
                        )
                        for bucket in (buckets if isinstance(buckets, list) else [])
                        if isinstance(bucket, dict)
                    ],
                )
            )
        return results


@dataclass(frozen=True)
class GetDashboardLayout:
    """Return the layout of the home of the user, or the default one."""

    layouts: DashboardLayoutRepository

    async def execute(self, ctx: AuditContext) -> DashboardLayoutDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        row = await self.layouts.get_layout(_require_user(ctx))
        widgets = _widgets_from_payload(row.get("layout")) if row else None
        if widgets is None:
            return DashboardLayoutDTO(widgets=_widget_dtos(default_layout()), is_default=True)
        try:
            validate_layout(widgets)
        except DomainValidationError:
            # A stored layout that no longer matches the contract is replaced by
            # the default one instead of breaking the home of the user.
            return DashboardLayoutDTO(widgets=_widget_dtos(default_layout()), is_default=True)
        return DashboardLayoutDTO(widgets=_widget_dtos(widgets), is_default=False)


@dataclass(frozen=True)
class SaveDashboardLayout:
    """Store the layout of the home of the user."""

    layouts: DashboardLayoutRepository

    async def execute(
        self, ctx: AuditContext, widgets: list[MetricWidgetDTO]
    ) -> DashboardLayoutDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        domain_widgets = [
            MetricWidget(
                metric=widget.metric,
                dimension=widget.dimension,
                scope=widget.scope,
                period_days=widget.period_days,
                threshold_days=widget.threshold_days,
                service=widget.service,
            )
            for widget in widgets
        ]
        validate_layout(domain_widgets)
        await self.layouts.save_layout(
            _require_user(ctx),
            _require_organization(ctx),
            [widget.__dict__ for widget in domain_widgets],
        )
        return DashboardLayoutDTO(widgets=widgets, is_default=False)


@dataclass(frozen=True)
class ResetDashboardLayout:
    """Restore the default layout of the home of the user."""

    layouts: DashboardLayoutRepository

    async def execute(self, ctx: AuditContext) -> DashboardLayoutDTO:
        ctx.require(VIEW_DOCUMENTS_PERMISSION)
        widgets = default_layout()
        await self.layouts.save_layout(
            _require_user(ctx),
            _require_organization(ctx),
            [widget.__dict__ for widget in widgets],
        )
        return DashboardLayoutDTO(widgets=_widget_dtos(widgets), is_default=True)
