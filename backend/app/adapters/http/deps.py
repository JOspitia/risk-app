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

from app.adapters.email.smtp import NotificadorCorreoSMTP
from app.adapters.storage.supabase import ArchivoPrivadoSupabase
from app.adapters.supabase.admin import SupabaseUserAdministrator
from app.adapters.supabase.audit import SupabaseAuditRepository
from app.adapters.supabase.client import DataClient
from app.adapters.supabase.documents import (
    AnalisisRepositorySupabase,
    BloqueRepositorySupabase,
    DocumentoRepositorySupabase,
    TrabajoDocumentoRepositorySupabase,
)
from app.adapters.supabase.jobs import SupabaseJobRepository
from app.adapters.supabase.memberships import MembresiaRepositorySupabase
from app.adapters.supabase.model_configuration import ConfiguracionMotorRepositorySupabase
from app.adapters.supabase.profiles import PerfilRepositorySupabase
from app.adapters.supabase.reanalysis import ReanalysisRepositorySupabase
from app.adapters.supabase.risks import RiskRepositorySupabase
from app.adapters.supabase.role_catalog import CatalogoRolesRepositorySupabase
from app.adapters.supabase.sessions import RevokedSessionRepositorySupabase
from app.adapters.supabase.templates import PlantillaRepositorySupabase
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.application.use_cases.change_password import (
    PASSWORD_CHANGE_CONFIRMED_ACTION,
    ConfirmPasswordChange,
)
from app.application.use_cases.create_user import ACCION_USUARIO_CREADO, CrearUsuario
from app.application.use_cases.documents import (
    ConfirmarArchivoDocumento,
    DescargarArchivoDocumento,
    EliminarDocumento,
    ListarDocumentos,
    ObtenerAnalisisDocumento,
    ObtenerBloquesDocumento,
    ObtenerDetalleDocumento,
    RegistrarAnalisis,
    RegistrarDocumento,
    VerificarReintentoDocumento,
)
from app.application.use_cases.get_member import ObtenerMiembro
from app.application.use_cases.jobs import (
    GetJob,
    ListJobs,
    OpenJob,
    ReportJob,
)
from app.application.use_cases.list_users import ListarUsuarios
from app.application.use_cases.manage_roles import (
    ACCION_CREAR_ROL,
    ACCION_ELIMINAR_ROL,
    ACCION_MODIFICAR_ROL,
    ActualizarRol,
    CrearRol,
    EliminarRol,
)
from app.application.use_cases.model_configuration import (
    ConsultarCatalogoModelos,
    ConsultarConfiguracionMotor,
    EliminarConfiguracionPersonal,
    GuardarConfiguracionMotor,
)
from app.application.use_cases.permissions import GetPermissions
from app.application.use_cases.query_catalog import ConsultarCatalogo
from app.application.use_cases.reanalysis import (
    CompareDocumentAnalyses,
    OpenReanalysis,
    QueryReanalysisStatus,
)
from app.application.use_cases.resend_credential import (
    ACCION_CREDENCIAL_REENVIADA,
    ReenviarCredencial,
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
from app.application.use_cases.sign_out import SESSION_SIGNED_OUT_ACTION, SignOut
from app.application.use_cases.templates import (
    ActivarVersionPlantilla,
    ConsultarPlantillaActiva,
    CrearPlantilla,
    DesactivarVersionPlantilla,
    EditarPlantilla,
    ListarOpcionesFiltroPlantillas,
    ListarPlantillas,
    ObtenerPlantilla,
)
from app.application.use_cases.update_user import ModificarUsuario
from app.config import Config
from app.domain.entities.credential import SessionCredential
from app.domain.errors import (
    ProfileNotFoundError,
    UnauthenticatedError,
)


def contexto_auditoria(request: Request) -> AuditContext:
    """Return the context built by the middleware."""
    return cast(AuditContext, request.state.audit)


def credencial_sesion(request: Request) -> SessionCredential:
    """Return the request's verified credential, or raise 401."""
    credencial = cast(SessionCredential | None, getattr(request.state, "credencial", None))
    if credencial is None:
        raise UnauthenticatedError()
    return credencial


def requiere_autenticado(request: Request) -> SessionCredential:
    """Guard requiring an authenticated request."""
    return credencial_sesion(request)


def requiere_perfil(request: Request) -> ProfileDTO:
    """Guard requiring the authenticated user to have a profile.

    A valid token without a row in `perfiles` returns `403 perfil_inexistente`,
    not 401 or 404 (SP-07 in HU-01).
    """
    credencial_sesion(request)
    profile = cast(ProfileDTO | None, getattr(request.state, "profile", None))
    if profile is None:
        raise ProfileNotFoundError()
    return profile


def cliente_datos(request: Request) -> DataClient:
    """Return the request's data client with the user's JWT propagated."""
    cliente = cast(DataClient | None, getattr(request.state, "cliente_datos", None))
    if cliente is None:
        raise UnauthenticatedError()
    return cliente


def job_use_cases(request: Request) -> tuple[OpenJob, GetJob, ReportJob]:
    """Compose use cases for the lifecycle of a job."""
    repository = SupabaseJobRepository(cliente_datos(request))
    return OpenJob(repository), GetJob(repository), ReportJob(repository)


def list_jobs_use_case(request: Request) -> ListJobs:
    """Compose the use case for the job queue view."""
    return ListJobs(SupabaseJobRepository(cliente_datos(request)))


def sign_out_use_case(request: Request) -> SignOut:
    """Build the sign-out use case with this request's ports."""
    cliente = cliente_datos(request)
    return SignOut(
        sessions=RevokedSessionRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def sign_out_context(request: Request) -> AuditContext:
    """Return the audit context with the sign-out action."""
    return replace(contexto_auditoria(request), action=SESSION_SIGNED_OUT_ACTION)


def confirm_password_change_use_case(request: Request) -> ConfirmPasswordChange:
    """Build the password-change confirmation use case."""
    cliente = cliente_datos(request)
    return ConfirmPasswordChange(
        profiles=PerfilRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def password_change_context(request: Request) -> AuditContext:
    """Return the audit context with the password-change action."""
    return replace(contexto_auditoria(request), action=PASSWORD_CHANGE_CONFIRMED_ACTION)


def caso_consultar_catalogo(request: Request) -> ConsultarCatalogo:
    """Build the role-catalog use case with this request's ports."""
    cliente = cliente_datos(request)
    return ConsultarCatalogo(catalogo=CatalogoRolesRepositorySupabase(cliente))


def caso_crear_rol(request: Request) -> CrearRol:
    """Build the use case for creating a catalog role."""
    cliente = cliente_datos(request)
    return CrearRol(
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_actualizar_rol(request: Request) -> ActualizarRol:
    """Build the use case for updating a catalog role."""
    cliente = cliente_datos(request)
    return ActualizarRol(
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_eliminar_rol(request: Request) -> EliminarRol:
    """Build the use case for deleting a catalog role."""
    cliente = cliente_datos(request)
    return EliminarRol(
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_consultar_permisos(request: Request) -> GetPermissions:
    """Build the use case for retrieving the actor's effective permissions.

    It needs no ports: permissions are already resolved in the context, once
    per request.
    """
    return GetPermissions()


def caso_obtener_miembro(request: Request) -> ObtenerMiembro:
    """Build the use case for retrieving an organization member's profile."""
    cliente = cliente_datos(request)
    return ObtenerMiembro(profiles=PerfilRepositorySupabase(cliente))


def contexto_de_creacion_rol(request: Request) -> AuditContext:
    """Return the audit context with the role-creation action."""
    return replace(contexto_auditoria(request), action=ACCION_CREAR_ROL)


def contexto_de_modificacion_rol(request: Request) -> AuditContext:
    """Return the audit context with the role-update action."""
    return replace(contexto_auditoria(request), action=ACCION_MODIFICAR_ROL)


def contexto_de_eliminacion_rol(request: Request) -> AuditContext:
    """Return the audit context with the role-deletion action."""
    return replace(contexto_auditoria(request), action=ACCION_ELIMINAR_ROL)


def _administrador_de_usuarios(request: Request) -> SupabaseUserAdministrator:
    """Build the account-administration adapter.

    This is the backend's **only** adapter that receives the service key
    (`SKILL.md` 9.2). The dependency provider builds it because this is the
    only place that knows where the key comes from.
    """
    config = cast(Config, request.app.state.config)
    cliente = cliente_datos(request)
    return SupabaseUserAdministrator(cliente.http, config)


def caso_crear_usuario(request: Request) -> CrearUsuario:
    """Build the user-creation use case with this request's ports."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return CrearUsuario(
        profiles=PerfilRepositorySupabase(cliente),
        memberships=MembresiaRepositorySupabase(cliente),
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        administrador=_administrador_de_usuarios(request),
        notificador=NotificadorCorreoSMTP(config),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_listar_usuarios(request: Request) -> ListarUsuarios:
    """Build the use case for listing organization members."""
    cliente = cliente_datos(request)
    return ListarUsuarios(
        profiles=PerfilRepositorySupabase(cliente),
        memberships=MembresiaRepositorySupabase(cliente),
    )


def caso_modificar_usuario(request: Request) -> ModificarUsuario:
    """Build the use case for changing a user's role, organization, or status."""
    cliente = cliente_datos(request)
    return ModificarUsuario(
        profiles=PerfilRepositorySupabase(cliente),
        memberships=MembresiaRepositorySupabase(cliente),
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        administrador=_administrador_de_usuarios(request),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_reenviar_credencial(request: Request) -> ReenviarCredencial:
    """Build the use case for resending a temporary credential."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return ReenviarCredencial(
        profiles=PerfilRepositorySupabase(cliente),
        memberships=MembresiaRepositorySupabase(cliente),
        administrador=_administrador_de_usuarios(request),
        notificador=NotificadorCorreoSMTP(config),
        audit=SupabaseAuditRepository(cliente),
    )


def contexto_de_creacion_usuario(request: Request) -> AuditContext:
    """Return the audit context with the user-creation action."""
    return replace(contexto_auditoria(request), action=ACCION_USUARIO_CREADO)


def contexto_de_reenvio_de_credencial(request: Request) -> AuditContext:
    """Return the audit context with the credential-resend action."""
    return replace(contexto_auditoria(request), action=ACCION_CREDENCIAL_REENVIADA)


def _modelos_permitidos(request: Request) -> tuple[str, ...] | None:
    """Return the model catalog restriction, if configured.

    `None` means "unrestricted": all catalog models are available. The
    `AVAILABLE_MODELS` environment variable restricts the catalog on managed
    devices (HU-04, section 4).
    """
    config = cast(Config, request.app.state.config)
    return tuple(config.modelos_disponibles) or None


def caso_consultar_configuracion_motor(request: Request) -> ConsultarConfiguracionMotor:
    """Build the use case for retrieving the effective engine configuration."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return ConsultarConfiguracionMotor(
        configuration=ConfiguracionMotorRepositorySupabase(cliente),
        modelos_permitidos=_modelos_permitidos(request),
        maximo_temperatura=config.maximo_temperatura,
    )


def caso_guardar_configuracion_motor(request: Request) -> GuardarConfiguracionMotor:
    """Build the use case for saving the engine configuration."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return GuardarConfiguracionMotor(
        configuration=ConfiguracionMotorRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
        modelos_permitidos=_modelos_permitidos(request),
        maximo_temperatura=config.maximo_temperatura,
    )


def caso_consultar_catalogo_modelos(request: Request) -> ConsultarCatalogoModelos:
    """Build the use case for retrieving the browser model catalog."""
    return ConsultarCatalogoModelos(modelos_permitidos=_modelos_permitidos(request))


def caso_eliminar_configuracion_personal(request: Request) -> EliminarConfiguracionPersonal:
    """Build the use case for deleting personal configuration."""
    cliente = cliente_datos(request)
    return EliminarConfiguracionPersonal(
        configuration=ConfiguracionMotorRepositorySupabase(cliente),
        modelos_permitidos=_modelos_permitidos(request),
    )


def _archivo_privado(request: Request) -> ArchivoPrivadoSupabase:
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    if cliente.token is None:
        raise UnauthenticatedError()
    return ArchivoPrivadoSupabase(
        supabase_url=config.supabase_url,
        anon_key=config.supabase_anon_key,
        token=cliente.token,
        url_public=config.url_public,
    )


def caso_listar_documentos(request: Request) -> ListarDocumentos:
    cliente = cliente_datos(request)
    return ListarDocumentos(
        documents=DocumentoRepositorySupabase(cliente),
        jobs=TrabajoDocumentoRepositorySupabase(cliente),
    )


def caso_obtener_documento(request: Request) -> ObtenerDetalleDocumento:
    cliente = cliente_datos(request)
    return ObtenerDetalleDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        jobs=TrabajoDocumentoRepositorySupabase(cliente),
    )


def caso_obtener_analisis(request: Request) -> ObtenerAnalisisDocumento:
    cliente = cliente_datos(request)
    return ObtenerAnalisisDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        analysis=AnalisisRepositorySupabase(cliente),
    )


def caso_obtener_bloques(request: Request) -> ObtenerBloquesDocumento:
    cliente = cliente_datos(request)
    return ObtenerBloquesDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        chunks=BloqueRepositorySupabase(cliente),
    )


def caso_registrar_documento(request: Request) -> RegistrarDocumento:
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return RegistrarDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
        maximum_bytes=min(config.max_upload_mb, 50) * 1024 * 1024,
    )


def caso_verificar_reintento_documento(request: Request) -> VerificarReintentoDocumento:
    config = cast(Config, request.app.state.config)
    return VerificarReintentoDocumento(
        documents=DocumentoRepositorySupabase(cliente_datos(request)),
        maximum_bytes=min(config.max_upload_mb, 50) * 1024 * 1024,
    )


def caso_confirmar_archivo(request: Request) -> ConfirmarArchivoDocumento:
    cliente = cliente_datos(request)
    return ConfirmarArchivoDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        archivos=_archivo_privado(request),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_descargar_archivo(request: Request) -> DescargarArchivoDocumento:
    cliente = cliente_datos(request)
    return DescargarArchivoDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        archivos=_archivo_privado(request),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_eliminar_documento(request: Request) -> EliminarDocumento:
    cliente = cliente_datos(request)
    return EliminarDocumento(
        documents=DocumentoRepositorySupabase(cliente),
        archivos=_archivo_privado(request),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_consultar_plantilla_activa(request: Request) -> ConsultarPlantillaActiva:
    """Build the use case for retrieving the organization's active template."""
    cliente = cliente_datos(request)
    return ConsultarPlantillaActiva(templates=PlantillaRepositorySupabase(cliente))


def caso_listar_plantillas(request: Request) -> ListarPlantillas:
    """Build the use case for listing visible templates."""
    cliente = cliente_datos(request)
    return ListarPlantillas(templates=PlantillaRepositorySupabase(cliente))


def caso_listar_opciones_filtro_plantillas(request: Request) -> ListarOpcionesFiltroPlantillas:
    """Build the use case for listing template versions available as filters."""
    cliente = cliente_datos(request)
    return ListarOpcionesFiltroPlantillas(templates=PlantillaRepositorySupabase(cliente))


def caso_obtener_plantilla(request: Request) -> ObtenerPlantilla:
    """Build the use case for retrieving a template's details."""
    cliente = cliente_datos(request)
    return ObtenerPlantilla(templates=PlantillaRepositorySupabase(cliente))


def caso_crear_plantilla(request: Request) -> CrearPlantilla:
    """Build the use case for creating a template."""
    cliente = cliente_datos(request)
    return CrearPlantilla(
        templates=PlantillaRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_editar_plantilla(request: Request) -> EditarPlantilla:
    """Build the use case for editing a template."""
    cliente = cliente_datos(request)
    return EditarPlantilla(
        templates=PlantillaRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_activar_version_plantilla(request: Request) -> ActivarVersionPlantilla:
    """Build the use case for activating a template version."""
    cliente = cliente_datos(request)
    return ActivarVersionPlantilla(
        templates=PlantillaRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_desactivar_version_plantilla(request: Request) -> DesactivarVersionPlantilla:
    """Build the use case for deactivating a template version."""
    cliente = cliente_datos(request)
    return DesactivarVersionPlantilla(
        templates=PlantillaRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_registrar_analisis(request: Request) -> RegistrarAnalisis:
    """Build the use case that registers and persists an analysis result."""
    cliente = cliente_datos(request)
    return RegistrarAnalisis(
        documents=DocumentoRepositorySupabase(cliente),
        templates=PlantillaRepositorySupabase(cliente),
        configuration=ConfiguracionMotorRepositorySupabase(cliente),
        analysis=AnalisisRepositorySupabase(cliente),
        consulta=ReanalysisRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
        modelos_disponibles=_modelos_permitidos(request),
    )


def caso_abrir_reanalisis(request: Request) -> OpenReanalysis:
    """Build the use case that starts a reanalysis job."""
    cliente = cliente_datos(request)
    return OpenReanalysis(
        documents=DocumentoRepositorySupabase(cliente),
        templates=PlantillaRepositorySupabase(cliente),
        reanalysis=ReanalysisRepositorySupabase(cliente),
        audit=SupabaseAuditRepository(cliente),
    )


def caso_consultar_estado_reanalisis(request: Request) -> QueryReanalysisStatus:
    """Build the use case that checks whether a document can be reanalyzed."""
    cliente = cliente_datos(request)
    return QueryReanalysisStatus(
        templates=PlantillaRepositorySupabase(cliente),
        reanalysis=ReanalysisRepositorySupabase(cliente),
    )


def case_list_risks(request: Request) -> ListRisks:
    return ListRisks(RiskRepositorySupabase(cliente_datos(request)))


def case_get_risk(request: Request) -> GetRisk:
    return GetRisk(RiskRepositorySupabase(cliente_datos(request)))


def case_update_risk(request: Request) -> UpdateRisk:
    return UpdateRisk(RiskRepositorySupabase(cliente_datos(request)))


def case_update_pentest(request: Request) -> UpdatePentest:
    return UpdatePentest(RiskRepositorySupabase(cliente_datos(request)))


def case_record_risk_follow_up(request: Request) -> RecordRiskFollowUp:
    return RecordRiskFollowUp(RiskRepositorySupabase(cliente_datos(request)))


def case_record_pentest_follow_up(request: Request) -> RecordPentestFollowUp:
    config = cast(Config, request.app.state.config)
    return RecordPentestFollowUp(
        RiskRepositorySupabase(cliente_datos(request)), NotificadorCorreoSMTP(config)
    )


def case_list_pentest_follow_ups(request: Request) -> ListPentestFollowUps:
    return ListPentestFollowUps(RiskRepositorySupabase(cliente_datos(request)))


def case_register_risk_response(request: Request) -> RecordRiskResponse:
    return RecordRiskResponse(RiskRepositorySupabase(cliente_datos(request)))


def case_list_risk_responses(request: Request) -> ListRiskResponses:
    return ListRiskResponses(RiskRepositorySupabase(cliente_datos(request)))


def case_list_pentest_responses(request: Request) -> ListPentestResponses:
    return ListPentestResponses(RiskRepositorySupabase(cliente_datos(request)))


def case_register_pentest_response_file(request: Request) -> RecordPentestResponseFile:
    return RecordPentestResponseFile(RiskRepositorySupabase(cliente_datos(request)))


def case_list_pentest_response_files(request: Request) -> ListPentestResponseFiles:
    return ListPentestResponseFiles(RiskRepositorySupabase(cliente_datos(request)))


def case_list_risk_follow_ups(request: Request) -> ListRiskFollowUps:
    return ListRiskFollowUps(RiskRepositorySupabase(cliente_datos(request)))


def case_list_risk_acceptances(request: Request) -> ListRiskAcceptances:
    return ListRiskAcceptances(RiskRepositorySupabase(cliente_datos(request)))


def case_get_risk_summary(request: Request) -> GetRiskSummary:
    return GetRiskSummary(RiskRepositorySupabase(cliente_datos(request)))


def case_generate_risk_report(request: Request) -> GenerateRiskReport:
    return GenerateRiskReport(RiskRepositorySupabase(cliente_datos(request)))


def caso_compare_analyses(request: Request) -> CompareDocumentAnalyses:
    """Build the use case that compares the current and previous analyses."""
    cliente = cliente_datos(request)
    return CompareDocumentAnalyses(reanalysis=ReanalysisRepositorySupabase(cliente))
