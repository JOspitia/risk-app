from uuid import UUID

import pytest

from app.adapters.http.routers.risks import (
    _csv_value,
    _report_filename,
    generate_risk_report,
    get_risk,
)
from app.application.audit.context import AuditContext
from app.application.dto.risks import ManageRiskCommand, PentestCommand
from app.application.use_cases.risks import (
    GenerateRiskReport,
    GetRisk,
    GetRiskSummary,
    ListRisks,
    UpdatePentest,
    UpdateRisk,
)
from app.domain.errors import ForbiddenError, InvalidOperationError
from app.domain.services.permissions import Permissions

USER_ID = UUID("00000000-0000-0000-0000-000000000001")
ORGANIZATION_ID = UUID("00000000-0000-0000-0000-000000000002")
RISK_ID = UUID("00000000-0000-0000-0000-000000000003")

pytestmark = pytest.mark.unit


def audit_context(*permissions: str) -> AuditContext:
    return AuditContext(
        user_id=USER_ID,
        organization_id=ORGANIZATION_ID,
        permissions=Permissions(permissions),
    )


def risk(
    *,
    status: str = "open",
    target_date: str | None = None,
    decision: str | None = None,
    decision_at: str | None = None,
    data: dict | None = None,
) -> dict:
    return {
        "id": str(RISK_ID),
        "document_id": "00000000-0000-0000-0000-000000000004",
        "analysis_id": None,
        "key": "r-abc123",
        "title": "Test finding",
        "description": None,
        "confidence": "high",
        "evidence": None,
        "data": data or {},
        "detected_in_analysis": True,
        "status": status,
        "assignee": None,
        "target_date": target_date,
        "decision": decision,
        "decision_at": decision_at,
        "notes": None,
        "created_at": "2026-11-29T10:00:00Z",
        "updated_at": "2026-11-29T10:00:00Z",
        "documents": {
            "file_name": "report.pdf",
            "service": "Billing API",
            "service_version": "2.1",
            "evaluation_name": "External pentest",
            "default_owner_name": "Security team",
            "due_date": "2026-12-12",
        },
    }


class FakeRiskRepository:
    def __init__(self, rows: list[dict] | None = None) -> None:
        self.rows = rows or []
        self.history: list[dict] = []
        self.query_count = 0
        self.filters: dict = {}
        self.changes: dict | None = None
        self.pentest_changes: dict | None = None
        self.pentest = {
            "service": "Billing API",
            "service_version": "2.1",
            "evaluation_name": "External pentest",
            "default_owner_name": "Security team",
            "default_owner_email": "security@example.test",
            "report_date": None,
            "due_date": "2026-12-12",
        }

    async def list_risks(self, filters: dict, page: int, size: int):
        self.query_count += 1
        self.filters = filters
        return self.rows, len(self.rows)

    async def list_all(self, filters: dict):
        self.query_count += 1
        return self.rows

    async def get(self, risk_id: UUID):
        return self.rows[0] if self.rows else None

    async def update_pentest(self, document_id: UUID, changes: dict):
        self.pentest_changes = changes
        self.pentest = {**self.pentest, **changes}
        return self.pentest

    async def get_history(self, risk_id: UUID):
        return self.history

    async def follow_ups_since(self, risk_ids: list[UUID], since: str):
        return {}

    async def update(self, risk_id: UUID, changes: dict, actor_id: UUID):
        self.changes = changes
        return {**self.rows[0], **changes}

    async def record_follow_up(self, risk_id: UUID, note: str, actor_id: UUID):
        return {
            "id": str(RISK_ID),
            "user_id": str(actor_id),
            "type": "followup",
            "note": note,
            "previous_status": None,
            "new_status": None,
            "created_at": "2026-11-29T10:00:00Z",
        }


@pytest.mark.asyncio
async def test_list_risks_requires_permission_before_querying() -> None:
    repo = FakeRiskRepository([risk()])
    with pytest.raises(ForbiddenError):
        await ListRisks(repo).execute(audit_context("risks.manage"))
    assert repo.query_count == 0


@pytest.mark.asyncio
async def test_list_filters_by_status_service_and_search() -> None:
    row = risk(data={"service_version": None})
    row["documents"]["service"] = "Billing API"
    repo = FakeRiskRepository([row])
    page = await ListRisks(repo).execute(
        audit_context("documents.view"),
        search="C.1",
        status="open",
        service="Billing API",
        page=2,
        size=500,
    )
    assert page.total == 1
    assert page.page == 2
    assert page.size == 100
    assert page.data[0].document_name == "report.pdf"
    assert "data->>code.ilike.*C.1*" in repo.filters["or"]
    assert "key.ilike.*C.1*" in repo.filters["or"]
    assert repo.filters["status"] == "eq.open"
    assert repo.filters["documents.service"] == "eq.Billing API"


@pytest.mark.asyncio
async def test_list_filters_by_database_document_id_column() -> None:
    document_id = UUID("00000000-0000-0000-0000-000000000004")
    repo = FakeRiskRepository([risk()])
    await ListRisks(repo).execute(audit_context("documents.view"), document_id=document_id)

    assert repo.filters["document_id"] == f"eq.{document_id}"
    assert "documento_id" not in repo.filters


@pytest.mark.asyncio
async def test_history_response_exposes_the_actor_display_name() -> None:
    """ADR-70: the history shows the actor's display name, never a raw UUID."""
    repo = FakeRiskRepository([risk()])
    repo.history = [
        {
            "id": "00000000-0000-0000-0000-000000000005",
            "user_id": str(USER_ID),
            "user_name": "Ana Integration Test",
            "type": "status",
            "note": "Remediation assigned",
            "previous_status": "open",
            "new_status": "in_remediation",
            "created_at": "2026-11-29T10:00:00Z",
        }
    ]

    response = await get_risk(
        risk_id=RISK_ID,
        profile=None,  # type: ignore[arg-type]
        ctx=audit_context("documents.view"),
        use_case=GetRisk(repo),
    )

    assert response.data is not None
    assert len(response.data.history) == 1
    event = response.data.history[0]
    assert event.user_id == USER_ID
    assert event.user_name == "Ana Integration Test"
    payload = response.model_dump(by_alias=True)
    assert payload["data"]["history"][0]["user_name"] == "Ana Integration Test"


@pytest.mark.asyncio
async def test_update_risk_validates_before_persisting() -> None:
    repo = FakeRiskRepository([risk()])
    cmd = ManageRiskCommand(
        status="closed",
        assignee=None,
        target_date=None,
        decision=None,
        decision_at=None,
        notes=None,
        history_note=None,
    )
    with pytest.raises(InvalidOperationError, match="closure validation"):
        await UpdateRisk(repo).execute(RISK_ID, cmd, audit_context("risks.manage"))
    assert repo.changes is None


@pytest.mark.asyncio
async def test_update_pentest_updates_owner_and_normalizes_email() -> None:
    repo = FakeRiskRepository()
    cmd = PentestCommand(
        service=" Billing API ",
        service_version=" 2.2 ",
        evaluation_name=" External retest ",
        default_owner_name=" New owner ",
        default_owner_email=" NEW.OWNER@EXAMPLE.TEST ",
        report_date=None,
        due_date=None,
    )

    result = await UpdatePentest(repo).execute(RISK_ID, cmd, audit_context("risks.manage"))

    assert result.default_owner_name == "New owner"
    assert result.default_owner_email == "new.owner@example.test"
    assert repo.pentest_changes is not None
    assert repo.pentest_changes["due_date"] is None


@pytest.mark.asyncio
async def test_update_pentest_requires_permission_before_persisting() -> None:
    repo = FakeRiskRepository()
    cmd = PentestCommand(
        service="Billing API",
        service_version="2.1",
        evaluation_name="External pentest",
        default_owner_name="Security team",
        default_owner_email="security@example.test",
        report_date=None,
        due_date=None,
    )
    with pytest.raises(ForbiddenError):
        await UpdatePentest(repo).execute(RISK_ID, cmd, audit_context("documents.view"))
    assert repo.pentest_changes is None


@pytest.mark.asyncio
async def test_summary_counts_overdue_risks_and_attention_order() -> None:
    overdue = risk(status="in_remediation", target_date="2026-11-01")
    current = risk(status="accepted", decision="acceptance", decision_at="2099-01-01")
    current["id"] = "00000000-0000-0000-0000-000000000005"
    repo = FakeRiskRepository([overdue, current])
    summary = await GetRiskSummary(repo).execute(audit_context("documents.view"))
    assert summary.open == 2
    assert summary.overdue_count == 1
    assert summary.current_acceptances == 1
    assert summary.requiring_attention[0].id == RISK_ID
    assert summary.by_status["in_remediation"] == 1
    assert len(summary.by_pentest) == 1
    assert summary.by_pentest[0].document_id == UUID("00000000-0000-0000-0000-000000000004")
    assert summary.by_pentest[0].total_vulnerabilities == 2


@pytest.mark.asyncio
async def test_general_report_groups_by_document_and_detailed_report_hides_internal_key() -> None:
    first = risk(data={"code": "C.1", "severity": "High"})
    first["decision"] = "acceptance"
    second = {**risk(), "id": "00000000-0000-0000-0000-000000000005"}
    third = {
        **risk(),
        "id": "00000000-0000-0000-0000-000000000006",
        "document_id": "00000000-0000-0000-0000-000000000007",
        "key": "00000000-0000-0000-0000-000000000008",
        "documents": {
            "file_name": "other.pdf",
            "service": "Identity API",
            "service_version": "1.0",
            "evaluation_name": "Identity test",
        },
    }
    repo = FakeRiskRepository([first, second, third])
    use_case = GenerateRiskReport(repo)

    general = await use_case.execute("general", audit_context("documents.view"))
    detailed = await use_case.execute("detailed", audit_context("documents.view"))

    assert len(general) == 2
    billing = next(row for row in general if row["service"] == "Billing API")
    assert billing["vulnerabilities"] == 2
    assert len(detailed) == 3
    assert detailed[0]["vulnerability"] == "C.1"
    assert detailed[0]["title"] == "Test finding"
    assert detailed[0]["overdue"] == "No"
    assert detailed[0]["decision"] == "Risk acceptance"
    # Do not duplicate a title as a fake vulnerability ID or expose the UUID key.
    assert detailed[1]["vulnerability"] == ""
    assert detailed[1]["title"] == "Test finding"
    assert all("id" not in row and "document_id" not in row for row in detailed)


@pytest.mark.asyncio
async def test_detailed_report_names_the_remediation_decision() -> None:
    finding = risk(data={"code": "C.1", "severity": "High"}, decision="remediation")
    repo = FakeRiskRepository([finding])

    detailed = await GenerateRiskReport(repo).execute("detailed", audit_context("documents.view"))

    assert detailed[0]["decision"] == "Remediation"


@pytest.mark.asyncio
async def test_generate_report_requires_permission_before_reading() -> None:
    repo = FakeRiskRepository([risk()])
    with pytest.raises(ForbiddenError):
        await GenerateRiskReport(repo).execute("general", audit_context("risks.manage"))
    assert repo.query_count == 0


@pytest.mark.parametrize(
    ("report_type", "output_format", "expected"),
    [
        ("general", "xlsx", "vulnerability-report-general.xlsx"),
        ("detailed", "xlsx", "vulnerability-report-detailed.xlsx"),
        ("detailed", "csv", "vulnerability-report-detailed.csv"),
        ("detailed", "json", "vulnerability-report-detailed.json"),
    ],
)
def test_report_download_filename_is_in_english(
    report_type: str, output_format: str, expected: str
) -> None:
    assert _report_filename(report_type, output_format) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("output_format", "expected_media_type", "expected_filename"),
    [
        (
            "xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "vulnerability-report-general.xlsx",
        ),
        ("json", "application/json; charset=utf-8", "vulnerability-report-general.json"),
        ("csv", "text/csv; charset=utf-8", "vulnerability-report-general.csv"),
    ],
)
async def test_report_http_response_has_expected_content_type_and_attachment_headers(
    output_format: str, expected_media_type: str, expected_filename: str
) -> None:
    class ReportCase:
        async def execute(self, report_type: str, _ctx: AuditContext) -> list[dict]:
            assert report_type == "general"
            return [{"service": "Billing API", "vulnerabilities": 2}]

    response = await generate_risk_report(
        report_type="general",
        output_format=output_format,
        profile=None,  # type: ignore[arg-type]
        ctx=audit_context("documents.view"),
        use_case=ReportCase(),  # type: ignore[arg-type]
    )

    assert response.media_type == expected_media_type
    assert response.headers["content-disposition"] == f'attachment; filename="{expected_filename}"'
    assert response.body


@pytest.mark.parametrize(
    "value", ["=1+1", "+cmd", "-1+2", "@SUM(A1)", "\tformula", "\rformula", "\nformula"]
)
def test_csv_neutralizes_formula_prefixes(value: str) -> None:
    assert _csv_value(value) == f"'{value}"


@pytest.mark.parametrize("value", ["ordinary text", 12, 1.5, True])
def test_csv_preserves_values_that_are_not_formulas(value: object) -> None:
    assert _csv_value(value) == value
