"""Casos de uso para registrar, archivar y descargar documentos privados."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from app.application.audit.contexto import AuditContext
from app.application.dto.reanalisis import ComparacionAnalisisDTO, comparacion_a_dto
from app.application.use_cases.configuracion_motor import OVERLAP_POR_DEFECTO
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.documento import Documento
from app.domain.entities.modelo_motor import (
    MODELO_POR_DEFECTO,
    ModeloMotor,
    modelos_del_catalogo,
)
from app.domain.errors import (
    BloquesAnalisisInvalidosError,
    ConfiguracionInvalidaError,
    ConflictoError,
    DocumentoDuplicadoError,
    ErrorDominio,
    ErrorInesperado,
    NoAutenticadoError,
    NoEncontradoError,
    PlantillaNoActivaError,
    ProhibidoError,
    ServicioNoDisponibleError,
    TamanoArchivoExcedidoError,
    TipoArchivoNoAdmitidoError,
    ValidacionError,
)
from app.domain.ports.auditoria import AuditoriaRepository
from app.domain.ports.configuracion_motor import ConfiguracionMotorRepository
from app.domain.ports.documentos import (
    AnalisisAPersistir,
    AnalisisRepository,
    ArchivoPrivado,
    BloqueRepository,
    CriterioListado,
    DocumentoRepository,
    TrabajoDocumentoRepository,
)
from app.domain.ports.plantillas import PlantillaExtraccion, PlantillaRepository
from app.domain.ports.reanalisis import AnalisisConsulta, AnalisisVigente
from app.domain.services.comparacion_analisis import AnalisisComparable, comparar_analisis
from app.domain.services.configuracion_motor import (
    TOKENS_POR_PAGINA,
    TOKENS_RESERVADOS,
    calcular_paginas_por_bloque,
)
from app.domain.services.validacion_analisis import validar_resultado_analisis

PERMISO_ANALIZAR = "documentos.analizar"
PERMISO_DESCARGAR = "archivos.descargar"
PERMISO_VER = "documentos.ver"
PERMISO_VER_TODOS = "analisis.ver_todos"
PERMISO_BORRAR = "documentos.borrar"
PERMISO_ADMINISTRAR_USUARIOS = "usuarios.gestionar"
URL_DESCARGA_TTL = 3600
REINTENTOS_BORRADO = 3
TAMANO_PAGINA_POR_DEFECTO = 20
TAMANO_PAGINA_MAXIMO = 100
MAXIMO_BLOQUES_POR_CONSULTA = 100


@dataclass(frozen=True)
class RegistroDocumentoCommand:
    nombre_archivo: str
    hash_sha256: str
    total_paginas: int
    tamano_bytes: int
    tipo_mime: str
    servicio: str
    version_servicio: str
    nombre_evaluacion: str
    owner_defecto_nombre: str
    owner_defecto_email: str
    fecha_reporte: str | None = None
    fecha_vencimiento: str | None = None
    pentest_origen_id: UUID | None = None


@dataclass(frozen=True)
class DocumentoRegistradoDTO:
    documento_id: UUID
    ruta: str


@dataclass(frozen=True)
class ArchivoConfirmadoDTO:
    documento_id: UUID
    ruta: str
    tamano_bytes: int
    tipo_mime: str


@dataclass(frozen=True)
class DescargaDocumentoDTO:
    url_firmada: str
    caduca_en: int


@dataclass(frozen=True)
class RegistrarDocumento:
    documentos: DocumentoRepository
    auditoria: AuditoriaRepository
    maximo_bytes: int

    async def ejecutar(
        self,
        cmd: RegistroDocumentoCommand,
        ctx: AuditContext,
    ) -> DocumentoRegistradoDTO:
        ctx.exige(PERMISO_ANALIZAR)
        if cmd.tamano_bytes > self.maximo_bytes:
            raise TamanoArchivoExcedidoError(
                f"The file exceeds the {self.maximo_bytes // (1024 * 1024)} MB limit",
            )
        if cmd.tamano_bytes <= 0:
            raise ValidacionError("File size must be greater than zero")
        if cmd.tipo_mime != "application/pdf":
            raise TipoArchivoNoAdmitidoError()
        if re.fullmatch(r"[0-9a-fA-F]{64}", cmd.hash_sha256) is None:
            raise ValidacionError("The SHA-256 hash must contain 64 hexadecimal characters")
        if cmd.total_paginas < 1:
            raise ValidacionError("The PDF must contain at least one page")
        campos = {
            "Service": cmd.servicio,
            "Service version": cmd.version_servicio,
            "Report name": cmd.nombre_evaluacion,
            "Owner name": cmd.owner_defecto_nombre,
            "Owner email": cmd.owner_defecto_email,
        }
        for etiqueta, valor in campos.items():
            if not valor.strip():
                raise ValidacionError(f"{etiqueta} is required")
            if len(valor.strip()) > 255:
                raise ValidacionError(f"{etiqueta} cannot exceed 255 characters")
        if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", cmd.owner_defecto_email.strip()) is None:
            raise ValidacionError("Owner email must be a valid email address")
        for etiqueta, fecha_texto in (
            ("Report date", cmd.fecha_reporte),
            ("Expiration date", cmd.fecha_vencimiento),
        ):
            if fecha_texto is not None:
                try:
                    date.fromisoformat(fecha_texto)
                except ValueError as error:
                    raise ValidacionError(f"{etiqueta} must use YYYY-MM-DD format") from error
        usuario_id = _requerir_uuid(ctx.usuario_id)
        organizacion_id = _requerir_uuid(ctx.organizacion_id)
        existente = await self.documentos.buscar_duplicado(usuario_id, cmd.hash_sha256.lower())
        if existente is not None:
            raise DocumentoDuplicadoError(str(existente))

        documento_id = uuid4()
        nombre = _sanear_nombre(cmd.nombre_archivo)
        documento = Documento(
            id=documento_id,
            usuario_id=usuario_id,
            organizacion_id=organizacion_id,
            nombre_archivo=nombre,
            hash_sha256=cmd.hash_sha256.lower(),
            total_paginas=cmd.total_paginas,
            tamano_bytes=cmd.tamano_bytes,
            servicio=cmd.servicio.strip(),
            version_servicio=cmd.version_servicio.strip(),
            nombre_evaluacion=cmd.nombre_evaluacion.strip(),
            owner_defecto_nombre=cmd.owner_defecto_nombre.strip(),
            owner_defecto_email=cmd.owner_defecto_email.strip().lower(),
            fecha_reporte=(date.fromisoformat(cmd.fecha_reporte) if cmd.fecha_reporte else None),
            fecha_vencimiento=(
                date.fromisoformat(cmd.fecha_vencimiento) if cmd.fecha_vencimiento else None
            ),
            pentest_origen_id=cmd.pentest_origen_id,
        )
        try:
            await self.documentos.crear(documento)
        except ConflictoError as error:
            # El indice unico es la ultima defensa ante dos registros concurrentes.
            existente = await self.documentos.buscar_duplicado(usuario_id, documento.hash_sha256)
            if existente is None:
                raise error
            raise DocumentoDuplicadoError(str(existente)) from error

        ruta = f"{documento.organizacion_id}/{documento.usuario_id}/{documento.id}.pdf"
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.registrado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DocumentoRegistradoDTO(documento_id, ruta)


@dataclass(frozen=True)
class ConfirmarArchivoDocumento:
    documentos: DocumentoRepository
    archivos: ArchivoPrivado
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ctx: AuditContext,
    ) -> ArchivoConfirmadoDTO:
        ctx.exige(PERMISO_ANALIZAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        documento = await self.documentos.obtener(usuario_id, documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")
        if documento.ruta_archivo is not None:
            # Ya esta archivado: se devuelve el estado actual, sin escribir de
            # nuevo y sin repetir el evento de auditoria (CA-10: el reintento
            # no duplica nada).
            return ArchivoConfirmadoDTO(
                documento_id,
                documento.ruta_archivo,
                documento.tamano_bytes,
                documento.tipo_mime,
            )
        ruta = _ruta(documento)
        tamano_real, tipo_real = await self.archivos.metadatos(ruta)
        if tamano_real != documento.tamano_bytes:
            raise ConflictoError("The file size does not match the record")
        if tipo_real != "application/pdf":
            raise ConflictoError("The file MIME type is not application/pdf")

        await self.documentos.confirmar_archivo(
            usuario_id,
            documento_id,
            ruta,
            tamano_real,
            tipo_real,
        )

        # La escritura se comprueba: un `PATCH` que no toca ninguna fila
        # responde 204 igual que uno que las toca, y el documento podria
        # haberse borrado mientras tanto. Sin esta comprobacion, el caso de
        # uso reportaria un archivado que no ocurrio.
        confirmado = await self.documentos.obtener(usuario_id, documento_id)
        if confirmado is None:
            raise NoEncontradoError("The document no longer exists")
        if confirmado.ruta_archivo != ruta:
            raise ConflictoError("The file could not be archived")

        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.archivado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return ArchivoConfirmadoDTO(documento_id, ruta, tamano_real, tipo_real)


@dataclass(frozen=True)
class DescargarArchivoDocumento:
    documentos: DocumentoRepository
    archivos: ArchivoPrivado
    auditoria: AuditoriaRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ctx: AuditContext,
    ) -> DescargaDocumentoDTO:
        ctx.exige(PERMISO_DESCARGAR)
        documento = await self.documentos.obtener(
            _requerir_uuid(ctx.usuario_id),
            documento_id,
        )
        if documento is None or documento.ruta_archivo is None:
            raise NoEncontradoError("This document has no archived file")
        url = await self.archivos.url_descarga(documento.ruta_archivo, URL_DESCARGA_TTL)
        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.descargado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento_id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return DescargaDocumentoDTO(url, URL_DESCARGA_TTL)


@dataclass(frozen=True)
class EliminarDocumento:
    """Elimina el archivo y, despues, los datos dependientes del documento."""

    documentos: DocumentoRepository
    archivos: ArchivoPrivado
    auditoria: AuditoriaRepository

    async def ejecutar(self, documento_id: UUID, ctx: AuditContext) -> None:
        ctx.exige(PERMISO_BORRAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        documento = await self.documentos.obtener_visible(documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")

        # El permiso `documentos.borrar` tambien se concede al analista, pero
        # solo el dueno puede borrar con ese rol. `usuarios.gestionar` identifica
        # al administrador y no se infiere del permiso de borrado.
        if documento.usuario_id != usuario_id and not ctx.permisos.permite(
            PERMISO_ADMINISTRAR_USUARIOS
        ):
            raise ProhibidoError("Only the owner or an administrator can delete this document")

        if documento.ruta_archivo is not None:
            try:
                await _eliminar_archivo_verificado(self.archivos, documento.ruta_archivo)
            except ErrorDominio as error:
                await self._registrar_fallo(ctx, documento_id, error.mensaje)
                raise ErrorInesperado(
                    "Could not delete the document and its file",
                    detalle=error.mensaje,
                ) from error

        try:
            await self.documentos.eliminar(documento_id, ctx.ip, ctx.user_agent)
        except ErrorDominio as error:
            await self._registrar_fallo(
                ctx,
                documento_id,
                getattr(error, "detalle", None) or error.mensaje,
            )
            raise

    async def _registrar_fallo(
        self,
        ctx: AuditContext,
        documento_id: UUID,
        motivo: str,
    ) -> None:
        """Registra el intento fallido sin guardar la ruta privada del archivo."""
        try:
            await self.auditoria.registrar(
                EventoAuditoria(
                    actor=ctx.nombre or str(ctx.usuario_id),
                    accion="documento.eliminacion_fallida",
                    entidad="documento",
                    usuario_id=ctx.usuario_id,
                    organizacion_id=ctx.organizacion_id,
                    entidad_id=documento_id,
                    detalles={"motivo": motivo},
                    ip=ctx.ip,
                    user_agent=ctx.user_agent,
                ),
            )
        except Exception:
            # El fallo primario no se debe ocultar si tambien falla la bitacora.
            return


async def _eliminar_archivo_verificado(archivos: ArchivoPrivado, ruta: str) -> None:
    """Reintenta fallos transitorios y confirma que Storage ya no tiene el objeto."""
    for intento in range(REINTENTOS_BORRADO):
        try:
            await archivos.eliminar(ruta)
            break
        except NoEncontradoError:
            return
        except ServicioNoDisponibleError as error:
            if intento == REINTENTOS_BORRADO - 1:
                raise ErrorInesperado(
                    "Could not delete the file from storage",
                    detalle=error.mensaje,
                ) from error
        except ErrorDominio as error:
            raise ErrorInesperado(
                "Could not delete the file from storage",
                detalle=error.mensaje,
            ) from error
    try:
        await archivos.metadatos(ruta)
    except NoEncontradoError:
        return
    except ErrorDominio as error:
        raise ErrorInesperado(
            "Could not verify file deletion",
            detalle=error.mensaje,
        ) from error
    raise ErrorInesperado("Storage reports that the file still exists")


@dataclass(frozen=True)
class RegistrarAnalisisCommand:
    """El resultado del navegador, en la forma que se persiste.

    `bloques` es la lista de bloques con su `indice`, su rango de paginas,
    su `resumen` y sus `datos_estructurados` (los riesgos del bloque). El
    mapeo de nombres lo hace el adaptador de entrada: es la unica capa que
    conoce la forma del JSON del navegador.
    """

    documento_id: UUID
    plantilla_id: UUID
    plantilla_version: int
    resumen_ejecutivo: str
    riesgos: list[dict[str, Any]]
    bloques: list[dict[str, Any]]


@dataclass(frozen=True)
class AnalisisRegistradoDTO:
    """Lo que se responde tras persistir el analisis.

    `comparacion` es la comparacion con el analisis anterior (CA-07): es
    `None` cuando el documento no tenia analisis previo, porque entonces no
    hay contra que comparar. Es **informativa**: no bloquea ni revierte.
    """

    documento_id: UUID
    resumen_ejecutivo: str
    total_bloques: int
    comparacion: ComparacionAnalisisDTO | None = None


@dataclass(frozen=True)
class RegistrarAnalisis:
    """Registra el resultado del analisis y lo persiste.

    **El cliente no es una frontera de confianza** (CA-05): aqui se revalida
    todo lo que el navegador ya valido, y si algo no cumple, se rechaza el
    conjunto entero y **no** se persiste nada (CA-04).

    El orden es fijo:

    1. el permiso (`documentos.analizar`), antes de leer nada (ADR-30),
    2. el documento, que tiene que ser del actor,
    3. la plantilla elegida: tiene que ser visible para la organizacion
       (o del sistema) y el resultado debe cumplir su esquema,
    4. la configuracion efectiva, que dice cuantos bloques se esperan y con
       que solapamiento (ADR-08),
    5. la validacion completa,
    6. la persistencia, en una sola transaccion (CA-08).
    """

    documentos: DocumentoRepository
    plantillas: PlantillaRepository
    configuracion: ConfiguracionMotorRepository
    analisis: AnalisisRepository
    consulta: AnalisisConsulta
    auditoria: AuditoriaRepository
    modelos_disponibles: tuple[str, ...] | None = None

    async def ejecutar(
        self,
        cmd: RegistrarAnalisisCommand,
        ctx: AuditContext,
    ) -> AnalisisRegistradoDTO:
        ctx.exige(PERMISO_ANALIZAR)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        organizacion_id = _requerir_uuid(ctx.organizacion_id)

        documento = await self.documentos.obtener(usuario_id, cmd.documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")
        if documento.total_paginas < 1:
            raise BloquesAnalisisInvalidosError("$document: the document has no pages to analyze")

        # Solo se admite una version activa y visible. Las plantillas propias
        # tienen prioridad; la del sistema se ofrece unicamente si la
        # organizacion no tiene plantillas propias.
        visibles = await self.plantillas.listar_visibles()
        propias = [fila for fila in visibles if fila.organizacion_id == organizacion_id]
        candidatas = propias or [fila for fila in visibles if fila.organizacion_id is None]
        plantilla = next(
            (
                fila
                for fila in candidatas
                if fila.id == cmd.plantilla_id and fila.version == cmd.plantilla_version
            ),
            None,
        )
        if plantilla is None or not plantilla.activa:
            raise PlantillaNoActivaError(
                "The selected template does not exist, is inactive, or is not visible"
            )

        # El troceado y el modelo salen de la configuracion efectiva.
        paginas_por_bloque, solapamiento, modelo = await self._configuracion(
            usuario_id,
            organizacion_id,
        )

        # Se revalida TODO antes de persistir (CA-04, CA-05, SP-06 a SP-13).
        validar_resultado_analisis(
            esquema_plantilla=plantilla.esquema,
            total_paginas=documento.total_paginas,
            paginas_por_bloque=paginas_por_bloque,
            solapamiento=solapamiento,
            bloques=cmd.bloques,
            riesgos=cmd.riesgos,
        )

        # Una sola transaccion: documento, bloques, analisis e historial
        # (CA-08). El documento pasa a `completado` dentro de ella, asi que
        # solo queda completado si el analisis se persistio bien.
        #
        # El analisis vigente de antes se lee **antes** de guardar: despues
        # ya no existira, y es el "anterior" de la comparacion (CA-07).
        anterior = await self.consulta.analisis_vigente(documento.id)

        await self.analisis.guardar(
            AnalisisAPersistir(
                documento_id=documento.id,
                plantilla_id=plantilla.id,
                plantilla_version=plantilla.version,
                modelo=modelo,
                total_bloques=len(cmd.bloques),
                resumen_ejecutivo=cmd.resumen_ejecutivo,
                riesgos=cmd.riesgos,
                resumenes=_resumenes(cmd.bloques),
                bloques=cmd.bloques,
            )
        )

        comparacion = _comparacion(anterior, documento.id, plantilla, cmd.riesgos)

        await self.auditoria.registrar(
            EventoAuditoria(
                actor=ctx.nombre or str(ctx.usuario_id),
                accion="documento.analizado",
                entidad="documento",
                usuario_id=ctx.usuario_id,
                organizacion_id=ctx.organizacion_id,
                entidad_id=documento.id,
                ip=ctx.ip,
                user_agent=ctx.user_agent,
            ),
        )
        return AnalisisRegistradoDTO(
            documento_id=documento.id,
            resumen_ejecutivo=cmd.resumen_ejecutivo,
            total_bloques=len(cmd.bloques),
            comparacion=comparacion,
        )

    async def _configuracion(
        self,
        usuario_id: UUID,
        organizacion_id: UUID,
    ) -> tuple[int, int, str]:
        """El troceado y el modelo de la configuracion efectiva.

        La precedencia es la de HU-04: `usuario > organizacion > default`.
        Se replica aqui, en vez de llamar al caso de uso de la configuracion,
        porque ese caso exige el permiso `configuracion.ver` y registrar un
        analisis no lo necesita: el que analiza no tiene por que poder
        cambiar la configuracion del motor.
        """
        fila = await self.configuracion.obtener_por_usuario(usuario_id)
        if fila is None:
            fila = await self.configuracion.obtener_por_organizacion(organizacion_id)
        if fila is not None:
            return fila.tamano_chunk_paginas, fila.overlap_paginas, fila.modelo

        modelo = self._modelo_por_defecto()
        return (
            calcular_paginas_por_bloque(
                modelo.ventana_contexto,
                TOKENS_RESERVADOS,
                TOKENS_POR_PAGINA,
            ),
            OVERLAP_POR_DEFECTO,
            modelo.clave,
        )

    def _modelo_por_defecto(self) -> ModeloMotor:
        """El modelo por defecto del sistema, con el mismo criterio que HU-04."""
        catalogo = modelos_del_catalogo(self.modelos_disponibles)
        for modelo in catalogo:
            if modelo.clave == MODELO_POR_DEFECTO:
                return modelo
        if catalogo:
            return catalogo[0]
        raise ConfiguracionInvalidaError("The model catalog is empty: there is no model to use")


def _comparacion(
    anterior: AnalisisVigente | None,
    documento_id: UUID,
    plantilla: PlantillaExtraccion,
    riesgos: list[dict[str, Any]],
) -> ComparacionAnalisisDTO | None:
    """La comparacion del analisis anterior con el nuevo (CA-07).

    Sin analisis anterior no hay comparacion: el documento se analiza por
    primera vez y no hay contra que comparar. La comparacion es
    **informativa**: avisa que se detectaron menos campos, pero no bloquea
    ni revierte el resultado nuevo.
    """
    if anterior is None:
        return None
    return comparacion_a_dto(
        comparar_analisis(
            AnalisisComparable(
                documento_id=anterior.documento_id,
                plantilla_id=anterior.plantilla_id,
                plantilla_version=anterior.plantilla_version,
                riesgos=anterior.riesgos,
            ),
            AnalisisComparable(
                documento_id=documento_id,
                plantilla_id=plantilla.id,
                plantilla_version=plantilla.version,
                riesgos=riesgos,
            ),
        ),
    )


def _resumenes(bloques: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Un resumen por bloque: `indice`, `paginas`, `resumen` y `datos`.

    `paginas` es el rango como texto (`"1-3"`), que es la forma del
    artefacto (`SKILL.md` 10.5). `datos` son los datos estructurados del
    bloque: los riesgos que produjo.
    """
    return [
        {
            "indice": bloque["indice"],
            "paginas": f"{bloque['pagina_inicio']}-{bloque['pagina_fin']}",
            "resumen": bloque["resumen"],
            "datos": bloque["datos_estructurados"],
        }
        for bloque in bloques
    ]


def _requerir_uuid(valor: UUID | None) -> UUID:
    if valor is None:
        raise NoAutenticadoError()
    return valor


# ---------------------------------------------------------------------------
# HU-09: la consulta de resultados.
#
# El **DTO** es la frontera de seguridad: lo que sale de aqui no lleva ni el
# `usuario_id`, ni el `hash_sha256`, ni la `ruta_archivo` (la ruta en el
# bucket privado), ni el `organizacion_id` interno.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FiltrosListado:
    """Los filtros del listado, tal como llegan de la URL."""

    pagina: int = 1
    tamano: int = TAMANO_PAGINA_POR_DEFECTO
    estado: str = "todos"
    ambito: str = "mis_documentos"
    plantilla_id: UUID | None = None


@dataclass(frozen=True)
class DocumentoListadoDTO:
    """Un documento en el listado."""

    documento_id: UUID
    nombre_archivo: str
    total_paginas: int
    estado: str
    error_mensaje: str | None
    tiene_archivo: bool
    creado_en: datetime | None
    trabajo: TrabajoDTO | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    nombre_evaluacion: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None
    pentest_origen_id: UUID | None = None


@dataclass(frozen=True)
class TrabajoDTO:
    """El ultimo trabajo del documento: su avance."""

    estado: str
    progreso: int
    paso_actual: str | None
    duracion_ms: int | None
    error_mensaje: str | None


@dataclass(frozen=True)
class PaginaDocumentosDTO:
    """Una pagina de documentos y los metadatos que la UI necesita."""

    documentos: list[DocumentoListadoDTO]
    pagina: int
    tamano: int
    total: int

    @property
    def total_paginas(self) -> int:
        if self.tamano <= 0:
            return 0
        return -(-self.total // self.tamano)

    @property
    def hay_siguiente(self) -> bool:
        return self.pagina < self.total_paginas

    @property
    def hay_anterior(self) -> bool:
        return self.pagina > 1


@dataclass(frozen=True)
class DocumentoDetalleDTO:
    """El detalle de un documento: su estado y su avance."""

    documento_id: UUID
    nombre_archivo: str
    total_paginas: int
    estado: str
    error_mensaje: str | None
    tiene_archivo: bool
    creado_en: datetime | None
    trabajo: TrabajoDTO | None = None
    servicio: str | None = None
    version_servicio: str | None = None
    nombre_evaluacion: str | None = None
    owner_defecto_nombre: str | None = None
    owner_defecto_email: str | None = None
    fecha_reporte: date | None = None
    fecha_vencimiento: date | None = None
    pentest_origen_id: UUID | None = None


@dataclass(frozen=True)
class ResumenBloqueDTO:
    """El resumen de un bloque: su indice, su rango de paginas y su resumen."""

    indice: int
    paginas: str
    resumen: str


@dataclass(frozen=True)
class AnalisisDocumentoDTO:
    """El analisis del documento, en la forma que sale de la API."""

    documento_id: UUID
    total_bloques: int
    resumen_ejecutivo: str | None
    riesgos: list[dict[str, Any]]
    resumenes: list[ResumenBloqueDTO]
    plantilla_version: int | None


@dataclass(frozen=True)
class BloqueDocumentoDTO:
    """Un bloque del documento: su rango, su resumen y sus datos."""

    indice: int
    paginas: str
    resumen: str
    datos: list[dict[str, Any]]


@dataclass(frozen=True)
class BloquesDocumentoDTO:
    """Una pagina de bloques y los metadatos de la pagina."""

    bloques: list[BloqueDocumentoDTO]
    pagina: int
    tamano: int
    total: int

    @property
    def total_paginas(self) -> int:
        if self.tamano <= 0:
            return 0
        return -(-self.total // self.tamano)

    @property
    def hay_siguiente(self) -> bool:
        return self.pagina < self.total_paginas

    @property
    def hay_anterior(self) -> bool:
        return self.pagina > 1


@dataclass(frozen=True)
class ListarDocumentos:
    """El listado de documentos visibles para quien pregunta."""

    documentos: DocumentoRepository
    trabajos: TrabajoDocumentoRepository

    async def ejecutar(
        self,
        filtros: FiltrosListado,
        ctx: AuditContext,
    ) -> PaginaDocumentosDTO:
        ctx.exige(PERMISO_VER)
        usuario_id = _requerir_uuid(ctx.usuario_id)
        organizacion_id = _requerir_uuid(ctx.organizacion_id)
        pagina = max(1, filtros.pagina)
        tamano = min(max(1, filtros.tamano), TAMANO_PAGINA_MAXIMO)

        # El ambito lo decide el permiso: sin `analisis.ver_todos`, pedir la
        # organizacion devuelve **la lista propia**, no un error (SP-04).
        ambito_organizacion = filtros.ambito == "organizacion" and ctx.permisos.permite(
            PERMISO_VER_TODOS
        )
        criterio = CriterioListado(
            pagina=pagina,
            tamano=tamano,
            estado=None if filtros.estado == "todos" else filtros.estado,
            usuario_id=None if ambito_organizacion else usuario_id,
            organizacion_id=organizacion_id if ambito_organizacion else None,
            plantilla_id=filtros.plantilla_id,
        )
        resultado = await self.documentos.listar(criterio)

        documentos: list[DocumentoListadoDTO] = []
        for documento in resultado.documentos:
            trabajo = None
            if documento.estado == "en_proceso":
                ultimo = await self.trabajos.ultimo_trabajo(documento.id)
                if ultimo is not None:
                    trabajo = TrabajoDTO(
                        estado=ultimo.estado,
                        progreso=ultimo.progreso,
                        paso_actual=ultimo.paso_actual,
                        duracion_ms=ultimo.duracion_ms,
                        error_mensaje=ultimo.error_mensaje,
                    )
            documentos.append(
                DocumentoListadoDTO(
                    documento_id=documento.id,
                    nombre_archivo=documento.nombre_archivo,
                    total_paginas=documento.total_paginas,
                    estado=documento.estado,
                    error_mensaje=documento.error_mensaje,
                    tiene_archivo=documento.ruta_archivo is not None,
                    creado_en=documento.creado_en,
                    trabajo=trabajo,
                    servicio=documento.servicio,
                    version_servicio=documento.version_servicio,
                    nombre_evaluacion=documento.nombre_evaluacion,
                    owner_defecto_nombre=documento.owner_defecto_nombre,
                    owner_defecto_email=documento.owner_defecto_email,
                    fecha_reporte=documento.fecha_reporte,
                    fecha_vencimiento=documento.fecha_vencimiento,
                    pentest_origen_id=documento.pentest_origen_id,
                )
            )
        return PaginaDocumentosDTO(
            documentos=documentos,
            pagina=pagina,
            tamano=tamano,
            total=resultado.total,
        )


@dataclass(frozen=True)
class ObtenerDetalleDocumento:
    """El detalle de un documento."""

    documentos: DocumentoRepository
    trabajos: TrabajoDocumentoRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ctx: AuditContext,
    ) -> DocumentoDetalleDTO:
        ctx.exige(PERMISO_VER)
        documento = await self.documentos.obtener_visible(documento_id)
        if documento is None:
            # 404 tambien cuando el documento es de otra organizacion: la
            # respuesta no confirma que ese identificador exista (SP-02).
            raise NoEncontradoError("The document does not exist")
        ultimo = await self.trabajos.ultimo_trabajo(documento_id)
        trabajo = (
            TrabajoDTO(
                estado=ultimo.estado,
                progreso=ultimo.progreso,
                paso_actual=ultimo.paso_actual,
                duracion_ms=ultimo.duracion_ms,
                error_mensaje=ultimo.error_mensaje,
            )
            if ultimo is not None
            else None
        )
        return DocumentoDetalleDTO(
            documento_id=documento.id,
            nombre_archivo=documento.nombre_archivo,
            total_paginas=documento.total_paginas,
            estado=documento.estado,
            error_mensaje=documento.error_mensaje,
            tiene_archivo=documento.ruta_archivo is not None,
            creado_en=documento.creado_en,
            trabajo=trabajo,
            servicio=documento.servicio,
            version_servicio=documento.version_servicio,
            nombre_evaluacion=documento.nombre_evaluacion,
            owner_defecto_nombre=documento.owner_defecto_nombre,
            owner_defecto_email=documento.owner_defecto_email,
            fecha_reporte=documento.fecha_reporte,
            fecha_vencimiento=documento.fecha_vencimiento,
            pentest_origen_id=documento.pentest_origen_id,
        )


@dataclass(frozen=True)
class ObtenerAnalisisDocumento:
    """El analisis persistido de un documento."""

    documentos: DocumentoRepository
    analisis: AnalisisRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        ctx: AuditContext,
    ) -> AnalisisDocumentoDTO:
        ctx.exige(PERMISO_VER)
        documento = await self.documentos.obtener_visible(documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")
        guardado = await self.analisis.obtener(documento_id)
        if guardado is None:
            # El documento todavia no tiene analisis: 404, nunca un analisis
            # vacio (SP-11 y SP-12).
            raise NoEncontradoError("The document has no analysis yet")
        return AnalisisDocumentoDTO(
            documento_id=guardado.documento_id,
            total_bloques=guardado.total_bloques,
            resumen_ejecutivo=guardado.resumen_ejecutivo,
            riesgos=guardado.riesgos,
            resumenes=[
                ResumenBloqueDTO(
                    indice=resumen.indice,
                    paginas=resumen.paginas,
                    resumen=resumen.resumen,
                )
                for resumen in guardado.resumenes
            ],
            plantilla_version=guardado.plantilla_version,
        )


@dataclass(frozen=True)
class ObtenerBloquesDocumento:
    """Los bloques del documento: de que pagina salio cada dato (CA-09)."""

    documentos: DocumentoRepository
    bloques: BloqueRepository

    async def ejecutar(
        self,
        documento_id: UUID,
        pagina: int,
        tamano: int,
        ctx: AuditContext,
    ) -> BloquesDocumentoDTO:
        ctx.exige(PERMISO_VER)
        documento = await self.documentos.obtener_visible(documento_id)
        if documento is None:
            raise NoEncontradoError("The document does not exist")
        pagina_ajustada = max(1, pagina)
        tamano_ajustado = min(max(1, tamano), MAXIMO_BLOQUES_POR_CONSULTA)
        resultado = await self.bloques.listar(
            documento_id,
            pagina_ajustada,
            tamano_ajustado,
        )
        return BloquesDocumentoDTO(
            bloques=[
                BloqueDocumentoDTO(
                    indice=bloque.indice,
                    paginas=bloque.paginas,
                    resumen=bloque.resumen,
                    datos=bloque.datos,
                )
                for bloque in resultado.bloques
            ],
            pagina=pagina_ajustada,
            tamano=tamano_ajustado,
            total=resultado.total,
        )


def _ruta(documento: Documento) -> str:
    return f"{documento.organizacion_id}/{documento.usuario_id}/{documento.id}.pdf"


def _sanear_nombre(nombre: str) -> str:
    """El nombre del cliente, como metadato: nunca como nombre de objeto.

    Se quitan los caracteres de control, los separadores de ruta y las
    secuencias `..`: un nombre de cliente puede venir con una ruta
    (`../../etc/passwd.pdf`) y eso no debe quedar en la fila (CE-01). El
    nombre del objeto lo genera el backend: `{documento_id}.pdf`.
    """
    limpio = re.sub(r"[\x00-\x1f\x7f]+", "", nombre)
    limpio = re.sub(r"[/\\]+", "", limpio)
    limpio = limpio.replace("..", "")
    limpio = limpio.strip()
    return (limpio or "documento.pdf")[:255]
