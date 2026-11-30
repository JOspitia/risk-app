"""Guards y dependencias de la capa HTTP.

Un guard es la unica forma de que una peticion llegue a un caso de uso sin
identidad. Levanta el error de dominio que corresponde y el manejador global
lo traduce:

- Sin credencial valida -> `NoAutenticadoError` (401).
- Con credencial valida pero sin perfil -> `PerfilInexistenteError` (403).

Los guards **no deciden permisos**: el permiso se comprueba en el caso de uso
(`SKILL.md` 9.1). Aqui solo se comprueba que hay alguien detras de la
peticion.
"""

from __future__ import annotations

from dataclasses import replace
from typing import cast

from fastapi import Request

from app.adapters.correo.smtp import NotificadorCorreoSMTP
from app.adapters.storage.supabase import ArchivoPrivadoSupabase
from app.adapters.supabase.admin import AdministradorUsuariosSupabase
from app.adapters.supabase.auditoria import AuditoriaRepositorySupabase
from app.adapters.supabase.catalogo_roles import CatalogoRolesRepositorySupabase
from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.configuracion_motor import ConfiguracionMotorRepositorySupabase
from app.adapters.supabase.documentos import (
    AnalisisRepositorySupabase,
    BloqueRepositorySupabase,
    DocumentoRepositorySupabase,
    TrabajoDocumentoRepositorySupabase,
)
from app.adapters.supabase.membresias import MembresiaRepositorySupabase
from app.adapters.supabase.perfiles import PerfilRepositorySupabase
from app.adapters.supabase.plantillas import PlantillaRepositorySupabase
from app.adapters.supabase.reanalisis import ReanalisisRepositorySupabase
from app.adapters.supabase.riesgos import RiesgoRepositorySupabase
from app.adapters.supabase.sesiones import SesionRevocadaRepositorySupabase
from app.adapters.supabase.trabajos import TrabajoRepositorySupabase
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.application.use_cases.cambiar_contrasena import (
    ACCION_CAMBIO_CONTRASENA,
    CambiarContrasena,
)
from app.application.use_cases.cerrar_sesion import ACCION_CIERRE_SESION, CerrarSesion
from app.application.use_cases.configuracion_motor import (
    ConsultarCatalogoModelos,
    ConsultarConfiguracionMotor,
    EliminarConfiguracionPersonal,
    GuardarConfiguracionMotor,
)
from app.application.use_cases.consultar_catalogo import ConsultarCatalogo
from app.application.use_cases.crear_usuario import ACCION_USUARIO_CREADO, CrearUsuario
from app.application.use_cases.documentos import (
    ConfirmarArchivoDocumento,
    DescargarArchivoDocumento,
    EliminarDocumento,
    ListarDocumentos,
    ObtenerAnalisisDocumento,
    ObtenerBloquesDocumento,
    ObtenerDetalleDocumento,
    RegistrarAnalisis,
    RegistrarDocumento,
)
from app.application.use_cases.gestionar_roles import (
    ACCION_CREAR_ROL,
    ACCION_ELIMINAR_ROL,
    ACCION_MODIFICAR_ROL,
    ActualizarRol,
    CrearRol,
    EliminarRol,
)
from app.application.use_cases.listar_usuarios import ListarUsuarios
from app.application.use_cases.modificar_usuario import ModificarUsuario
from app.application.use_cases.obtener_miembro import ObtenerMiembro
from app.application.use_cases.obtener_permisos import ConsultarPermisos
from app.application.use_cases.plantillas import (
    ActivarVersionPlantilla,
    ConsultarPlantillaActiva,
    CrearPlantilla,
    DesactivarVersionPlantilla,
    EditarPlantilla,
    ListarOpcionesFiltroPlantillas,
    ListarPlantillas,
    ObtenerPlantilla,
)
from app.application.use_cases.reanalisis import (
    AbrirReanalisis,
    CompararAnalisisDocumento,
    ConsultarEstadoReanalisis,
)
from app.application.use_cases.reenviar_credencial import (
    ACCION_CREDENCIAL_REENVIADA,
    ReenviarCredencial,
)
from app.application.use_cases.riesgos import (
    ActualizarPentest,
    ActualizarRiesgo,
    GenerarInformeRiesgos,
    ListarAceptaciones,
    ListarArchivosRespuestaPentest,
    ListarRespuestasPentest,
    ListarRespuestasRiesgo,
    ListarRiesgos,
    ListarSeguimientos,
    ListarSeguimientosPentest,
    ObtenerResumenRiesgos,
    ObtenerRiesgo,
    RegistrarArchivoRespuestaPentest,
    RegistrarRespuestaRiesgo,
    RegistrarSeguimiento,
    RegistrarSeguimientoPentest,
)
from app.application.use_cases.trabajos import (
    AbrirTrabajo,
    ConsultarTrabajo,
    ListarTrabajos,
    ReportarTrabajo,
)
from app.config import Config
from app.domain.entities.credencial import CredencialSesion
from app.domain.errors import (
    NoAutenticadoError,
    PerfilInexistenteError,
)


def contexto_auditoria(request: Request) -> AuditContext:
    """El contexto que construyo el middleware."""
    return cast(AuditContext, request.state.auditoria)


def credencial_sesion(request: Request) -> CredencialSesion:
    """La credencial verificada de la peticion, o 401."""
    credencial = cast(CredencialSesion | None, getattr(request.state, "credencial", None))
    if credencial is None:
        raise NoAutenticadoError()
    return credencial


def requiere_autenticado(request: Request) -> CredencialSesion:
    """Guard: la peticion tiene que estar identificada."""
    return credencial_sesion(request)


def requiere_perfil(request: Request) -> PerfilDTO:
    """Guard: la peticion tiene que tener perfil.

    Un token valido sin fila en `perfiles` es `403 perfil_inexistente`, no 401
    ni 404 (SP-07 de la HU-01).
    """
    credencial_sesion(request)
    perfil = cast(PerfilDTO | None, getattr(request.state, "perfil", None))
    if perfil is None:
        raise PerfilInexistenteError()
    return perfil


def cliente_datos(request: Request) -> ClienteDatos:
    """El cliente de datos de la peticion, con el JWT del usuario propagado."""
    cliente = cast(ClienteDatos | None, getattr(request.state, "cliente_datos", None))
    if cliente is None:
        raise NoAutenticadoError()
    return cliente


def caso_trabajos(request: Request) -> tuple[AbrirTrabajo, ConsultarTrabajo, ReportarTrabajo]:
    """Compone los casos de uso del ciclo de vida de un trabajo."""
    repositorio = TrabajoRepositorySupabase(cliente_datos(request))
    return AbrirTrabajo(repositorio), ConsultarTrabajo(repositorio), ReportarTrabajo(repositorio)


def caso_listar_trabajos(request: Request) -> ListarTrabajos:
    """Compone el caso de uso de la bandeja de trabajos."""
    return ListarTrabajos(TrabajoRepositorySupabase(cliente_datos(request)))


def caso_cerrar_sesion(request: Request) -> CerrarSesion:
    """El caso de uso de cierre de sesion, con los puertos de esta peticion."""
    cliente = cliente_datos(request)
    return CerrarSesion(
        sesiones=SesionRevocadaRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def contexto_de_cierre(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion del cierre de sesion."""
    return replace(contexto_auditoria(request), accion=ACCION_CIERRE_SESION)


def caso_cambiar_contrasena(request: Request) -> CambiarContrasena:
    """El caso de uso de confirmacion del cambio de credencial."""
    cliente = cliente_datos(request)
    return CambiarContrasena(
        perfiles=PerfilRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def contexto_de_cambio(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion del cambio de credencial."""
    return replace(contexto_auditoria(request), accion=ACCION_CAMBIO_CONTRASENA)


def caso_consultar_catalogo(request: Request) -> ConsultarCatalogo:
    """El caso de uso del catalogo de roles, con los puertos de esta peticion."""
    cliente = cliente_datos(request)
    return ConsultarCatalogo(catalogo=CatalogoRolesRepositorySupabase(cliente))


def caso_crear_rol(request: Request) -> CrearRol:
    """El caso de uso de alta de un rol del catalogo."""
    cliente = cliente_datos(request)
    return CrearRol(
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_actualizar_rol(request: Request) -> ActualizarRol:
    """El caso de uso de modificacion de un rol del catalogo."""
    cliente = cliente_datos(request)
    return ActualizarRol(
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_eliminar_rol(request: Request) -> EliminarRol:
    """El caso de uso de eliminacion de un rol del catalogo."""
    cliente = cliente_datos(request)
    return EliminarRol(
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_consultar_permisos(request: Request) -> ConsultarPermisos:
    """El caso de uso de los permisos efectivos del actor.

    No necesita puertos: los permisos ya estan resueltos en el contexto, que
    es donde se resuelven una vez por peticion.
    """
    return ConsultarPermisos()


def caso_obtener_miembro(request: Request) -> ObtenerMiembro:
    """El caso de uso del perfil de un miembro de la organizacion."""
    cliente = cliente_datos(request)
    return ObtenerMiembro(perfiles=PerfilRepositorySupabase(cliente))


def contexto_de_creacion_rol(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion del alta de un rol."""
    return replace(contexto_auditoria(request), accion=ACCION_CREAR_ROL)


def contexto_de_modificacion_rol(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion de la modificacion de un rol."""
    return replace(contexto_auditoria(request), accion=ACCION_MODIFICAR_ROL)


def contexto_de_eliminacion_rol(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion de la eliminacion de un rol."""
    return replace(contexto_auditoria(request), accion=ACCION_ELIMINAR_ROL)


def _administrador_de_usuarios(request: Request) -> AdministradorUsuariosSupabase:
    """El adaptador de administracion de cuentas.

    Es el **unico** adaptador del backend que lleva la llave de servicio
    (`SKILL.md` 9.2). Lo construye el gestor de dependencias, que es el unico
    lugar que sabe de donde sale la llave.
    """
    config = cast(Config, request.app.state.config)
    cliente = cliente_datos(request)
    return AdministradorUsuariosSupabase(cliente.http, config)


def caso_crear_usuario(request: Request) -> CrearUsuario:
    """El caso de uso del alta de un usuario, con los puertos de esta peticion."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return CrearUsuario(
        perfiles=PerfilRepositorySupabase(cliente),
        membresias=MembresiaRepositorySupabase(cliente),
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        administrador=_administrador_de_usuarios(request),
        notificador=NotificadorCorreoSMTP(config),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_listar_usuarios(request: Request) -> ListarUsuarios:
    """El caso de uso del listado de los miembros de la organizacion."""
    cliente = cliente_datos(request)
    return ListarUsuarios(
        perfiles=PerfilRepositorySupabase(cliente),
        membresias=MembresiaRepositorySupabase(cliente),
    )


def caso_modificar_usuario(request: Request) -> ModificarUsuario:
    """El caso de uso del cambio de rol, organizacion o estado de un usuario."""
    cliente = cliente_datos(request)
    return ModificarUsuario(
        perfiles=PerfilRepositorySupabase(cliente),
        membresias=MembresiaRepositorySupabase(cliente),
        catalogo=CatalogoRolesRepositorySupabase(cliente),
        administrador=_administrador_de_usuarios(request),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_reenviar_credencial(request: Request) -> ReenviarCredencial:
    """El caso de uso del reenvio de la credencial temporal."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return ReenviarCredencial(
        perfiles=PerfilRepositorySupabase(cliente),
        membresias=MembresiaRepositorySupabase(cliente),
        administrador=_administrador_de_usuarios(request),
        notificador=NotificadorCorreoSMTP(config),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def contexto_de_creacion_usuario(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion del alta de un usuario."""
    return replace(contexto_auditoria(request), accion=ACCION_USUARIO_CREADO)


def contexto_de_reenvio_de_credencial(request: Request) -> AuditContext:
    """El contexto de auditoria con la accion del reenvio de la credencial."""
    return replace(contexto_auditoria(request), accion=ACCION_CREDENCIAL_REENVIADA)


def _modelos_permitidos(request: Request) -> tuple[str, ...] | None:
    """El recorte del catalogo de modelos, si la configuracion lo recorta.

    `None` significa "sin recorte": todos los modelos del catalogo. La
    variable de entorno `MODELOS_DISPONIBLES` acota el catalogo en equipos
    restringidos (HU-04, seccion 4).
    """
    config = cast(Config, request.app.state.config)
    return tuple(config.modelos_disponibles) or None


def caso_consultar_configuracion_motor(request: Request) -> ConsultarConfiguracionMotor:
    """El caso de uso de la configuracion efectiva del motor."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return ConsultarConfiguracionMotor(
        configuracion=ConfiguracionMotorRepositorySupabase(cliente),
        modelos_permitidos=_modelos_permitidos(request),
        maximo_temperatura=config.maximo_temperatura,
    )


def caso_guardar_configuracion_motor(request: Request) -> GuardarConfiguracionMotor:
    """El caso de uso del guardado de la configuracion del motor."""
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return GuardarConfiguracionMotor(
        configuracion=ConfiguracionMotorRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
        modelos_permitidos=_modelos_permitidos(request),
        maximo_temperatura=config.maximo_temperatura,
    )


def caso_consultar_catalogo_modelos(request: Request) -> ConsultarCatalogoModelos:
    """El caso de uso del catalogo de modelos del navegador."""
    return ConsultarCatalogoModelos(modelos_permitidos=_modelos_permitidos(request))


def caso_eliminar_configuracion_personal(request: Request) -> EliminarConfiguracionPersonal:
    """El caso de uso del borrado de la configuracion personal."""
    cliente = cliente_datos(request)
    return EliminarConfiguracionPersonal(
        configuracion=ConfiguracionMotorRepositorySupabase(cliente),
        modelos_permitidos=_modelos_permitidos(request),
    )


def _archivo_privado(request: Request) -> ArchivoPrivadoSupabase:
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    if cliente.token is None:
        raise NoAutenticadoError()
    return ArchivoPrivadoSupabase(
        supabase_url=config.supabase_url,
        anon_key=config.supabase_anon_key,
        token=cliente.token,
        url_public=config.url_public,
    )


def caso_listar_documentos(request: Request) -> ListarDocumentos:
    cliente = cliente_datos(request)
    return ListarDocumentos(
        documentos=DocumentoRepositorySupabase(cliente),
        trabajos=TrabajoDocumentoRepositorySupabase(cliente),
    )


def caso_obtener_documento(request: Request) -> ObtenerDetalleDocumento:
    cliente = cliente_datos(request)
    return ObtenerDetalleDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        trabajos=TrabajoDocumentoRepositorySupabase(cliente),
    )


def caso_obtener_analisis(request: Request) -> ObtenerAnalisisDocumento:
    cliente = cliente_datos(request)
    return ObtenerAnalisisDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        analisis=AnalisisRepositorySupabase(cliente),
    )


def caso_obtener_bloques(request: Request) -> ObtenerBloquesDocumento:
    cliente = cliente_datos(request)
    return ObtenerBloquesDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        bloques=BloqueRepositorySupabase(cliente),
    )


def caso_registrar_documento(request: Request) -> RegistrarDocumento:
    cliente = cliente_datos(request)
    config = cast(Config, request.app.state.config)
    return RegistrarDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
        maximo_bytes=min(config.max_upload_mb, 50) * 1024 * 1024,
    )


def caso_confirmar_archivo(request: Request) -> ConfirmarArchivoDocumento:
    cliente = cliente_datos(request)
    return ConfirmarArchivoDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        archivos=_archivo_privado(request),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_descargar_archivo(request: Request) -> DescargarArchivoDocumento:
    cliente = cliente_datos(request)
    return DescargarArchivoDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        archivos=_archivo_privado(request),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_eliminar_documento(request: Request) -> EliminarDocumento:
    cliente = cliente_datos(request)
    return EliminarDocumento(
        documentos=DocumentoRepositorySupabase(cliente),
        archivos=_archivo_privado(request),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_consultar_plantilla_activa(request: Request) -> ConsultarPlantillaActiva:
    """El caso de uso de la plantilla activa de la organizacion."""
    cliente = cliente_datos(request)
    return ConsultarPlantillaActiva(plantillas=PlantillaRepositorySupabase(cliente))


def caso_listar_plantillas(request: Request) -> ListarPlantillas:
    """El caso de uso del listado de plantillas visibles."""
    cliente = cliente_datos(request)
    return ListarPlantillas(plantillas=PlantillaRepositorySupabase(cliente))


def caso_listar_opciones_filtro_plantillas(request: Request) -> ListarOpcionesFiltroPlantillas:
    """El caso de uso de versiones disponibles para filtrar documentos."""
    cliente = cliente_datos(request)
    return ListarOpcionesFiltroPlantillas(plantillas=PlantillaRepositorySupabase(cliente))


def caso_obtener_plantilla(request: Request) -> ObtenerPlantilla:
    """El caso de uso del detalle de una plantilla."""
    cliente = cliente_datos(request)
    return ObtenerPlantilla(plantillas=PlantillaRepositorySupabase(cliente))


def caso_crear_plantilla(request: Request) -> CrearPlantilla:
    """El caso de uso del alta de una plantilla."""
    cliente = cliente_datos(request)
    return CrearPlantilla(
        plantillas=PlantillaRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_editar_plantilla(request: Request) -> EditarPlantilla:
    """El caso de uso de la edicion de una plantilla."""
    cliente = cliente_datos(request)
    return EditarPlantilla(
        plantillas=PlantillaRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_activar_version_plantilla(request: Request) -> ActivarVersionPlantilla:
    """El caso de uso de la activacion de una version."""
    cliente = cliente_datos(request)
    return ActivarVersionPlantilla(
        plantillas=PlantillaRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_desactivar_version_plantilla(request: Request) -> DesactivarVersionPlantilla:
    """El caso de uso de la desactivacion de una version."""
    cliente = cliente_datos(request)
    return DesactivarVersionPlantilla(
        plantillas=PlantillaRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_registrar_analisis(request: Request) -> RegistrarAnalisis:
    """El caso de uso que registra y persiste el resultado del analisis."""
    cliente = cliente_datos(request)
    return RegistrarAnalisis(
        documentos=DocumentoRepositorySupabase(cliente),
        plantillas=PlantillaRepositorySupabase(cliente),
        configuracion=ConfiguracionMotorRepositorySupabase(cliente),
        analisis=AnalisisRepositorySupabase(cliente),
        consulta=ReanalisisRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
        modelos_disponibles=_modelos_permitidos(request),
    )


def caso_abrir_reanalisis(request: Request) -> AbrirReanalisis:
    """El caso de uso que abre el trabajo de reanálisis."""
    cliente = cliente_datos(request)
    return AbrirReanalisis(
        documentos=DocumentoRepositorySupabase(cliente),
        plantillas=PlantillaRepositorySupabase(cliente),
        reanalisis=ReanalisisRepositorySupabase(cliente),
        auditoria=AuditoriaRepositorySupabase(cliente),
    )


def caso_consultar_estado_reanalisis(request: Request) -> ConsultarEstadoReanalisis:
    """El caso de uso que consulta si el documento se puede reanalizar."""
    cliente = cliente_datos(request)
    return ConsultarEstadoReanalisis(
        plantillas=PlantillaRepositorySupabase(cliente),
        reanalisis=ReanalisisRepositorySupabase(cliente),
    )


def caso_listar_riesgos(request: Request) -> ListarRiesgos:
    return ListarRiesgos(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_obtener_riesgo(request: Request) -> ObtenerRiesgo:
    return ObtenerRiesgo(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_actualizar_riesgo(request: Request) -> ActualizarRiesgo:
    return ActualizarRiesgo(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_actualizar_pentest(request: Request) -> ActualizarPentest:
    return ActualizarPentest(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_registrar_seguimiento_riesgo(request: Request) -> RegistrarSeguimiento:
    return RegistrarSeguimiento(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_registrar_seguimiento_pentest(request: Request) -> RegistrarSeguimientoPentest:
    config = cast(Config, request.app.state.config)
    return RegistrarSeguimientoPentest(
        RiesgoRepositorySupabase(cliente_datos(request)), NotificadorCorreoSMTP(config)
    )


def caso_listar_seguimientos_pentest(request: Request) -> ListarSeguimientosPentest:
    return ListarSeguimientosPentest(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_registrar_respuesta_riesgo(request: Request) -> RegistrarRespuestaRiesgo:
    return RegistrarRespuestaRiesgo(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_listar_respuestas_riesgo(request: Request) -> ListarRespuestasRiesgo:
    return ListarRespuestasRiesgo(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_listar_respuestas_pentest(request: Request) -> ListarRespuestasPentest:
    return ListarRespuestasPentest(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_registrar_archivo_respuesta_pentest(request: Request) -> RegistrarArchivoRespuestaPentest:
    return RegistrarArchivoRespuestaPentest(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_listar_archivos_respuesta_pentest(request: Request) -> ListarArchivosRespuestaPentest:
    return ListarArchivosRespuestaPentest(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_listar_seguimientos_riesgo(request: Request) -> ListarSeguimientos:
    return ListarSeguimientos(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_listar_aceptaciones_riesgo(request: Request) -> ListarAceptaciones:
    return ListarAceptaciones(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_resumen_riesgos(request: Request) -> ObtenerResumenRiesgos:
    return ObtenerResumenRiesgos(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_generar_informe_riesgos(request: Request) -> GenerarInformeRiesgos:
    return GenerarInformeRiesgos(RiesgoRepositorySupabase(cliente_datos(request)))


def caso_comparar_analisis(request: Request) -> CompararAnalisisDocumento:
    """El caso de uso que compara el analisis vigente con el anterior."""
    cliente = cliente_datos(request)
    return CompararAnalisisDocumento(reanalisis=ReanalisisRepositorySupabase(cliente))
