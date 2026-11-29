"""Casos de uso para registrar, archivar y descargar documentos privados."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from app.application.audit.contexto import AuditContext
from app.application.use_cases.configuracion_motor import OVERLAP_POR_DEFECTO
from app.application.use_cases.plantillas import elegir_plantilla_activa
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
    NoAutenticadoError,
    NoEncontradoError,
    PlantillaNoActivaError,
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
    DocumentoRepository,
)
from app.domain.ports.plantillas import PlantillaRepository
from app.domain.services.configuracion_motor import (
    TOKENS_POR_PAGINA,
    TOKENS_RESERVADOS,
    calcular_paginas_por_bloque,
)
from app.domain.services.validacion_analisis import validar_resultado_analisis

PERMISO_ANALIZAR = "documentos.analizar"
PERMISO_DESCARGAR = "archivos.descargar"
URL_DESCARGA_TTL = 3600


@dataclass(frozen=True)
class RegistroDocumentoCommand:
    nombre_archivo: str
    hash_sha256: str
    total_paginas: int
    tamano_bytes: int
    tipo_mime: str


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
                f"El archivo supera el limite de {self.maximo_bytes // (1024 * 1024)} MB",
            )
        if cmd.tamano_bytes <= 0:
            raise ValidacionError("El tamano del archivo debe ser mayor que cero")
        if cmd.tipo_mime != "application/pdf":
            raise TipoArchivoNoAdmitidoError()
        if re.fullmatch(r"[0-9a-fA-F]{64}", cmd.hash_sha256) is None:
            raise ValidacionError("El hash SHA-256 debe tener 64 caracteres hexadecimales")
        if cmd.total_paginas < 1:
            raise ValidacionError("El PDF debe contener al menos una pagina")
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
            raise NoEncontradoError("El documento no existe")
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
            raise ConflictoError("El tamano del archivo no coincide con el registro")
        if tipo_real != "application/pdf":
            raise ConflictoError("El tipo MIME del archivo no es application/pdf")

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
            raise NoEncontradoError("El documento ya no existe")
        if confirmado.ruta_archivo != ruta:
            raise ConflictoError("El archivo no pudo quedar archivado")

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
            raise NoEncontradoError("Este documento no tiene archivo archivado")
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
    """Lo que se responde tras persistir el analisis."""

    documento_id: UUID
    resumen_ejecutivo: str
    total_bloques: int


@dataclass(frozen=True)
class RegistrarAnalisis:
    """Registra el resultado del analisis y lo persiste.

    **El cliente no es una frontera de confianza** (CA-05): aqui se revalida
    todo lo que el navegador ya valido, y si algo no cumple, se rechaza el
    conjunto entero y **no** se persiste nada (CA-04).

    El orden es fijo:

    1. el permiso (`documentos.analizar`), antes de leer nada (ADR-30),
    2. el documento, que tiene que ser del actor,
    3. la plantilla activa: la del resultado tiene que **ser** la activa
       (SP-08 y CE-05),
    4. la configuracion efectiva, que dice cuantos bloques se esperan y con
       que solapamiento (ADR-08),
    5. la validacion completa,
    6. la persistencia, en una sola transaccion (CA-08).
    """

    documentos: DocumentoRepository
    plantillas: PlantillaRepository
    configuracion: ConfiguracionMotorRepository
    analisis: AnalisisRepository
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
            raise NoEncontradoError("El documento no existe")
        if documento.total_paginas < 1:
            raise BloquesAnalisisInvalidosError(
                "$documento: el documento no tiene paginas que analizar"
            )

        # La plantilla del resultado tiene que ser la activa (SP-08, CE-05).
        plantilla = elegir_plantilla_activa(
            await self.plantillas.listar_activas(),
            organizacion_id,
        )
        if plantilla is None:
            raise PlantillaNoActivaError(
                "La organizacion no tiene una plantilla activa: no hay contra que medir"
            )
        if plantilla.id != cmd.plantilla_id or plantilla.version != cmd.plantilla_version:
            raise PlantillaNoActivaError(
                "La plantilla del resultado no es la activa de la organizacion"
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
        raise ConfiguracionInvalidaError(
            "El catalogo de modelos esta vacio: no hay ningun modelo que aplicar"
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
