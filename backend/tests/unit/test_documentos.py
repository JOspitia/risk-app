"""Los casos de uso de documentos: permiso, duplicado, archivo y nombre (HU-06).

Aqui se prueba la **decision** del caso de uso: que permiso exige, que
escribe y que responde. Los puertos van con dobles en memoria que cuentan
las llamadas, porque una prueba que solo mira el resultado no distingue
"no llamo al almacenamiento" de "llamo y no le importo".

| Prueba | Cubre |
|---|---|
| `test_sin_el_permiso_no_se_firma_la_url` | CA-09 |
| `test_sin_el_permiso_no_se_consulta_el_documento` | CA-09, ADR-30 |
| `test_el_conflicto_de_unicidad_es_409` | CE-08, D1 |
| `test_el_duplicado_existente_trae_su_identificador` | CA-05, SP-03 |
| `test_un_documento_ya_archivado_no_se_reescribe` | CA-10, D2 |
| `test_si_la_escritura_no_queda_no_se_reporta_archivado` | D2 |
| `test_si_el_documento_desaparece_no_se_reporta_archivado` | D2 |
| `test_el_nombre_hostil_se_guarda_saneado` | CE-01, D11 |
| `test_el_nombre_del_cliente_no_es_el_nombre_del_objeto` | CE-01, CA-11 |
| `test_la_respuesta_trae_la_comparacion_con_el_analisis_anterior` | CA-07, CA-12 |
| `test_sin_analisis_anterior_no_hay_comparacion` | CA-07 |
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest

from app.adapters.supabase.cliente import ClienteDatos
from app.adapters.supabase.documentos import DocumentoRepositorySupabase
from app.application.audit.contexto import AuditContext
from app.application.use_cases.documentos import (
    ConfirmarArchivoDocumento,
    DescargarArchivoDocumento,
    RegistrarAnalisis,
    RegistrarAnalisisCommand,
    RegistrarDocumento,
    RegistroDocumentoCommand,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.documento import Documento
from app.domain.errors import (
    ConflictoError,
    DocumentoDuplicadoError,
    NoEncontradoError,
    ProhibidoError,
)
from app.domain.ports.documentos import AnalisisAPersistir
from app.domain.ports.plantillas import PlantillaExtraccion
from app.domain.ports.reanalisis import AnalisisVigente
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

URL = "https://ejemplo.supabase.co/rest/v1/"
USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
MAXIMO_BYTES = 50 * 1024 * 1024


class ArchivoEnMemoria:
    """El puerto de almacenamiento, en memoria. Cuenta las llamadas."""

    def __init__(self, tamano: int = 256, tipo: str = "application/pdf") -> None:
        self._tamano = tamano
        self._tipo = tipo
        self.metadatos_llamadas: list[str] = []
        self.firmas_llamadas: list[tuple[str, int]] = []

    async def metadatos(self, ruta: str) -> tuple[int, str]:
        self.metadatos_llamadas.append(ruta)
        return self._tamano, self._tipo

    async def url_descarga(self, ruta: str, expira_en: int) -> str:
        self.firmas_llamadas.append((ruta, expira_en))
        return f"https://ejemplo.supabase.co/storage/v1/object/sign/documentos/{ruta}"


class DocumentoEnMemoria:
    """El puerto de documentos, en memoria."""

    def __init__(
        self,
        documento: Documento | None = None,
        persiste: bool = True,
        desaparece_al_confirmar: bool = False,
    ) -> None:
        self.documento = documento
        self.persiste = persiste
        self.desaparece_al_confirmar = desaparece_al_confirmar
        self.creados: list[Documento] = []
        self.confirmaciones: list[str] = []
        self.lecturas: list[UUID] = []
        self.lecturas_visibles: list[UUID] = []
        self.duplicado: UUID | None = None
        self.error_al_crear: Exception | None = None

    async def buscar_duplicado(self, usuario_id: UUID, hash_sha256: str) -> UUID | None:
        return self.duplicado

    async def crear(self, documento: Documento) -> None:
        if self.error_al_crear is not None:
            raise self.error_al_crear
        self.creados.append(documento)
        self.documento = documento

    async def obtener(self, usuario_id: UUID, documento_id: UUID) -> Documento | None:
        self.lecturas.append(documento_id)
        return self.documento

    async def obtener_visible(self, documento_id: UUID) -> Documento | None:
        self.lecturas_visibles.append(documento_id)
        return self.documento

    async def confirmar_archivo(
        self,
        usuario_id: UUID,
        documento_id: UUID,
        ruta: str,
        tamano_bytes: int,
        tipo_mime: str,
    ) -> None:
        self.confirmaciones.append(ruta)
        if self.desaparece_al_confirmar:
            self.documento = None
            return
        if self.persiste and self.documento is not None:
            self.documento = replace(
                self.documento,
                ruta_archivo=ruta,
                tamano_bytes=tamano_bytes,
                tipo_mime=tipo_mime,
                archivado_en=datetime.now(UTC),
            )


class AuditoriaEnMemoria:
    """El puerto de la bitacora, en memoria."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def registrar(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _documento(**cambios: object) -> Documento:
    """Un documento registrado, sin archivar."""
    base: dict[str, object] = {
        "id": DOCUMENTO_ID,
        "usuario_id": USUARIO_ID,
        "organizacion_id": ORGANIZACION_ID,
        "nombre_archivo": "informe.pdf",
        "hash_sha256": "a" * 64,
        "total_paginas": 1,
        "tamano_bytes": 256,
    }
    base.update(cambios)
    return Documento(**base)  # type: ignore[arg-type]


def _contexto(*permisos: str) -> AuditContext:
    """El contexto del actor, con los permisos que se le dan."""
    return AuditContext(
        usuario_id=USUARIO_ID,
        nombre="Ana Prueba",
        organizacion_id=ORGANIZACION_ID,
        permisos=Permisos(permisos),
    )


def _registro(nombre: str = "informe.pdf", hash_sha256: str = "a" * 64) -> RegistroDocumentoCommand:
    return RegistroDocumentoCommand(
        nombre_archivo=nombre,
        hash_sha256=hash_sha256,
        total_paginas=1,
        tamano_bytes=256,
        tipo_mime="application/pdf",
        servicio="Example service",
        version_servicio="1.0",
        nombre_evaluacion="Example report",
        owner_defecto_nombre="Test Owner",
        owner_defecto_email="owner@example.com",
    )


class TestDescargaSinPermiso:
    """CA-09: sin `archivos.descargar` no hay descarga."""

    async def test_sin_el_permiso_no_se_firma_la_url(self) -> None:
        """El permiso se comprueba antes de pedir la URL firmada."""
        archivos = ArchivoEnMemoria()
        documentos = DocumentoEnMemoria(_documento())
        caso = DescargarArchivoDocumento(
            documentos=documentos,
            archivos=archivos,
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 403
        assert excepcion.value.codigo == "prohibido"
        assert archivos.firmas_llamadas == []

    async def test_sin_el_permiso_no_se_consulta_el_documento(self) -> None:
        """El orden es el de ADR-30: permiso primero, fila despues."""
        documentos = DocumentoEnMemoria(_documento())
        caso = DescargarArchivoDocumento(
            documentos=documentos,
            archivos=ArchivoEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(ProhibidoError):
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.ver"))

        assert documentos.lecturas == []
        assert documentos.lecturas_visibles == []

    async def test_consulta_documento_visible_por_rls(self) -> None:
        documento = _documento(ruta_archivo="documentos/organizacion/informe.pdf")
        documentos = DocumentoEnMemoria(documento)
        archivos = ArchivoEnMemoria()
        caso = DescargarArchivoDocumento(
            documentos=documentos,
            archivos=archivos,
            auditoria=AuditoriaEnMemoria(),
        )

        await caso.ejecutar(DOCUMENTO_ID, _contexto("archivos.descargar"))

        assert documentos.lecturas == []
        assert documentos.lecturas_visibles == [DOCUMENTO_ID]
        assert archivos.firmas_llamadas == [(documento.ruta_archivo, 3600)]


class TestCarreraDelDuplicado:
    """CE-08: dos registros simultaneos del mismo hash: 409, no 500."""

    async def test_el_conflicto_de_unicidad_es_409(self) -> None:
        """El indice unico rechaza el segundo registro: es un conflicto."""
        documentos = DocumentoEnMemoria()
        documentos.error_al_crear = ConflictoError(
            'duplicate key value violates unique constraint "documentos_hash_unico"',
        )
        caso = RegistrarDocumento(
            documentos=documentos,
            auditoria=AuditoriaEnMemoria(),
            maximo_bytes=MAXIMO_BYTES,
        )

        with pytest.raises(ConflictoError) as excepcion:
            await caso.ejecutar(_registro(), _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409

    async def test_el_duplicado_existente_trae_su_identificador(self) -> None:
        """Cuando el duplicado se encuentra, la respuesta lo referencia."""
        documentos = DocumentoEnMemoria()
        documentos.duplicado = DOCUMENTO_ID
        documentos.error_al_crear = ConflictoError("duplicate key value violates unique constraint")
        caso = RegistrarDocumento(
            documentos=documentos,
            auditoria=AuditoriaEnMemoria(),
            maximo_bytes=MAXIMO_BYTES,
        )

        with pytest.raises(DocumentoDuplicadoError) as excepcion:
            await caso.ejecutar(_registro(), _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409
        assert excepcion.value.documento_existente_id == str(DOCUMENTO_ID)

    async def test_el_409_de_postgrest_llega_al_caso_de_uso_como_409(self) -> None:
        """El repositorio real, contra el transporte HTTP real.

        Aqui no hay un doble del repositorio: el `INSERT` viaja de verdad
        y PostgREST responde 409 con el codigo de unicidad. El caso de uso
        tiene que ver un conflicto, no un error inesperado.
        """

        def _manejador(peticion: httpx.Request) -> httpx.Response:
            if peticion.method == "POST":
                return httpx.Response(
                    409,
                    json={
                        "code": "23505",
                        "message": (
                            'duplicate key value violates unique constraint "documentos_hash_unico"'
                        ),
                    },
                )
            return httpx.Response(200, json=[])

        http = httpx.AsyncClient(
            base_url=URL,
            headers={"apikey": "pub"},
            transport=httpx.MockTransport(_manejador),
        )
        caso = RegistrarDocumento(
            documentos=DocumentoRepositorySupabase(ClienteDatos(http=http, token="el-jwt")),
            auditoria=AuditoriaEnMemoria(),
            maximo_bytes=MAXIMO_BYTES,
        )

        with pytest.raises(ConflictoError) as excepcion:
            await caso.ejecutar(_registro(), _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409
        assert excepcion.value.codigo == "conflicto"


class TestConfirmacionDelArchivo:
    """D2: la confirmacion es idempotente y no reporta lo que no escribio."""

    async def test_un_documento_ya_archivado_no_se_reescribe(self) -> None:
        """Ya archivado: se devuelve el estado, sin escribir ni auditar otra vez."""
        ruta = f"{ORGANIZACION_ID}/{USUARIO_ID}/{DOCUMENTO_ID}.pdf"
        documentos = DocumentoEnMemoria(_documento(ruta_archivo=ruta))
        archivos = ArchivoEnMemoria()
        auditoria = AuditoriaEnMemoria()
        caso = ConfirmarArchivoDocumento(
            documentos=documentos,
            archivos=archivos,
            auditoria=auditoria,
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado.ruta == ruta
        assert documentos.confirmaciones == []
        assert archivos.metadatos_llamadas == []
        assert auditoria.eventos == []

    async def test_si_la_escritura_no_queda_no_se_reporta_archivado(self) -> None:
        """Un `PATCH` que no toca filas no es un archivado: es un conflicto."""
        documentos = DocumentoEnMemoria(_documento(), persiste=False)
        caso = ConfirmarArchivoDocumento(
            documentos=documentos,
            archivos=ArchivoEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(ConflictoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409

    async def test_si_el_documento_desaparece_no_se_reporta_archivado(self) -> None:
        """Borrado concurrente: el documento ya no existe (404)."""
        documentos = DocumentoEnMemoria(_documento(), desaparece_al_confirmar=True)
        caso = ConfirmarArchivoDocumento(
            documentos=documentos,
            archivos=ArchivoEnMemoria(),
            auditoria=AuditoriaEnMemoria(),
        )

        with pytest.raises(NoEncontradoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 404


class TestNombreDelCliente:
    """CE-01 y CA-11: el nombre del cliente es metadato, nunca objeto."""

    async def test_el_nombre_hostil_se_guarda_saneado(self) -> None:
        """`../../etc/passwd.pdf` no deja separadores ni `..` en la fila."""
        documentos = DocumentoEnMemoria()
        caso = RegistrarDocumento(
            documentos=documentos,
            auditoria=AuditoriaEnMemoria(),
            maximo_bytes=MAXIMO_BYTES,
        )

        await caso.ejecutar(
            _registro(nombre="../../etc/passwd.pdf"),
            _contexto("documentos.analizar"),
        )

        nombre = documentos.creados[0].nombre_archivo
        assert "/" not in nombre
        assert "\\" not in nombre
        assert ".." not in nombre
        assert nombre == "etcpasswd.pdf"

    async def test_el_nombre_del_cliente_no_es_el_nombre_del_objeto(self) -> None:
        """El objeto se llama `{documento_id}.pdf`, con el UUID del documento."""
        documentos = DocumentoEnMemoria()
        caso = RegistrarDocumento(
            documentos=documentos,
            auditoria=AuditoriaEnMemoria(),
            maximo_bytes=MAXIMO_BYTES,
        )

        resultado = await caso.ejecutar(
            _registro(nombre="../../etc/passwd.pdf"),
            _contexto("documentos.analizar"),
        )

        assert resultado.ruta == f"{ORGANIZACION_ID}/{USUARIO_ID}/{resultado.documento_id}.pdf"
        assert "passwd" not in resultado.ruta


# -----------------------------------------------------------------------------
# La comparacion con el analisis anterior (HU-10, CA-07)
#
# El registro del analisis responde con la comparacion: que riesgos
# persisten, cuales son nuevos y cuales desaparecieron, y cuantos campos de
# la plantilla se detectaron en cada analisis. Es **informativa**: avisa, no
# bloquea ni revierte.
# -----------------------------------------------------------------------------

PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALISIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")

# La plantilla activa: el esquema define los campos de riesgo que la
# comparacion cuenta (PP-13 sigue abierto: los campos los define el cliente).
ESQUEMA = {
    "type": "object",
    "properties": {
        "severidad": {"type": ["string", "null"]},
        "categoria": {"type": ["string", "null"]},
    },
    "required": [],
    "additionalProperties": False,
}


class PlantillasEnMemoria:
    """El puerto de plantillas, en memoria."""

    def __init__(self, plantillas: list[PlantillaExtraccion] | None = None) -> None:
        self.plantillas = plantillas if plantillas is not None else [_plantilla()]

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        return self.plantillas

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        return self.plantillas

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        return next((fila for fila in self.plantillas if fila.id == plantilla_id), None)


class ConfiguracionEnMemoria:
    """El puerto de la configuracion del motor, en memoria (sin filas)."""

    async def obtener_por_usuario(self, usuario_id: UUID) -> None:
        return None

    async def obtener_por_organizacion(self, organizacion_id: UUID) -> None:
        return None


class AnalisisEnMemoria:
    """El puerto de analisis, en memoria. Cuenta lo que se persiste."""

    def __init__(self) -> None:
        self.guardados: list[AnalisisAPersistir] = []

    async def guardar(self, analisis: AnalisisAPersistir) -> UUID:
        self.guardados.append(analisis)
        return ANALISIS_ID


class AnalisisConsultaEnMemoria:
    """El puerto de consulta de analisis, en memoria (HU-10, CA-07).

    El caso de uso lee el analisis vigente **antes** de guardar el nuevo: el
    vigente es el "anterior" de la comparacion.
    """

    def __init__(self, vigente: AnalisisVigente | None = None) -> None:
        self.vigente = vigente
        self.lecturas = 0

    async def analisis_vigente(self, documento_id: UUID) -> AnalisisVigente | None:
        self.lecturas += 1
        return self.vigente

    async def analisis_anterior(self, documento_id: UUID) -> AnalisisVigente | None:
        return None


def _plantilla(version: int = 2) -> PlantillaExtraccion:
    """La plantilla activa de la organizacion."""
    return PlantillaExtraccion(
        id=PLANTILLA_ID,
        organizacion_id=ORGANIZACION_ID,
        nombre="Analisis generico",
        version=version,
        instruccion="Extrae los riesgos verificables del documento.",
        esquema=ESQUEMA,
    )


def _riesgo(clave: str = "r-1", **datos: Any) -> dict[str, Any]:
    """Un riesgo que cumple el contrato del resultado."""
    riesgo: dict[str, Any] = {
        "clave": clave,
        "titulo": "Manejo de credenciales sin cifrar",
        "descripcion": "Las credenciales aparecen en texto plano.",
        "datos": dict(datos),
        "evidencia": {"paginas": [2], "cita": "Las claves en texto plano."},
        "confianza": "alta",
    }
    return riesgo


def _bloques(riesgos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Los dos bloques del troceado por defecto (3 paginas, solapamiento 1)."""
    return [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 3,
            "resumen": "El primer bloque habla de accesos.",
            "datos_estructurados": riesgos,
        },
        {
            "indice": 1,
            "pagina_inicio": 3,
            "pagina_fin": 5,
            "resumen": "El segundo bloque cierra el documento.",
            "datos_estructurados": [],
        },
    ]


def _comando_analisis(riesgos: list[dict[str, Any]]) -> RegistrarAnalisisCommand:
    """El resultado del navegador, con la forma que se persiste."""
    return RegistrarAnalisisCommand(
        documento_id=DOCUMENTO_ID,
        plantilla_id=PLANTILLA_ID,
        plantilla_version=2,
        resumen_ejecutivo="El documento expone credenciales en texto plano.",
        riesgos=riesgos,
        bloques=_bloques(riesgos),
    )


def _caso_registro(
    consulta: AnalisisConsultaEnMemoria,
    analisis: AnalisisEnMemoria,
) -> RegistrarAnalisis:
    """El caso de uso del registro, con los puertos en memoria."""
    return RegistrarAnalisis(
        documentos=DocumentoEnMemoria(_documento(total_paginas=5)),
        plantillas=PlantillasEnMemoria(),
        configuracion=ConfiguracionEnMemoria(),
        analisis=analisis,
        consulta=consulta,
        auditoria=AuditoriaEnMemoria(),
    )


class TestComparacionEnLaRespuesta:
    """CA-07: la respuesta del registro dice como quedo la comparacion."""

    async def test_la_respuesta_trae_la_comparacion_con_el_analisis_anterior(self) -> None:
        """El analisis anterior detectaba mas campos: la respuesta avisa."""
        anterior = AnalisisVigente(
            id=ANALISIS_ID,
            documento_id=DOCUMENTO_ID,
            plantilla_id=PLANTILLA_ID,
            plantilla_version=1,
            riesgos=[_riesgo("r-a", severidad="Alta", categoria="Seguridad")],
        )
        consulta = AnalisisConsultaEnMemoria(anterior)
        analisis = AnalisisEnMemoria()
        caso = _caso_registro(consulta, analisis)

        resultado = await caso.ejecutar(
            _comando_analisis([_riesgo("r-a", severidad="Baja")]),
            _contexto("documentos.analizar"),
        )

        assert resultado.comparacion is not None
        comparacion = resultado.comparacion
        assert comparacion.campos_detectados_anterior == 2
        assert comparacion.campos_detectados_actual == 1
        assert comparacion.campos_perdidos == 1
        assert comparacion.aviso is not None
        assert "1 fewer fields" in comparacion.aviso
        assert [riesgo.clave for riesgo in comparacion.persisten] == ["r-a"]
        assert comparacion.persisten[0].datos_cambiaron is True
        assert comparacion.plantillas_distintas is True
        assert comparacion.advertencia_plantilla is not None

    async def test_sin_analisis_anterior_no_hay_comparacion(self) -> None:
        """Un documento que se analiza por primera vez no tiene con que compararse."""
        consulta = AnalisisConsultaEnMemoria(None)
        caso = _caso_registro(consulta, AnalisisEnMemoria())

        resultado = await caso.ejecutar(
            _comando_analisis([_riesgo("r-a", severidad="Alta")]),
            _contexto("documentos.analizar"),
        )

        assert resultado.comparacion is None
        assert consulta.lecturas == 1
