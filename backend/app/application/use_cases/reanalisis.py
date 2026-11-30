"""Casos de uso del reanálisis con la plantilla vigente (HU-10, T2).

El reanálisis es un **analisis nuevo** con la plantilla vigente: el
anterior se conserva (CA-02) y el documento sigue siendo el mismo (CA-14).
Aqui viven tres decisiones distintas:

1. `AbrirReanalisis`: pedir el reanálisis. Comprueba el permiso, el
   documento, el archivo, el estado, la plantilla vigente y que la
   plantilla **cambio**; despues abre el trabajo.
2. `ConsultarEstadoReanalisis`: saber si el reanálisis se puede pedir, y
   por que no. Es la lectura que la UI usa para **ofrecer** la accion
   (CA-04), sin depender de la consulta de resultados.
3. `CompararAnalisisDocumento`: la comparacion por riesgo entre el analisis
   vigente y el anterior (CA-12).

**El permiso se comprueba en el caso de uso** (CA-09, ADR-30), no solo en
el router: el permiso primero, la fila despues. Un usuario sin
`documentos.analizar` recibe 403 sin que se consulte nada.

**Las comprobaciones estan duplicadas a proposito.** La funcion de Postgres
`abrir_reanalisis` (migracion 027) vuelve a comprobar todo dentro de la
transaccion, porque entre la lectura y la apertura el documento pudo
cambiar. El caso de uso da el error honesto; la funcion da la garantia.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.application.audit.contexto import AuditContext
from app.application.dto.reanalisis import (
    ComparacionAnalisisDTO,
    EstadoReanalisisDTO,
    ReanalisisDTO,
    comparacion_a_dto,
)
from app.application.use_cases.plantillas import elegir_plantilla_activa
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.errors import (
    ConflictoError,
    DocumentoEnProcesoError,
    DocumentoNoArchivadoError,
    NoAutenticadoError,
    NoEncontradoError,
    PlantillaActivaInexistenteError,
    PlantillaSinCambioError,
)
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.documentos import DocumentoRepository
from app.domain.ports.plantillas import PlantillaRepository
from app.domain.ports.reanalisis import (
    AnalisisVigente,
    ReanalisisRepository,
)
from app.domain.services.comparacion_analisis import AnalisisComparable, comparar_analisis

# El permiso para analizar. Vive aqui, y no se importa de otro modulo: cada
# caso de uso declara el permiso que exige, y asi se ve en la misma linea.
PERMISO_ANALIZAR = "documentos.analizar"

# Los estados en los que un documento se puede reanalizar. `error` tambien
# se acepta: un reanálisis que fallo a mitad deja el documento en `error` y
# se puede reintentar (SP-08).
ESTADOS_REANALIZABLES = ("completado", "error")


@dataclass(frozen=True)
class AbrirReanalisis:
    """Pide el reanálisis de un documento archivado.

    El orden de las comprobaciones es el de ADR-30 y el de la HU:

    1. el permiso (`documentos.analizar`), antes de leer nada,
    2. el documento, que tiene que ser del actor (SP-10),
    3. el archivo: sin el, no hay reanálisis (SP-01),
    4. el estado: no se reananaliza lo que se esta analizando (SP-03),
    5. la plantilla vigente: sin ella no hay contra que reanalizar (SP-07),
    6. el analisis anterior: sin el no hay nada que reanalizar,
    7. que la plantilla **cambio**: si no, no hay nada que actualizar (SP-02).
    """

    documentos: DocumentoRepository
    plantillas: PlantillaRepository
    reanalisis: ReanalisisRepository
    auditoria: AuditoriaRepository

    async def ejecutar(self, documento_id: UUID, ctx: AuditContext) -> ReanalisisDTO:
        """Abre el trabajo de reanálisis y devuelve su identificador."""
        ctx.exige(PERMISO_ANALIZAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        organizacion_id = _requerir_uuid(ctx.organizacion_id)

        documento = await self.documentos.obtener(usuario_id, documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")
        if documento.ruta_archivo is None:
            raise DocumentoNoArchivadoError()

        # El estado del documento no vive en la entidad del documento: lo
        # lee el puerto de reanálisis.
        estado = await self.reanalisis.documento(usuario_id, documento_id)
        if estado is None:
            raise NoEncontradoError("The document does not exist")
        if estado.estado not in ESTADOS_REANALIZABLES:
            raise DocumentoEnProcesoError()

        # La plantilla vigente es la del reanálisis, no la del analisis
        # original (CA-10).
        plantilla = elegir_plantilla_activa(
            await self.plantillas.listar_activas(),
            organizacion_id,
        )
        if plantilla is None:
            raise PlantillaActivaInexistenteError()

        analisis = await self.reanalisis.analisis_vigente(documento_id)
        if analisis is None:
            raise ConflictoError("The document has no previous analysis to re-analyze")
        if (
            analisis.plantilla_id == plantilla.id
            and analisis.plantilla_version == plantilla.version
        ):
            raise PlantillaSinCambioError()

        trabajo = await self.reanalisis.abrir_trabajo(
            documento_id,
            plantilla.id,
            plantilla.version,
        )

        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.reanalizado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ReanalisisDTO(
            trabajo_id=trabajo.id,
            documento_id=documento_id,
            plantilla_id=plantilla.id,
            plantilla_version=plantilla.version,
        )


@dataclass(frozen=True)
class ConsultarEstadoReanalisis:
    """Si el documento se puede reanalizar, y por que no (CA-04).

    Es la lectura que la UI consulta para **ofrecer** la accion. Exige el
    mismo permiso que el alta (`documentos.analizar`): el estado es la
    puerta de la accion de reanálisis, asi que sin permiso no tiene que
    responder ni el estado (ADR-30).

    Lo que no hace es lanzar el 409 del alta: aqui el problema es un
    `motivo`, no un error.

    El documento tiene que ser del actor: si no, 404 (SP-10).
    """

    plantillas: PlantillaRepository
    reanalisis: ReanalisisRepository

    async def ejecutar(self, documento_id: UUID, ctx: AuditContext) -> EstadoReanalisisDTO:
        """El estado del reanálisis del documento."""
        ctx.exige(PERMISO_ANALIZAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        organizacion_id = _requerir_uuid(ctx.organizacion_id)

        documento = await self.reanalisis.documento(usuario_id, documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")

        plantilla = elegir_plantilla_activa(
            await self.plantillas.listar_activas(),
            organizacion_id,
        )
        analisis = await self.reanalisis.analisis_vigente(documento_id)

        # El orden es el mismo del alta: el primero que falla es el motivo.
        motivo: str | None = None
        if documento.ruta_archivo is None:
            motivo = "documento_no_archivado"
        elif documento.estado not in ESTADOS_REANALIZABLES:
            motivo = "documento_en_proceso"
        elif plantilla is None:
            motivo = "sin_plantilla_activa"
        elif analisis is None:
            motivo = "documento_sin_analisis"
        elif (
            analisis.plantilla_id == plantilla.id
            and analisis.plantilla_version == plantilla.version
        ):
            motivo = "plantilla_sin_cambio"

        return EstadoReanalisisDTO(
            documento_id=documento_id,
            se_puede_reanalizar=motivo is None,
            motivo=motivo,
            plantilla_id_activa=plantilla.id if plantilla is not None else None,
            plantilla_version_activa=plantilla.version if plantilla is not None else None,
            plantilla_id_analisis=analisis.plantilla_id if analisis is not None else None,
            plantilla_version_analisis=(
                analisis.plantilla_version if analisis is not None else None
            ),
        )


@dataclass(frozen=True)
class CompararAnalisisDocumento:
    """La comparacion por riesgo del documento (CA-12).

    Exige el mismo permiso que el alta (`documentos.analizar`): la
    comparacion es parte del reanálisis, y lo que muestra es el analisis
    del documento (ADR-30).

    Devuelve `None` cuando el documento no tiene analisis anterior con el
    cual comparar: no hay nada que comparar, y eso no es un error.

    El documento tiene que ser del actor: si no, 404 (SP-10).
    """

    reanalisis: ReanalisisRepository

    async def ejecutar(
        self, documento_id: UUID, ctx: AuditContext
    ) -> ComparacionAnalisisDTO | None:
        """La comparacion entre el analisis vigente y el anterior."""
        ctx.exige(PERMISO_ANALIZAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)

        documento = await self.reanalisis.documento(usuario_id, documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")

        vigente = await self.reanalisis.analisis_vigente(documento_id)
        if vigente is None:
            return None
        anterior = await self.reanalisis.analisis_anterior(documento_id)
        if anterior is None:
            return None

        return comparacion_a_dto(
            comparar_analisis(_comparable(anterior), _comparable(vigente)),
        )


def _comparable(analisis: AnalisisVigente) -> AnalisisComparable:
    """El analisis del puerto, al formato que la comparacion entiende."""
    return AnalisisComparable(
        documento_id=analisis.documento_id,
        plantilla_id=analisis.plantilla_id,
        plantilla_version=analisis.plantilla_version,
        riesgos=analisis.riesgos,
    )


def _requerir_uuid(valor: UUID | None) -> UUID:
    if valor is None:
        raise NoAutenticadoError()
    return valor
