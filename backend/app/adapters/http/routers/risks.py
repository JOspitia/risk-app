"""Portfolio and risk lifecycle endpoints (HU-13)."""

from __future__ import annotations

import csv
import io
import json
from uuid import UUID

import xlsxwriter  # type: ignore[import-untyped]
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.adapters.http.deps import (
    case_generate_risk_report,
    case_get_risk,
    case_get_risk_summary,
    case_list_pentest_follow_ups,
    case_list_pentest_response_files,
    case_list_pentest_responses,
    case_list_risk_acceptances,
    case_list_risk_follow_ups,
    case_list_risk_responses,
    case_list_risks,
    case_record_pentest_follow_up,
    case_record_risk_follow_up,
    case_register_pentest_response_file,
    case_register_risk_response,
    case_update_pentest,
    case_update_risk,
    contexto_auditoria,
    requiere_perfil,
)
from app.adapters.http.responses import Respuesta, RespuestaPaginada
from app.adapters.http.schemas.risks import (
    FollowUpRequest,
    FollowUpVulnerabilityResource,
    ManageRiskRequest,
    PentestFollowUpListResource,
    PentestFollowUpRequest,
    PentestFollowUpResource,
    PentestResource,
    PentestResponseResource,
    RegisterRiskResponseRequest,
    RiskDetailResource,
    RiskHistoryResource,
    RiskResource,
    RiskResponseResource,
    RiskSummaryResource,
    UpdatePentestRequest,
)
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.risks import (
    GenerateRiskReport,
    GetRisk,
    GetRiskSummary,
    ListPentestFollowUps,
    ListPentestResponseFiles,
    ListPentestResponses,
    ListRiskAcceptances,
    ListRiskFollowUps,
    ListRiskResponses,
    ListRisks,
    RecordPentestFollowUp,
    RecordPentestResponseFile,
    RecordRiskFollowUp,
    RecordRiskResponse,
    UpdatePentest,
    UpdateRisk,
)

router = APIRouter(prefix="/api/v1/risks", tags=["risks"])


@router.get("/reports", response_class=Response)
async def generate_risk_report(
    report_type: str = Query("general", pattern="^(general|detailed)$"),
    output_format: str = Query("xlsx", pattern="^(xlsx|json|csv)$"),
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: GenerateRiskReport = Depends(case_generate_risk_report),
) -> Response:
    report_kind = "general" if report_type == "general" else "detailed"
    rows = await use_case.execute(report_kind, ctx)
    if output_format == "json":
        content = json.dumps(rows, ensure_ascii=False, default=str, indent=2).encode("utf-8")
        media_type = "application/json; charset=utf-8"
    elif output_format == "csv":
        text = io.StringIO(newline="")
        fields = list(rows[0]) if rows else _report_fields(report_kind)
        writer = csv.DictWriter(text, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: _csv_value(row.get(field, "")) for field in fields})
        content = text.getvalue().encode("utf-8-sig")
        media_type = "text/csv; charset=utf-8"
    else:
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(
            output,
            {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False},
        )
        worksheet_name = "Pentests" if report_kind == "general" else "Vulnerabilities"
        worksheet = workbook.add_worksheet(worksheet_name)
        fields = list(rows[0]) if rows else _report_fields(report_kind)
        header_format = workbook.add_format(
            {"bold": True, "bg_color": "#E8EEF5", "text_wrap": True}
        )
        for column, field in enumerate(fields):
            worksheet.write(0, column, field.replace("_", " ").title(), header_format)
        for index, row in enumerate(rows, start=1):
            for column, field in enumerate(fields):
                value = row.get(field, "")
                if isinstance(value, (dict, list)):
                    value = json.dumps(value, ensure_ascii=False, default=str)
                worksheet.write(index, column, value)
        worksheet.freeze_panes(1, 0)
        worksheet.autofilter(0, 0, max(len(rows), 1), len(fields) - 1)
        workbook.close()
        content = output.getvalue()
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    name = _report_filename(report_kind, output_format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _report_filename(report_kind: str, output_format: str) -> str:
    extension = "xlsx" if output_format == "xlsx" else output_format
    return f"vulnerability-report-{report_kind}.{extension}"


def _csv_value(value: object) -> str | int | float | bool:
    if isinstance(value, (int, float, bool)):
        return value
    text = (
        json.dumps(value, ensure_ascii=False, default=str)
        if isinstance(value, (dict, list))
        else str(value)
    )
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return f"'{text}"
    return text


def _report_fields(report_kind: str) -> list[str]:
    if report_kind == "general":
        return [
            "service",
            "service_version",
            "report",
            "document",
            "owner",
            "expiration_date",
            "vulnerabilities",
            "status_open",
            "status_in_remediation",
            "status_pending_retest",
            "status_pending_validation",
            "status_accepted",
            "status_closed",
        ]
    return [
        "service",
        "service_version",
        "report",
        "document",
        "owner",
        "expiration_date",
        "vulnerability",
        "title",
        "description",
        "status",
        "responsible",
        "target_date",
        "decision",
        "decision_expiry",
        "overdue",
        "score",
        "severity",
        "recommendation",
        "evidence_pages",
        "evidence_quote",
    ]


@router.get(
    "/pentest/{document_id}/responses",
    response_model=Respuesta[list[PentestResponseResource]],
)
async def list_pentest_responses(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListPentestResponses = Depends(case_list_pentest_responses),
) -> Respuesta[list[PentestResponseResource]]:
    rows = await use_case.execute(document_id, ctx)
    resources = []
    for row in rows:
        risk = row.get("risks") or {}
        if isinstance(risk, list):
            risk = risk[0] if risk else {}
        resources.append(
            PentestResponseResource(
                id=row["id"],
                file_name=row["file_name"],
                file_path=row["file_path"],
                size_bytes=row["size_bytes"],
                created_at=row["created_at"],
                risk_id=risk["id"],
                key=_visible_key(risk),
                title=risk["title"],
            )
        )
    return Respuesta.ok(resources, "Pentest response files listed")


@router.get(
    "/pentest/{document_id}/response-files",
    response_model=Respuesta[list[RiskResponseResource]],
)
async def list_pentest_response_files(
    document_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListPentestResponseFiles = Depends(case_list_pentest_response_files),
) -> Respuesta[list[RiskResponseResource]]:
    rows = await use_case.execute(document_id, ctx)
    return Respuesta.ok(
        [RiskResponseResource(**row) for row in rows], "Pentest response files listed"
    )


@router.post(
    "/pentest/{document_id}/response-files",
    response_model=Respuesta[dict[str, UUID]],
)
async def register_pentest_response_file(
    document_id: UUID,
    cmd: RegisterRiskResponseRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: RecordPentestResponseFile = Depends(case_register_pentest_response_file),
) -> Respuesta[dict[str, UUID]]:
    response_id = await use_case.execute(
        document_id, cmd.file_path, cmd.file_name, cmd.size_bytes, ctx
    )
    return Respuesta.ok({"id": response_id}, "Pentest response file registered")


@router.get("/{risk_id}/responses", response_model=Respuesta[list[RiskResponseResource]])
async def list_risk_responses(
    risk_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListRiskResponses = Depends(case_list_risk_responses),
) -> Respuesta[list[RiskResponseResource]]:
    rows = await use_case.execute(risk_id, ctx)
    return Respuesta.ok(
        [RiskResponseResource(**row) for row in rows], "Vulnerability response files listed"
    )


@router.post("/{risk_id}/responses", response_model=Respuesta[dict[str, UUID]])
async def register_risk_response(
    risk_id: UUID,
    cmd: RegisterRiskResponseRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: RecordRiskResponse = Depends(case_register_risk_response),
) -> Respuesta[dict[str, UUID]]:
    response_id = await use_case.execute(risk_id, cmd.file_path, cmd.file_name, cmd.size_bytes, ctx)
    return Respuesta.ok({"id": response_id}, "Vulnerability response file registered")


@router.get(
    "/follow-ups/pentest",
    response_model=Respuesta[list[PentestFollowUpListResource]],
)
async def list_pentest_follow_ups(
    document_id: UUID | None = Query(None),
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListPentestFollowUps = Depends(case_list_pentest_follow_ups),
) -> Respuesta[list[PentestFollowUpListResource]]:
    rows = await use_case.execute(document_id, ctx)
    resources = []
    for row in rows:
        vulnerabilities = []
        for relation in row.get("pentest_followup_risks") or []:
            risk = relation.get("risks") or {}
            if isinstance(risk, list):
                risk = risk[0] if risk else {}
            vulnerabilities.append(
                FollowUpVulnerabilityResource(
                    risk_id=UUID(str(relation["risk_id"])),
                    key=_visible_key(risk),
                    title=str(risk.get("title") or ""),
                )
            )
        document = row.get("documents") or {}
        if isinstance(document, list):
            document = document[0] if document else {}
        resources.append(
            PentestFollowUpListResource(
                id=UUID(str(row["id"])),
                document_id=UUID(str(row["document_id"])),
                user_id=UUID(str(row["user_id"])) if row.get("user_id") else None,
                service=document.get("service"),
                service_version=document.get("service_version"),
                evaluation_name=document.get("evaluation_name"),
                document_name=str(document.get("file_name") or "Document"),
                note=str(row["note"]),
                recipients=list(row.get("recipients") or []),
                email_status=str(row["email_status"]),
                created_at=row["created_at"],
                vulnerabilities=vulnerabilities,
            )
        )
    return Respuesta.ok(resources, "Pentest follow-ups listed")


def _visible_key(risk: dict[str, object]) -> str:
    data = risk.get("data", risk.get("data"))
    if isinstance(data, dict):
        code = data.get("codigo")
        if isinstance(code, str) and code.strip():
            return code
    key = str(risk.get("key", risk.get("key")) or "")
    if len(key) == 36 and key.count("-") == 4:
        return "Finding"
    return key or str(risk.get("title", risk.get("title")) or "Finding")


@router.post("/follow-ups/pentest", response_model=Respuesta[PentestFollowUpResource])
async def record_pentest_follow_up(
    cmd: PentestFollowUpRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: RecordPentestFollowUp = Depends(case_record_pentest_follow_up),
) -> Respuesta[PentestFollowUpResource]:
    result = await use_case.execute(cmd.document_id, cmd.risk_ids, cmd.note, cmd.recipients, ctx)
    return Respuesta.ok(
        PentestFollowUpResource(follow_up_id=result.follow_up_id, email_status=result.email_status),
        "Pentest follow-up saved",
    )


@router.get("/summary", response_model=Respuesta[RiskSummaryResource])
async def risk_summary(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: GetRiskSummary = Depends(case_get_risk_summary),
) -> Respuesta[RiskSummaryResource]:
    result = await use_case.execute(ctx)
    return Respuesta.ok(RiskSummaryResource.from_dto(result), "Risk summary")


@router.get("/follow-ups", response_model=Respuesta[list[RiskResource]])
async def pending_follow_ups(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListRiskFollowUps = Depends(case_list_risk_follow_ups),
) -> Respuesta[list[RiskResource]]:
    result = await use_case.execute(ctx)
    return Respuesta.ok([RiskResource.from_dto(x) for x in result], "Pending follow-ups")


@router.get("/acceptances", response_model=Respuesta[list[RiskResource]])
async def acceptances(
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListRiskAcceptances = Depends(case_list_risk_acceptances),
) -> Respuesta[list[RiskResource]]:
    result = await use_case.execute(ctx)
    return Respuesta.ok([RiskResource.from_dto(x) for x in result], "Acceptances")


@router.put("/pentest/{document_id}", response_model=Respuesta[PentestResource])
async def update_pentest(
    document_id: UUID,
    cmd: UpdatePentestRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: UpdatePentest = Depends(case_update_pentest),
) -> Respuesta[PentestResource]:
    result = await use_case.execute(document_id, cmd.to_command(), ctx)
    return Respuesta.ok(PentestResource.from_dto(result), "Pentest details updated")


@router.get("", response_model=RespuestaPaginada[list[RiskResource]])
async def list_risks(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=120),
    risk_status: str | None = Query(None, alias="status"),
    service: str | None = Query(None, max_length=200),
    service_version: str | None = Query(None, max_length=100),
    document_id: UUID | None = Query(None),
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: ListRisks = Depends(case_list_risks),
) -> RespuestaPaginada[list[RiskResource]]:
    result = await use_case.execute(
        ctx,
        page=page,
        size=size,
        search=search,
        status=risk_status,
        service=service,
        service_version=service_version,
        document_id=document_id,
    )
    return RespuestaPaginada.ok_paginada(
        [RiskResource.from_dto(x) for x in result.data],
        page=result.page,
        size=result.size,
        total=result.total,
        message="Vulnerabilities listed",
    )


@router.get("/{risk_id}", response_model=Respuesta[RiskDetailResource])
async def get_risk(
    risk_id: UUID,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: GetRisk = Depends(case_get_risk),
) -> Respuesta[RiskDetailResource]:
    result = await use_case.execute(risk_id, ctx)
    return Respuesta.ok(RiskDetailResource.from_dto(result), "Risk consulted")


@router.put("/{risk_id}", response_model=Respuesta[RiskResource])
async def update_risk(
    risk_id: UUID,
    cmd: ManageRiskRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: UpdateRisk = Depends(case_update_risk),
) -> Respuesta[RiskResource]:
    result = await use_case.execute(risk_id, cmd.to_command(), ctx)
    return Respuesta.ok(RiskResource.from_dto(result), "Risk updated")


@router.post("/{risk_id}/follow-ups", response_model=Respuesta[RiskHistoryResource])
async def record_follow_up(
    risk_id: UUID,
    cmd: FollowUpRequest,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
    use_case: RecordRiskFollowUp = Depends(case_record_risk_follow_up),
) -> Respuesta[RiskHistoryResource]:
    result = await use_case.execute(risk_id, cmd.to_command(), ctx)
    return Respuesta.ok(RiskHistoryResource.from_dto(result), "Follow-up recorded")
