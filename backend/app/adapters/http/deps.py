"""HTTP-layer guards and dependencies.

A guard is the only way a request can reach a use case without an identity. It
raises the corresponding domain error, which the global handler translates:

- No valid credential -> `UnauthenticatedError` (401).
- Valid credential but no profile -> `ProfileNotFoundError` (403).

Guards **do not decide permissions**: permissions are checked in the use case
(`SKILL.md` 9.1). Guards only check that a request has an authenticated caller.
"""

from __future__ import annotations

from dataclasses import replace
from typing import cast

from fastapi import Request

from app.adapters.email.smtp import SMTPEmailNotifier
from app.adapters.storage.supabase import RESPONSES_BUCKET, SupabasePrivateFile
from app.adapters.supabase.admin import SupabaseUserAdministrator
from app.adapters.supabase.audit import SupabaseAuditRepository
from app.adapters.supabase.client import DataClient
from app.adapters.supabase.documents import (
    AnalysisRepositorySupabase,
    BlockRepositorySupabase,
    DocumentJobRepositorySupabase,
    DocumentRepositorySupabase,
)
from app.adapters.supabase.jobs import SupabaseJobRepository
from app.adapters.supabase.memberships import MembershipRepositorySupabase
from app.adapters.supabase.model_configuration import EngineConfigurationRepositorySupabase
from app.adapters.supabase.organizations import OrganizationNameReaderSupabase
from app.adapters.supabase.profiles import ProfileRepositorySupabase
from app.adapters.supabase.reanalysis import ReanalysisRepositorySupabase
from app.adapters.supabase.reports import (
    DashboardLayoutRepositorySupabase,
    ReportMetricsRepositorySupabase,
)
from app.adapters.supabase.risks import RiskRepositorySupabase
from app.adapters.supabase.role_catalog import RoleCatalogRepositorySupabase
from app.adapters.supabase.saved_risk_views import SupabaseSavedRiskViewRepository
from app.adapters.supabase.sessions import RevokedSessionRepositorySupabase
from app.adapters.supabase.templates import TemplateRepositorySupabase
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.change_password import (
    PASSWORD_CHANGE_CONFIRMED_ACTION,
    ConfirmPasswordChange,
)
from app.application.use_cases.create_user import USER_CREATED_ACTION, CreateUser
from app.application.use_cases.documents import (
    ConfirmDocumentFile,
    DeleteDocument,
    DownloadDocumentFile,
    GetDocumentAnalysis,
    GetDocumentBlocks,
    GetDocumentDetail,
    ListDocuments,
    RegisterAnalysis,
    RegisterDocument,
    VerifyDocumentRetry,
)
from app.application.use_cases.get_active_organization_name import GetActiveOrganizationName
from app.application.use_cases.get_member import GetMember
from app.application.use_cases.jobs import (
    GetJob,
    ListJobs,
    OpenJob,
    ReportJob,
)
from app.application.use_cases.list_users import ListUsers
from app.application.use_cases.manage_roles import (
    CREATE_ROLE_ACTION,
    DELETE_ROLE_ACTION,
    UPDATE_ROLE_ACTION,
    CreateRole,
    DeleteRole,
    UpdateRole,
)
from app.application.use_cases.model_configuration import (
    DeletePersonalConfiguration,
    QueryEngineConfiguration,
    QueryModelCatalog,
    SaveEngineConfiguration,
)
from app.application.use_cases.permissions import GetPermissions
from app.application.use_cases.query_catalog import QueryCatalog
from app.application.use_cases.reanalysis import (
    CompareDocumentAnalyses,
    OpenReanalysis,
    QueryReanalysisStatus,
)
from app.application.use_cases.reports import (
    GetReportLayout,
    QueryReportMetrics,
    QueryWidgetRows,
    ResetReportLayout,
    SaveReportLayout,
)
from app.application.use_cases.resend_credential import (
    CREDENTIAL_RESENT_ACTION,
    ResendCredential,
)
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
from app.application.use_cases.saved_risk_views import SavedRiskViews
from app.application.use_cases.sign_out import SESSION_SIGNED_OUT_ACTION, SignOut
from app.application.use_cases.templates import (
    ActivateTemplateVersion,
    CreateTemplate,
    DeactivateTemplateVersion,
    EditTemplate,
    GetTemplate,
    ListTemplateFilterOptions,
    ListTemplates,
    QueryActiveTemplate,
)
from app.application.use_cases.update_user import UpdateUser
from app.config import Config
from app.domain.entities.credential import SessionCredential
from app.domain.errors import (
    ProfileNotFoundError,
    UnauthenticatedError,
)


def audit_context(request: Request) -> AuditContext:
    """Return the context built by the middleware."""
    return cast(AuditContext, request.state.audit)


def session_credential(request: Request) -> SessionCredential:
    """Return the request's verified credential, or raise 401."""
    credential = cast(SessionCredential | None, getattr(request.state, "credential", None))
    if credential is None:
        raise UnauthenticatedError()
    return credential


def require_authenticated(request: Request) -> SessionCredential:
    """Guard requiring an authenticated request."""
    return session_credential(request)


def require_profile(request: Request) -> ProfileDTO:
    """Guard requiring the authenticated user to have a profile.

    A valid token without a row in `profiles` returns `403 profile_not_found`,
    not 401 or 404 (SP-07 in HU-01).
    """
    session_credential(request)
    profile = cast(ProfileDTO | None, getattr(request.state, "profile", None))
    if profile is None:
        raise ProfileNotFoundError()
    return profile


def get_active_organization_name_use_case(request: Request) -> GetActiveOrganizationName:
    return GetActiveOrganizationName(OrganizationNameReaderSupabase(data_client(request)))


def data_client(request: Request) -> DataClient:
    """Return the request's data client with the user's JWT propagated."""
    client = cast(DataClient | None, getattr(request.state, "data_client", None))
    if client is None:
        raise UnauthenticatedError()
    return client


def job_use_cases(request: Request) -> tuple[OpenJob, GetJob, ReportJob]:
    """Compose use cases for the lifecycle of a job."""
    repository = SupabaseJobRepository(data_client(request))
    return OpenJob(repository), GetJob(repository), ReportJob(repository)


def list_jobs_use_case(request: Request) -> ListJobs:
    """Compose the use case for the job queue view."""
    return ListJobs(SupabaseJobRepository(data_client(request)))


def sign_out_use_case(request: Request) -> SignOut:
    """Build the sign-out use case with this request's ports."""
    client = data_client(request)
    return SignOut(
        sessions=RevokedSessionRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def sign_out_context(request: Request) -> AuditContext:
    """Return the audit context with the sign-out action."""
    return replace(audit_context(request), action=SESSION_SIGNED_OUT_ACTION)


def confirm_password_change_use_case(request: Request) -> ConfirmPasswordChange:
    """Build the password-change confirmation use case."""
    client = data_client(request)
    return ConfirmPasswordChange(
        profiles=ProfileRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def password_change_context(request: Request) -> AuditContext:
    """Return the audit context with the password-change action."""
    return replace(audit_context(request), action=PASSWORD_CHANGE_CONFIRMED_ACTION)


def case_query_catalog(request: Request) -> QueryCatalog:
    """Build the role-catalog use case with this request's ports."""
    client = data_client(request)
    return QueryCatalog(catalog=RoleCatalogRepositorySupabase(client))


def case_create_role(request: Request) -> CreateRole:
    """Build the use case for creating a catalog role."""
    client = data_client(request)
    return CreateRole(
        catalog=RoleCatalogRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_update_role(request: Request) -> UpdateRole:
    """Build the use case for updating a catalog role."""
    client = data_client(request)
    return UpdateRole(
        catalog=RoleCatalogRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_delete_role(request: Request) -> DeleteRole:
    """Build the use case for deleting a catalog role."""
    client = data_client(request)
    return DeleteRole(
        catalog=RoleCatalogRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_query_permissions(request: Request) -> GetPermissions:
    """Build the use case for retrieving the actor's effective permissions.

    It needs no ports: permissions are already resolved in the context, once
    per request.
    """
    return GetPermissions()


def case_get_member(request: Request) -> GetMember:
    """Build the use case for retrieving an organization member's profile."""
    client = data_client(request)
    return GetMember(profiles=ProfileRepositorySupabase(client))


def role_creation_context(request: Request) -> AuditContext:
    """Return the audit context with the role-creation action."""
    return replace(audit_context(request), action=CREATE_ROLE_ACTION)


def role_update_context(request: Request) -> AuditContext:
    """Return the audit context with the role-update action."""
    return replace(audit_context(request), action=UPDATE_ROLE_ACTION)


def role_deletion_context(request: Request) -> AuditContext:
    """Return the audit context with the role-deletion action."""
    return replace(audit_context(request), action=DELETE_ROLE_ACTION)


def _user_administrator(request: Request) -> SupabaseUserAdministrator:
    """Build the account-administration adapter.

    This is the backend's **only** adapter that receives the service key
    (`SKILL.md` 9.2). The dependency provider builds it because this is the
    only place that knows where the key comes from.
    """
    config = cast(Config, request.app.state.config)
    client = data_client(request)
    return SupabaseUserAdministrator(client.http, config)


def case_create_user(request: Request) -> CreateUser:
    """Build the user-creation use case with this request's ports."""
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    return CreateUser(
        profiles=ProfileRepositorySupabase(client),
        memberships=MembershipRepositorySupabase(client),
        catalog=RoleCatalogRepositorySupabase(client),
        administrator=_user_administrator(request),
        notifier=SMTPEmailNotifier(config),
        audit=SupabaseAuditRepository(client),
    )


def case_list_users(request: Request) -> ListUsers:
    """Build the use case for listing organization members."""
    client = data_client(request)
    return ListUsers(
        profiles=ProfileRepositorySupabase(client),
        memberships=MembershipRepositorySupabase(client),
    )


def case_modify_user(request: Request) -> UpdateUser:
    """Build the use case for changing a user's role, organization, or status."""
    client = data_client(request)
    return UpdateUser(
        profiles=ProfileRepositorySupabase(client),
        memberships=MembershipRepositorySupabase(client),
        catalog=RoleCatalogRepositorySupabase(client),
        administrator=_user_administrator(request),
        audit=SupabaseAuditRepository(client),
    )


def case_resend_credential(request: Request) -> ResendCredential:
    """Build the use case for resending a temporary credential."""
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    return ResendCredential(
        profiles=ProfileRepositorySupabase(client),
        memberships=MembershipRepositorySupabase(client),
        administrator=_user_administrator(request),
        notifier=SMTPEmailNotifier(config),
        audit=SupabaseAuditRepository(client),
    )


def user_creation_context(request: Request) -> AuditContext:
    """Return the audit context with the user-creation action."""
    return replace(audit_context(request), action=USER_CREATED_ACTION)


def credential_resend_context(request: Request) -> AuditContext:
    """Return the audit context with the credential-resend action."""
    return replace(audit_context(request), action=CREDENTIAL_RESENT_ACTION)


def _allowed_models(request: Request) -> tuple[str, ...] | None:
    """Return the model catalog restriction, if configured.

    `None` means "unrestricted": all catalog models are available. The
    `AVAILABLE_MODELS` environment variable restricts the catalog on managed
    devices (HU-04, section 4).
    """
    config = cast(Config, request.app.state.config)
    return tuple(config.available_models) or None


def case_query_engine_configuration(request: Request) -> QueryEngineConfiguration:
    """Build the use case for retrieving the effective engine configuration."""
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    return QueryEngineConfiguration(
        configuration=EngineConfigurationRepositorySupabase(client),
        allowed_models=_allowed_models(request),
        max_temperature=config.max_temperature,
    )


def case_save_engine_configuration(request: Request) -> SaveEngineConfiguration:
    """Build the use case for saving the engine configuration."""
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    return SaveEngineConfiguration(
        configuration=EngineConfigurationRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
        allowed_models=_allowed_models(request),
        max_temperature=config.max_temperature,
    )


def case_query_model_catalog(request: Request) -> QueryModelCatalog:
    """Build the use case for retrieving the browser model catalog."""
    return QueryModelCatalog(allowed_models=_allowed_models(request))


def case_delete_personal_configuration(request: Request) -> DeletePersonalConfiguration:
    """Build the use case for deleting personal configuration."""
    client = data_client(request)
    return DeletePersonalConfiguration(
        configuration=EngineConfigurationRepositorySupabase(client),
        allowed_models=_allowed_models(request),
    )


def _private_file(request: Request) -> SupabasePrivateFile:
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    if client.token is None:
        raise UnauthenticatedError()
    return SupabasePrivateFile(
        supabase_url=config.supabase_url,
        anon_key=config.supabase_anon_key,
        token=client.token,
        url_public=config.url_public,
    )


def _response_file(request: Request) -> SupabasePrivateFile:
    """Return the adapter of the `responses` bucket (the PDF responses)."""
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    if client.token is None:
        raise UnauthenticatedError()
    return SupabasePrivateFile(
        supabase_url=config.supabase_url,
        anon_key=config.supabase_anon_key,
        token=client.token,
        url_public=config.url_public,
        bucket=RESPONSES_BUCKET,
    )


def case_list_documents(request: Request) -> ListDocuments:
    client = data_client(request)
    return ListDocuments(
        documents=DocumentRepositorySupabase(client),
        jobs=DocumentJobRepositorySupabase(client),
    )


def case_get_document(request: Request) -> GetDocumentDetail:
    client = data_client(request)
    return GetDocumentDetail(
        documents=DocumentRepositorySupabase(client),
        jobs=DocumentJobRepositorySupabase(client),
    )


def case_get_analysis(request: Request) -> GetDocumentAnalysis:
    client = data_client(request)
    return GetDocumentAnalysis(
        documents=DocumentRepositorySupabase(client),
        analysis=AnalysisRepositorySupabase(client),
    )


def case_get_blocks(request: Request) -> GetDocumentBlocks:
    client = data_client(request)
    return GetDocumentBlocks(
        documents=DocumentRepositorySupabase(client),
        chunks=BlockRepositorySupabase(client),
    )


def case_register_document(request: Request) -> RegisterDocument:
    client = data_client(request)
    config = cast(Config, request.app.state.config)
    return RegisterDocument(
        documents=DocumentRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
        maximum_bytes=min(config.max_upload_mb, 50) * 1024 * 1024,
    )


def case_verify_document_retry(request: Request) -> VerifyDocumentRetry:
    config = cast(Config, request.app.state.config)
    return VerifyDocumentRetry(
        documents=DocumentRepositorySupabase(data_client(request)),
        maximum_bytes=min(config.max_upload_mb, 50) * 1024 * 1024,
    )


def case_confirm_file(request: Request) -> ConfirmDocumentFile:
    client = data_client(request)
    return ConfirmDocumentFile(
        documents=DocumentRepositorySupabase(client),
        files=_private_file(request),
        audit=SupabaseAuditRepository(client),
    )


def case_download_file(request: Request) -> DownloadDocumentFile:
    client = data_client(request)
    return DownloadDocumentFile(
        documents=DocumentRepositorySupabase(client),
        files=_private_file(request),
        audit=SupabaseAuditRepository(client),
    )


def case_delete_document(request: Request) -> DeleteDocument:
    client = data_client(request)
    return DeleteDocument(
        documents=DocumentRepositorySupabase(client),
        files=_private_file(request),
        audit=SupabaseAuditRepository(client),
        risks=RiskRepositorySupabase(client),
        response_files=_response_file(request),
    )


def case_query_active_template(request: Request) -> QueryActiveTemplate:
    """Build the use case for retrieving the organization's active template."""
    client = data_client(request)
    return QueryActiveTemplate(templates=TemplateRepositorySupabase(client))


def case_list_templates(request: Request) -> ListTemplates:
    """Build the use case for listing visible templates."""
    client = data_client(request)
    return ListTemplates(templates=TemplateRepositorySupabase(client))


def case_list_template_filter_options(request: Request) -> ListTemplateFilterOptions:
    """Build the use case for listing template versions available as filters."""
    client = data_client(request)
    return ListTemplateFilterOptions(templates=TemplateRepositorySupabase(client))


def case_get_template(request: Request) -> GetTemplate:
    """Build the use case for retrieving a template's details."""
    client = data_client(request)
    return GetTemplate(templates=TemplateRepositorySupabase(client))


def case_create_template(request: Request) -> CreateTemplate:
    """Build the use case for creating a template."""
    client = data_client(request)
    return CreateTemplate(
        templates=TemplateRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_edit_template(request: Request) -> EditTemplate:
    """Build the use case for editing a template."""
    client = data_client(request)
    return EditTemplate(
        templates=TemplateRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_activate_template_version(request: Request) -> ActivateTemplateVersion:
    """Build the use case for activating a template version."""
    client = data_client(request)
    return ActivateTemplateVersion(
        templates=TemplateRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_deactivate_template_version(request: Request) -> DeactivateTemplateVersion:
    """Build the use case for deactivating a template version."""
    client = data_client(request)
    return DeactivateTemplateVersion(
        templates=TemplateRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_register_analysis(request: Request) -> RegisterAnalysis:
    """Build the use case that registers and persists an analysis result."""
    client = data_client(request)
    return RegisterAnalysis(
        documents=DocumentRepositorySupabase(client),
        templates=TemplateRepositorySupabase(client),
        configuration=EngineConfigurationRepositorySupabase(client),
        analysis=AnalysisRepositorySupabase(client),
        query=ReanalysisRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
        available_models=_allowed_models(request),
    )


def case_open_reanalysis(request: Request) -> OpenReanalysis:
    """Build the use case that starts a reanalysis job."""
    client = data_client(request)
    return OpenReanalysis(
        documents=DocumentRepositorySupabase(client),
        templates=TemplateRepositorySupabase(client),
        reanalysis=ReanalysisRepositorySupabase(client),
        audit=SupabaseAuditRepository(client),
    )


def case_query_reanalysis_status(request: Request) -> QueryReanalysisStatus:
    """Build the use case that checks whether a document can be reanalyzed."""
    client = data_client(request)
    return QueryReanalysisStatus(
        templates=TemplateRepositorySupabase(client),
        reanalysis=ReanalysisRepositorySupabase(client),
    )


def case_list_risks(request: Request) -> ListRisks:
    return ListRisks(RiskRepositorySupabase(data_client(request)))


def case_get_risk(request: Request) -> GetRisk:
    return GetRisk(RiskRepositorySupabase(data_client(request)))


def case_update_risk(request: Request) -> UpdateRisk:
    return UpdateRisk(RiskRepositorySupabase(data_client(request)))


def case_update_pentest(request: Request) -> UpdatePentest:
    return UpdatePentest(RiskRepositorySupabase(data_client(request)))


def case_record_risk_follow_up(request: Request) -> RecordRiskFollowUp:
    return RecordRiskFollowUp(RiskRepositorySupabase(data_client(request)))


def case_record_pentest_follow_up(request: Request) -> RecordPentestFollowUp:
    config = cast(Config, request.app.state.config)
    return RecordPentestFollowUp(
        RiskRepositorySupabase(data_client(request)), SMTPEmailNotifier(config)
    )


def case_list_pentest_follow_ups(request: Request) -> ListPentestFollowUps:
    return ListPentestFollowUps(RiskRepositorySupabase(data_client(request)))


def case_register_risk_response(request: Request) -> RecordRiskResponse:
    return RecordRiskResponse(RiskRepositorySupabase(data_client(request)))


def case_list_risk_responses(request: Request) -> ListRiskResponses:
    return ListRiskResponses(RiskRepositorySupabase(data_client(request)))


def case_list_pentest_responses(request: Request) -> ListPentestResponses:
    return ListPentestResponses(RiskRepositorySupabase(data_client(request)))


def case_register_pentest_response_file(request: Request) -> RecordPentestResponseFile:
    return RecordPentestResponseFile(RiskRepositorySupabase(data_client(request)))


def case_list_pentest_response_files(request: Request) -> ListPentestResponseFiles:
    return ListPentestResponseFiles(RiskRepositorySupabase(data_client(request)))


def case_list_risk_follow_ups(request: Request) -> ListRiskFollowUps:
    return ListRiskFollowUps(RiskRepositorySupabase(data_client(request)))


def case_list_risk_acceptances(request: Request) -> ListRiskAcceptances:
    return ListRiskAcceptances(RiskRepositorySupabase(data_client(request)))


def case_get_risk_summary(request: Request) -> GetRiskSummary:
    return GetRiskSummary(RiskRepositorySupabase(data_client(request)))


def case_query_report_metrics(request: Request) -> QueryReportMetrics:
    return QueryReportMetrics(ReportMetricsRepositorySupabase(data_client(request)))


def case_query_widget_rows(request: Request) -> QueryWidgetRows:
    return QueryWidgetRows(ReportMetricsRepositorySupabase(data_client(request)))


def saved_risk_views_case(request: Request) -> SavedRiskViews:
    client = data_client(request)
    return SavedRiskViews(
        SupabaseSavedRiskViewRepository(client), ProfileRepositorySupabase(client)
    )


def case_get_report_layout(request: Request) -> GetReportLayout:
    return GetReportLayout(DashboardLayoutRepositorySupabase(data_client(request)))


def case_save_report_layout(request: Request) -> SaveReportLayout:
    return SaveReportLayout(DashboardLayoutRepositorySupabase(data_client(request)))


def case_reset_report_layout(request: Request) -> ResetReportLayout:
    return ResetReportLayout(DashboardLayoutRepositorySupabase(data_client(request)))


def case_generate_risk_report(request: Request) -> GenerateRiskReport:
    return GenerateRiskReport(RiskRepositorySupabase(data_client(request)))


def case_compare_analyses(request: Request) -> CompareDocumentAnalyses:
    """Build the use case that compares the current and previous analyses."""
    client = data_client(request)
    return CompareDocumentAnalyses(reanalysis=ReanalysisRepositorySupabase(client))
