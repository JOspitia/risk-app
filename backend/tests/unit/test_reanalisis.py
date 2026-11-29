"""Los casos de uso del reanálisis con la plantilla vigente (HU-10, T2).

Aqui se prueba la **decision** de cada caso de uso: que permiso exige, que
rechaza y con que codigo, y que escribe. Los puertos van con dobles en
memoria que cuentan las llamadas, porque una prueba que solo mira el
resultado no distingue "no consulto nada" de "consulte y no me importo".

| Prueba | Cubre |
|---|---|
| `test_sin_el_permiso_no_se_consulta_nada` | CA-09, ADR-30 |
| `test_sin_el_permiso_el_estado_no_se_consulta` | CA-09, ADR-30 |
| `test_sin_el_permiso_no_se_compara` | CA-09, ADR-30 |
| `test_el_documento_de_otro_usuario_no_se_reanaliza` | SP-10 |
| `test_un_documento_no_archivado_no_se_reanaliza` | SP-01 |
| `test_un_documento_en_proceso_no_se_reanaliza` | SP-03 |
| `test_un_documento_sin_analisis_no_se_reanaliza` | S5, CA-12 |
| `test_una_plantilla_sin_cambio_no_se_reanaliza` | SP-02, CA-04 |
| `test_sin_plantilla_activa_no_se_reanaliza` | SP-07 |
| `test_el_reanalisis_abre_un_trabajo_suyo` | CA-03, CA-10 |
| `test_el_estado_dice_que_se_puede_reanalizar` | CA-04 |
| `test_el_estado_dice_por_que_no_se_puede_reanalizar` | CA-04, SP-01, SP-03 |
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app.application.audit.contexto import AuditContext
from app.application.use_cases.reanalisis import (
    AbrirReanalisis,
    CompararAnalisisDocumento,
    ConsultarEstadoReanalisis,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.documento import Documento
from app.domain.errors import (
    ConflictoError,
    DocumentoEnProcesoError,
    DocumentoNoArchivadoError,
    NoEncontradoError,
    PlantillaActivaInexistenteError,
    PlantillaSinCambioError,
    ProhibidoError,
)
from app.domain.ports.plantillas import PlantillaExtraccion
from app.domain.ports.reanalisis import (
    AnalisisVigente,
    DocumentoParaReanalisis,
    TrabajoReanalisis,
)
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALISIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")
TRABAJO_ID = UUID("f31a0000-0000-4000-8000-000000000005")
RUTA = f"{ORGANIZACION_ID}/{USUARIO_ID}/{DOCUMENTO_ID}.pdf"


class DocumentoEnMemoria:
    """El puerto de documentos, en memoria."""

    def __init__(self, documento: Documento | None) -> None:
        self.documento = documento
        self.lecturas: list[UUID] = []

    async def buscar_duplicado(self, usuario_id: UUID, hash_sha256: str) -> UUID | None:
        return None

    async def crear(self, documento: Documento) -> None:  # pragma: no cover - no se usa
        return None

    async def obtener(self, usuario_id: UUID, documento_id: UUID) -> Documento | None:
        self.lecturas.append(documento_id)
        return self.documento

    async def confirmar_archivo(
        self,
        usuario_id: UUID,
        documento_id: UUID,
        ruta: str,
        tamano_bytes: int,
        tipo_mime: str,
    ) -> None:  # pragma: no cover - no se usa
        return None


class PlantillasEnMemoria:
    """El puerto de plantillas, en memoria."""

    def __init__(self, plantillas: list[PlantillaExtraccion] | None = None) -> None:
        self.plantillas = plantillas if plantillas is not None else [_plantilla()]
        self.lecturas = 0

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        self.lecturas += 1
        return self.plantillas


class ReanalisisEnMemoria:
    """El puerto de reanálisis, en memoria. Cuenta lo que se abre."""

    def __init__(
        self,
        documento: DocumentoParaReanalisis | None = None,
        vigente: AnalisisVigente | None = None,
        anterior: AnalisisVigente | None = None,
    ) -> None:
        self.documento_actual = documento
        self.vigente = vigente
        self.anterior = anterior
        self.trabajos: list[tuple[UUID, UUID, int]] = []
        self.documentos_leidos = 0
        self.analisis_leidos = 0

    async def documento(
        self, usuario_id: UUID, documento_id: UUID
    ) -> DocumentoParaReanalisis | None:
        self.documentos_leidos += 1
        return self.documento_actual

    async def analisis_vigente(self, documento_id: UUID) -> AnalisisVigente | None:
        self.analisis_leidos += 1
        return self.vigente

    async def analisis_anterior(self, documento_id: UUID) -> AnalisisVigente | None:
        self.analisis_leidos += 1
        return self.anterior

    async def abrir_trabajo(
        self, documento_id: UUID, plantilla_id: UUID, plantilla_version: int
    ) -> TrabajoReanalisis:
        self.trabajos.append((documento_id, plantilla_id, plantilla_version))
        return TrabajoReanalisis(
            id=TRABAJO_ID,
            documento_id=documento_id,
            tipo="reanalisis",
            estado="en_cola",
        )


class AuditoriaEnMemoria:
    """El puerto de la bitacora, en memoria."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def registrar(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _plantilla(
    version: int = 2, organizacion_id: UUID | None = ORGANIZACION_ID
) -> PlantillaExtraccion:
    """La plantilla activa de la organizacion."""
    return PlantillaExtraccion(
        id=PLANTILLA_ID,
        organizacion_id=organizacion_id,
        nombre="Analisis generico",
        version=version,
        instruccion="Extrae los riesgos verificables del documento.",
        esquema={"type": "object", "properties": {}, "required": []},
    )


def _documento(archivado: bool = True) -> Documento:
    """El documento del actor, archivado o no."""
    return Documento(
        id=DOCUMENTO_ID,
        usuario_id=USUARIO_ID,
        organizacion_id=ORGANIZACION_ID,
        nombre_archivo="informe.pdf",
        hash_sha256="a" * 64,
        total_paginas=5,
        tamano_bytes=256,
        ruta_archivo=RUTA if archivado else None,
    )


def _estado(estado: str = "completado", archivado: bool = True) -> DocumentoParaReanalisis:
    """El documento como lo ve el puerto de reanálisis."""
    return DocumentoParaReanalisis(
        id=DOCUMENTO_ID,
        usuario_id=USUARIO_ID,
        organizacion_id=ORGANIZACION_ID,
        estado=estado,
        ruta_archivo=RUTA if archivado else None,
    )


def _analisis(plantilla_version: int = 1) -> AnalisisVigente:
    """El analisis vigente del documento."""
    return AnalisisVigente(
        id=ANALISIS_ID,
        documento_id=DOCUMENTO_ID,
        plantilla_id=PLANTILLA_ID,
        plantilla_version=plantilla_version,
        riesgos=[
            {
                "clave": "r-a",
                "titulo": "Manejo de credenciales sin cifrar",
                "descripcion": "Las credenciales aparecen en texto plano.",
                "datos": {"severidad": "Alta"},
                "evidencia": {"paginas": [2], "cita": "Las claves en texto plano."},
                "confianza": "alta",
            }
        ],
    )


def _contexto(*permisos: str) -> AuditContext:
    """El contexto del actor, con los permisos que se le dan."""
    return AuditContext(
        usuario_id=USUARIO_ID,
        nombre="Ana Prueba",
        organizacion_id=ORGANIZACION_ID,
        permisos=Permisos(permisos),
    )


def _caso(
    documentos: DocumentoEnMemoria,
    plantillas: PlantillasEnMemoria,
    reanalisis: ReanalisisEnMemoria,
    auditoria: AuditoriaEnMemoria,
) -> AbrirReanalisis:
    """El caso de uso con los puertos en memoria."""
    return AbrirReanalisis(
        documentos=documentos,
        plantillas=plantillas,
        reanalisis=reanalisis,
        auditoria=auditoria,
    )


class TestPermisoYPropiedad:
    """CA-09 y SP-10: el permiso primero, la fila despues (ADR-30)."""

    async def test_sin_el_permiso_no_se_consulta_nada(self) -> None:
        """Sin `documentos.analizar` no se lee ni el documento ni la plantilla."""
        documentos = DocumentoEnMemoria(_documento())
        plantillas = PlantillasEnMemoria()
        reanalisis = ReanalisisEnMemoria(_estado())
        caso = _caso(documentos, plantillas, reanalisis, AuditoriaEnMemoria())

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.ver"))

        assert excepcion.value.status_http == 403
        assert documentos.lecturas == []
        assert plantillas.lecturas == 0
        assert reanalisis.trabajos == []

    async def test_el_documento_de_otro_usuario_no_se_reanaliza(self) -> None:
        """El documento no es del actor: 404, y no se abre ningun trabajo."""
        documentos = DocumentoEnMemoria(None)
        reanalisis = ReanalisisEnMemoria(None)
        caso = _caso(documentos, PlantillasEnMemoria(), reanalisis, AuditoriaEnMemoria())

        with pytest.raises(NoEncontradoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 404
        assert reanalisis.trabajos == []


class TestCaminosTristes:
    """SP-01, SP-03, SP-07 y SP-02: los rechazos con su codigo."""

    async def test_un_documento_no_archivado_no_se_reanaliza(self) -> None:
        """Sin el archivo en el bucket privado no hay reanálisis (SP-01)."""
        documentos = DocumentoEnMemoria(_documento(archivado=False))
        reanalisis = ReanalisisEnMemoria(_estado(archivado=False))
        caso = _caso(documentos, PlantillasEnMemoria(), reanalisis, AuditoriaEnMemoria())

        with pytest.raises(DocumentoNoArchivadoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409
        assert excepcion.value.codigo == "documento_no_archivado"
        assert reanalisis.trabajos == []

    async def test_un_documento_en_proceso_no_se_reanaliza(self) -> None:
        """No se reananaliza un documento que ya se esta analizando (SP-03)."""
        documentos = DocumentoEnMemoria(_documento())
        reanalisis = ReanalisisEnMemoria(_estado(estado="en_proceso"))
        caso = _caso(documentos, PlantillasEnMemoria(), reanalisis, AuditoriaEnMemoria())

        with pytest.raises(DocumentoEnProcesoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409
        assert excepcion.value.codigo == "documento_en_proceso"
        assert reanalisis.trabajos == []

    async def test_un_documento_sin_analisis_no_se_reanaliza(self) -> None:
        """Sin analisis anterior no hay contra que comparar."""
        documentos = DocumentoEnMemoria(_documento())
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=None)
        caso = _caso(documentos, PlantillasEnMemoria(), reanalisis, AuditoriaEnMemoria())

        with pytest.raises(ConflictoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409
        assert reanalisis.trabajos == []

    async def test_una_plantilla_sin_cambio_no_se_reanaliza(self) -> None:
        """Si la plantilla no cambio, no hay nada que actualizar (SP-02)."""
        documentos = DocumentoEnMemoria(_documento())
        # La plantilla activa es la version 2 y el analisis uso la version 2.
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=2))
        caso = _caso(
            documentos,
            PlantillasEnMemoria([_plantilla(version=2)]),
            reanalisis,
            AuditoriaEnMemoria(),
        )

        with pytest.raises(PlantillaSinCambioError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 409
        assert excepcion.value.codigo == "plantilla_sin_cambio"
        assert reanalisis.trabajos == []

    async def test_sin_plantilla_activa_no_se_reanaliza(self) -> None:
        """No hay plantilla vigente contra la cual reanalizar (SP-07)."""
        documentos = DocumentoEnMemoria(_documento())
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis())
        caso = _caso(
            documentos,
            PlantillasEnMemoria([]),
            reanalisis,
            AuditoriaEnMemoria(),
        )

        with pytest.raises(PlantillaActivaInexistenteError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 404
        assert reanalisis.trabajos == []


class TestReanalisisExitoso:
    """CA-03, CA-10 y CA-12: un reanálisis es un trabajo mas."""

    async def test_el_reanalisis_abre_un_trabajo_suyo(self) -> None:
        """El trabajo es de tipo `reanalisis` y usa la plantilla vigente."""
        documentos = DocumentoEnMemoria(_documento())
        plantillas = PlantillasEnMemoria([_plantilla(version=2)])
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        auditoria = AuditoriaEnMemoria()
        caso = _caso(documentos, plantillas, reanalisis, auditoria)

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado.trabajo_id == TRABAJO_ID
        assert resultado.documento_id == DOCUMENTO_ID
        assert resultado.plantilla_id == PLANTILLA_ID
        assert resultado.plantilla_version == 2
        assert reanalisis.trabajos == [(DOCUMENTO_ID, PLANTILLA_ID, 2)]

    async def test_el_reanalisis_queda_auditado(self) -> None:
        """La bitacora sabe que se reananalizo un documento."""
        documentos = DocumentoEnMemoria(_documento())
        plantillas = PlantillasEnMemoria([_plantilla(version=2)])
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        auditoria = AuditoriaEnMemoria()
        caso = _caso(documentos, plantillas, reanalisis, auditoria)

        await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert [evento.accion for evento in auditoria.eventos] == ["documento.reanalizado"]
        assert auditoria.eventos[0].entidad_id == DOCUMENTO_ID


class TestEstadoDelReanalisis:
    """CA-04: el estado es lo que decide si la UI ofrece la accion."""

    async def test_sin_el_permiso_el_estado_no_se_consulta(self) -> None:
        """Sin `documentos.analizar` el estado no se responde (ADR-30)."""
        plantillas = PlantillasEnMemoria()
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        caso = ConsultarEstadoReanalisis(plantillas=plantillas, reanalisis=reanalisis)

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.ver"))

        assert excepcion.value.status_http == 403
        assert reanalisis.documentos_leidos == 0
        assert reanalisis.analisis_leidos == 0
        assert plantillas.lecturas == 0

    async def test_el_estado_dice_que_se_puede_reanalizar(self) -> None:
        """Con la plantilla cambiada, el reanálisis se puede pedir."""
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=1))
        caso = ConsultarEstadoReanalisis(
            plantillas=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalisis=reanalisis,
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado.se_puede_reanalizar is True
        assert resultado.motivo is None
        assert resultado.plantilla_id_activa == PLANTILLA_ID
        assert resultado.plantilla_version_activa == 2
        assert resultado.plantilla_id_analisis == PLANTILLA_ID
        assert resultado.plantilla_version_analisis == 1

    async def test_el_estado_dice_por_que_no_se_puede_reanalizar(self) -> None:
        """Cada motivo dice que falta, sin lanzar el 409 del alta."""
        reanalisis = ReanalisisEnMemoria(
            _estado(estado="en_proceso"),
            vigente=_analisis(plantilla_version=1),
        )
        caso = ConsultarEstadoReanalisis(
            plantillas=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalisis=reanalisis,
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado.se_puede_reanalizar is False
        assert resultado.motivo == "documento_en_proceso"

    async def test_el_estado_de_un_documento_ajeno_es_404(self) -> None:
        """El documento de otro usuario no se consulta."""
        caso = ConsultarEstadoReanalisis(
            plantillas=PlantillasEnMemoria(),
            reanalisis=ReanalisisEnMemoria(None),
        )

        with pytest.raises(NoEncontradoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 404

    async def test_el_estado_sin_analisis_dice_que_no_hay_analisis(self) -> None:
        """Sin analisis anterior no hay reanálisis, y el estado lo dice."""
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=None)
        caso = ConsultarEstadoReanalisis(
            plantillas=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalisis=reanalisis,
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado.se_puede_reanalizar is False
        assert resultado.motivo == "documento_sin_analisis"

    async def test_el_estado_con_la_misma_plantilla_dice_que_no_cambio(self) -> None:
        """Con la misma plantilla y version no hay nada que actualizar."""
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis(plantilla_version=2))
        caso = ConsultarEstadoReanalisis(
            plantillas=PlantillasEnMemoria([_plantilla(version=2)]),
            reanalisis=reanalisis,
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado.se_puede_reanalizar is False
        assert resultado.motivo == "plantilla_sin_cambio"


class TestComparacionDelDocumento:
    """CA-12: la comparacion del documento, por riesgo."""

    async def test_sin_el_permiso_no_se_compara(self) -> None:
        """Sin `documentos.analizar` la comparacion no se responde (ADR-30)."""
        reanalisis = ReanalisisEnMemoria(_estado(), vigente=_analisis())
        caso = CompararAnalisisDocumento(reanalisis=reanalisis)

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.ver"))

        assert excepcion.value.status_http == 403
        assert reanalisis.documentos_leidos == 0
        assert reanalisis.analisis_leidos == 0

    async def test_la_comparacion_devuelve_los_tres_grupos(self) -> None:
        """Persisten, nuevos y desaparecidos, con la cuenta de campos."""
        anterior = AnalisisVigente(
            id=ANALISIS_ID,
            documento_id=DOCUMENTO_ID,
            plantilla_id=PLANTILLA_ID,
            plantilla_version=1,
            riesgos=[
                {
                    "clave": "r-a",
                    "titulo": "Credenciales",
                    "datos": {"severidad": "Alta"},
                },
                {
                    "clave": "r-d",
                    "titulo": "Datos personales",
                    "datos": {"severidad": "Media"},
                },
            ],
        )
        vigente = AnalisisVigente(
            id=ANALISIS_ID,
            documento_id=DOCUMENTO_ID,
            plantilla_id=PLANTILLA_ID,
            plantilla_version=2,
            riesgos=[
                {
                    "clave": "r-a",
                    "titulo": "Credenciales",
                    "datos": {"severidad": "Baja"},
                },
                {
                    "clave": "r-c",
                    "titulo": "Servicios abiertos",
                    "datos": {"severidad": "Baja"},
                },
            ],
        )
        caso = CompararAnalisisDocumento(
            reanalisis=ReanalisisEnMemoria(_estado(), vigente=vigente, anterior=anterior)
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado is not None
        assert [riesgo.clave for riesgo in resultado.persisten] == ["r-a"]
        assert resultado.persisten[0].datos_cambiaron is True
        assert [riesgo.clave for riesgo in resultado.nuevos] == ["r-c"]
        assert [riesgo.clave for riesgo in resultado.desaparecidos] == ["r-d"]
        assert resultado.plantillas_distintas is True

    async def test_sin_analisis_anterior_no_hay_comparacion(self) -> None:
        """Un documento sin historial no tiene contra que compararse."""
        caso = CompararAnalisisDocumento(
            reanalisis=ReanalisisEnMemoria(_estado(), vigente=_analisis(), anterior=None)
        )

        resultado = await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert resultado is None

    async def test_el_documento_ajeno_no_se_compara(self) -> None:
        """El documento de otro usuario es 404, no una comparacion vacia."""
        caso = CompararAnalisisDocumento(reanalisis=ReanalisisEnMemoria(None))

        with pytest.raises(NoEncontradoError) as excepcion:
            await caso.ejecutar(DOCUMENTO_ID, _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 404
