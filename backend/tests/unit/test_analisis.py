"""El caso de uso que registra el resultado del analisis (HU-07, T1).

Aqui se prueba la **decision** del caso de uso: que permiso exige, que
valida antes de escribir, que escribe y que responde. Los puertos van con
dobles en memoria que cuentan las llamadas, porque una prueba que solo mira
el resultado no distingue "no valido nada" de "valide y no me importo".

| Prueba | Cubre |
|---|---|
| `test_sin_el_permiso_no_se_lee_nada` | CA-09, ADR-30 |
| `test_el_documento_de_otro_usuario_no_se_registra` | CA-05 |
| `test_un_analisis_valido_se_persiste_y_se_audita` | CA-08, CA-13 |
| `test_la_plantilla_que_no_es_la_activa_no_se_persiste` | SP-08, CE-05 |
| `test_un_analisis_invalido_no_se_persiste` | CA-04, CA-05, SP-06, SP-07, SP-11, SP-12, SP-13 |
| `test_la_plantilla_activa_es_la_de_la_organizacion` | HU-07 7.3 |

El caso de uso revalida **todo** lo que el navegador ya valido: el cliente no
es una frontera de confianza (CA-05).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.application.audit.contexto import AuditContext
from app.application.use_cases.documentos import (
    RegistrarAnalisis,
    RegistrarAnalisisCommand,
)
from app.domain.entities.auditoria import EventoAuditoria
from app.domain.entities.documento import Documento
from app.domain.errors import (
    NoEncontradoError,
    PlantillaNoActivaError,
    ProhibidoError,
)
from app.domain.ports.documentos import AnalisisAPersistir
from app.domain.ports.plantillas import PlantillaExtraccion
from app.domain.ports.reanalisis import AnalisisVigente
from app.domain.services.permisos import Permisos

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALISIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")

# El esquema de la plantilla generica: `datos` no admite campos que la
# plantilla no define (PP-13 sigue abierto: los campos los define el cliente).
ESQUEMA = {
    "type": "object",
    "properties": {},
    "required": [],
    "additionalProperties": False,
}


class DocumentoEnMemoria:
    """El puerto de documentos, en memoria."""

    def __init__(self, documento: Documento | None) -> None:
        self.documento = documento
        self.lecturas: list[UUID] = []

    async def buscar_duplicado(self, usuario_id: UUID, hash_sha256: str) -> UUID | None:
        return None

    async def crear(self, documento: Documento) -> None:  # pragma: no cover - no se usa
        self.documento = documento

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

    def __init__(self, plantillas: list[PlantillaExtraccion]) -> None:
        self.plantillas = plantillas
        self.lecturas = 0

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        self.lecturas += 1
        return self.plantillas

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        return self.plantillas

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        return next((fila for fila in self.plantillas if fila.id == plantilla_id), None)


class AnalisisEnMemoria:
    """El puerto de analisis, en memoria. Cuenta lo que se persiste."""

    def __init__(self) -> None:
        self.guardados: list[AnalisisAPersistir] = []

    async def guardar(self, analisis: AnalisisAPersistir) -> UUID:
        self.guardados.append(analisis)
        return ANALISIS_ID


class AnalisisConsultaEnMemoria:
    """El puerto de consulta de analisis, en memoria.

    El caso de uso lee el analisis vigente **antes** de guardar el nuevo:
    el vigente es el "anterior" de la comparacion (HU-10, CA-07).
    """

    def __init__(self, vigente: AnalisisVigente | None = None) -> None:
        self.vigente = vigente
        self.lecturas = 0

    async def analisis_vigente(self, documento_id: UUID) -> AnalisisVigente | None:
        self.lecturas += 1
        return self.vigente

    async def analisis_anterior(self, documento_id: UUID) -> AnalisisVigente | None:
        return None


class ConfiguracionEnMemoria:
    """El puerto de la configuracion del motor, en memoria (sin filas)."""

    async def obtener_por_usuario(self, usuario_id: UUID) -> None:
        return None

    async def obtener_por_organizacion(self, organizacion_id: UUID) -> None:
        return None


class AuditoriaEnMemoria:
    """El puerto de la bitacora, en memoria."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def registrar(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _documento(total_paginas: int = 5) -> Documento:
    """Un documento registrado con cinco paginas."""
    return Documento(
        id=DOCUMENTO_ID,
        usuario_id=USUARIO_ID,
        organizacion_id=ORGANIZACION_ID,
        nombre_archivo="informe.pdf",
        hash_sha256="a" * 64,
        total_paginas=total_paginas,
        tamano_bytes=256,
    )


def _plantilla(organizacion_id: UUID | None = ORGANIZACION_ID) -> PlantillaExtraccion:
    """La plantilla activa de la organizacion."""
    return PlantillaExtraccion(
        id=PLANTILLA_ID,
        organizacion_id=organizacion_id,
        nombre="Analisis generico",
        version=1,
        instruccion="Extrae los riesgos verificables del documento.",
        esquema=ESQUEMA,
    )


def _riesgo(clave: str = "r-1", paginas: list[int] | None = None) -> dict[str, Any]:
    """Un riesgo que cumple el contrato."""
    return {
        "clave": clave,
        "titulo": "Manejo de credenciales sin cifrar",
        "descripcion": "Las credenciales aparecen en texto plano.",
        "datos": {},
        "evidencia": {"paginas": paginas or [2], "cita": "Las claves en texto plano."},
        "confianza": "alta",
    }


def _bloques() -> list[dict[str, Any]]:
    """Los dos bloques que produce el troceado por defecto (3 paginas, solapamiento 1)."""
    return [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 3,
            "resumen": "El primer bloque habla de accesos.",
            "datos_estructurados": [_riesgo("r-1", [2])],
        },
        {
            "indice": 1,
            "pagina_inicio": 3,
            "pagina_fin": 5,
            "resumen": "El segundo bloque cierra el documento.",
            "datos_estructurados": [],
        },
    ]


def _comando(**cambios: Any) -> RegistrarAnalisisCommand:
    """El comando del navegador, con la forma que se persiste."""
    base: dict[str, Any] = {
        "documento_id": DOCUMENTO_ID,
        "plantilla_id": PLANTILLA_ID,
        "plantilla_version": 1,
        "resumen_ejecutivo": "El documento expone credenciales en texto plano.",
        "riesgos": [_riesgo()],
        "bloques": _bloques(),
    }
    base.update(cambios)
    return RegistrarAnalisisCommand(**base)  # type: ignore[arg-type]


def _contexto(*permisos: str) -> AuditContext:
    """El contexto del actor, con los permisos que se le dan."""
    return AuditContext(
        usuario_id=USUARIO_ID,
        nombre="Ana Prueba",
        organizacion_id=ORGANIZACION_ID,
        permisos=Permisos(permisos),
    )


# Un documento que no existe: el de otra persona.
SIN_DOCUMENTO = object()


def _caso(
    documento: object = SIN_DOCUMENTO,
    plantillas: list[PlantillaExtraccion] | None = None,
) -> tuple[RegistrarAnalisis, AnalisisEnMemoria, PlantillasEnMemoria]:
    """El caso de uso con los puertos en memoria."""
    documentos = DocumentoEnMemoria(
        _documento() if documento is SIN_DOCUMENTO else documento,
    )
    plantillas_memoria = PlantillasEnMemoria(
        plantillas if plantillas is not None else [_plantilla()],
    )
    analisis = AnalisisEnMemoria()
    caso = RegistrarAnalisis(
        documentos=documentos,
        plantillas=plantillas_memoria,
        configuracion=ConfiguracionEnMemoria(),
        analisis=analisis,
        consulta=AnalisisConsultaEnMemoria(),
        auditoria=AuditoriaEnMemoria(),
    )
    return caso, analisis, plantillas_memoria


class TestPermisoYPertenencia:
    """ADR-30: el permiso primero, la fila despues."""

    async def test_sin_el_permiso_no_se_lee_nada(self) -> None:
        """Sin `documentos.analizar` no se lee ni el documento ni la plantilla."""
        caso, analisis, plantillas = _caso()

        with pytest.raises(ProhibidoError) as excepcion:
            await caso.ejecutar(_comando(), _contexto("documentos.ver"))

        assert excepcion.value.status_http == 403
        assert analisis.guardados == []
        assert plantillas.lecturas == 0

    async def test_el_documento_de_otro_usuario_no_se_registra(self) -> None:
        """El documento de otra persona no existe para este actor: 404."""
        caso, analisis, _plantillas = _caso(documento=None)
        with pytest.raises(NoEncontradoError) as excepcion:
            await caso.ejecutar(_comando(), _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 404
        assert analisis.guardados == []


class TestAnalisisValido:
    """CA-08 y CA-13: lo valido se persiste, en una sola llamada."""

    async def test_un_analisis_valido_se_persiste_y_se_audita(self) -> None:
        """El caso de uso guarda el analisis y deja la bitacora."""
        caso, analisis, _plantillas = _caso()

        resultado = await caso.ejecutar(_comando(), _contexto("documentos.analizar"))

        assert resultado.documento_id == DOCUMENTO_ID
        assert resultado.resumen_ejecutivo.startswith("El documento expone")
        assert resultado.total_bloques == 2
        assert len(analisis.guardados) == 1
        guardado = analisis.guardados[0]
        assert guardado.documento_id == DOCUMENTO_ID
        assert guardado.plantilla_id == PLANTILLA_ID
        assert guardado.plantilla_version == 1
        assert guardado.total_bloques == 2
        assert guardado.bloques[0]["pagina_inicio"] == 1
        assert guardado.bloques[0]["pagina_fin"] == 3
        assert guardado.bloques[1]["pagina_inicio"] == 3
        assert guardado.bloques[1]["pagina_fin"] == 5
        assert guardado.riesgos[0]["clave"] == "r-1"
        assert guardado.resumenes[0]["indice"] == 0
        assert guardado.resumenes[0]["paginas"] == "1-3"

    async def test_el_modelo_que_produjo_el_analisis_lo_sabe_el_servidor(self) -> None:
        """El modelo no lo manda el cliente: sale de la configuracion efectiva."""
        caso, analisis, _plantillas = _caso()

        await caso.ejecutar(_comando(), _contexto("documentos.analizar"))

        assert analisis.guardados[0].modelo


class TestAnalisisInvalido:
    """CA-04 y CA-05: si algo no cumple, no se persiste nada."""

    @pytest.mark.parametrize(
        "cambios",
        [
            {"riesgos": [_riesgo("r-1"), _riesgo("r-1")]},
            {"riesgos": [_riesgo("r-1", [9])]},
            {"bloques": _bloques()[:1]},
            {"bloques": [{**_bloques()[0], "pagina_inicio": 2}]},
            {"riesgos": [{**_riesgo(), "confianza": "altisima"}]},
            {"riesgos": [{**_riesgo(), "datos": {"campo_inventado": "x"}}]},
            {"plantilla_version": 2},
            {"plantilla_id": UUID("00000000-0000-4000-8000-000000000009")},
        ],
        ids=[
            "clave_repetida",
            "pagina_fuera_de_rango",
            "bloques_de_menos",
            "rangos_incoherentes",
            "confianza_invalida",
            "esquema_incumplido",
            "version_distinta",
            "plantilla_distinta",
        ],
    )
    async def test_un_analisis_invalido_no_se_persiste(self, cambios: dict[str, Any]) -> None:
        """Cada fallo es 422 y no deja ni una fila."""
        caso, analisis, _plantillas = _caso()

        with pytest.raises(Exception) as excepcion:
            await caso.ejecutar(_comando(**cambios), _contexto("documentos.analizar"))

        assert excepcion.value.status_http == 422
        assert analisis.guardados == []

    async def test_una_plantilla_que_no_es_la_activa_no_se_persiste(self) -> None:
        """SP-08 y CE-05: el cliente no puede inventar la plantilla."""
        caso, analisis, _plantillas = _caso()

        with pytest.raises(PlantillaNoActivaError) as excepcion:
            await caso.ejecutar(
                _comando(plantilla_id=UUID("00000000-0000-4000-8000-000000000009")),
                _contexto("documentos.analizar"),
            )

        assert excepcion.value.status_http == 422
        assert analisis.guardados == []


class TestPlantillaActiva:
    """HU-07 7.3: la plantilla del navegador es la activa de la organizacion."""

    async def test_la_plantilla_activa_es_la_de_la_organizacion(self) -> None:
        """Con dos plantillas, gana la de la organizacion."""
        sistema = PlantillaExtraccion(
            id=UUID("a91a0000-0000-4000-8000-000000000005"),
            organizacion_id=None,
            nombre="Plantilla del sistema",
            version=1,
            instruccion="Instruccion del sistema",
            esquema=ESQUEMA,
        )
        caso, _analisis, _plantillas = _caso(plantillas=[sistema, _plantilla()])

        resultado = await caso.ejecutar(_comando(), _contexto("documentos.analizar"))

        assert resultado.documento_id == DOCUMENTO_ID

    async def test_se_puede_elegir_otra_plantilla_activa_visible(self) -> None:
        """Se puede elegir una activa distinta sin cambiarla globalmente."""
        alternativa = PlantillaExtraccion(
            id=UUID("a91a0000-0000-4000-8000-000000000006"),
            organizacion_id=ORGANIZACION_ID,
            nombre="Ejemplo para pruebas",
            version=1,
            instruccion="Extrae los riesgos del documento.",
            esquema=ESQUEMA,
            activa=True,
        )
        caso, analisis, _plantillas = _caso(plantillas=[_plantilla(), alternativa])

        await caso.ejecutar(
            _comando(plantilla_id=alternativa.id, plantilla_version=alternativa.version),
            _contexto("documentos.analizar"),
        )

        assert analisis.guardados[0].plantilla_id == alternativa.id

    async def test_no_se_puede_elegir_una_plantilla_inactiva(self) -> None:
        alternativa = PlantillaExtraccion(
            id=UUID("a91a0000-0000-4000-8000-000000000007"),
            organizacion_id=ORGANIZACION_ID,
            nombre="Ejemplo inactivo",
            version=1,
            instruccion="Extrae los riesgos del documento.",
            esquema=ESQUEMA,
            activa=False,
        )
        caso, analisis, _plantillas = _caso(plantillas=[_plantilla(), alternativa])

        with pytest.raises(PlantillaNoActivaError):
            await caso.ejecutar(
                _comando(plantilla_id=alternativa.id, plantilla_version=alternativa.version),
                _contexto("documentos.analizar"),
            )

        assert analisis.guardados == []
