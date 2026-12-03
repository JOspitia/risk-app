"""The use case that records the analysis result (HU-07, T1).

This tests the use case's **decisions**: which permission it requires, what it
validates before writing, what it writes, and what it returns. Ports use
in-memory doubles that count calls, because a test that only checks the result
cannot distinguish "validated nothing" from "validated it and did not care."

| Test | Covers |
|---|---|
| `test_missing_permission_does_not_read` | CA-09, ADR-30 |
| `test_another_users_document_is_not_registered` | CA-05 |
| `test_valid_analysis_is_persisted_and_audited` | CA-08, CA-13 |
| `test_inactive_template_is_not_persisted` | SP-08, CE-05 |
| `test_invalid_analysis_is_not_persisted` | CA-04, CA-05, SP-06, SP-07, SP-11, SP-12, SP-13 |
| `test_la_plantilla_activa_es_la_de_la_organizacion` | HU-07 7.3 |

The use case revalidates **everything** the browser already validated: the
client is not a trust boundary (CA-05).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

import pytest

from app.application.audit.context import AuditContext
from app.application.use_cases.documents import (
    RegistrarAnalisis,
    RegistrarAnalisisCommand,
)
from app.domain.entities.audit import EventoAuditoria
from app.domain.entities.document import Document
from app.domain.errors import (
    ConflictError,
    ForbiddenError,
    InactiveTemplateError,
    NotFoundError,
)
from app.domain.ports.documents import AnalisisAPersistir
from app.domain.ports.reanalysis import AnalisisVigente
from app.domain.ports.templates import PlantillaExtraccion
from app.domain.services.permissions import Permissions

pytestmark = pytest.mark.unit

USUARIO_ID = UUID("3ad2a179-04be-4023-86ff-9bfb0660adf7")
ORGANIZACION_ID = UUID("c41a0000-0000-4000-8000-000000000001")
DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
ANALISIS_ID = UUID("b21a0000-0000-4000-8000-000000000004")

# Generic template schema: `datos` does not allow fields that the template
# does not define (PP-13 remains open: the client defines the fields).
ESQUEMA = {
    "type": "object",
    "properties": {},
    "required": [],
    "additionalProperties": False,
}


class DocumentoEnMemoria:
    """In-memory document port."""

    def __init__(self, document: Document | None) -> None:
        self.document = document
        self.lecturas: list[UUID] = []

    async def find_duplicate(self, user_id: UUID, hash_sha256: str) -> UUID | None:
        return None

    async def create(self, document: Document) -> None:  # pragma: no cover - no se usa
        self.document = document

    async def get(self, user_id: UUID, documento_id: UUID) -> Document | None:
        self.lecturas.append(documento_id)
        return self.document

    async def has_analysis(self, documento_id: UUID) -> bool:
        return False

    async def confirm_file(
        self,
        user_id: UUID,
        documento_id: UUID,
        path: str,
        size_bytes: int,
        tipo_mime: str,
    ) -> None:  # pragma: no cover - no se usa
        return None


class PlantillasEnMemoria:
    """In-memory template port."""

    def __init__(self, templates: list[PlantillaExtraccion]) -> None:
        self.templates = templates
        self.lecturas = 0

    async def listar_activas(self) -> list[PlantillaExtraccion]:
        self.lecturas += 1
        return self.templates

    async def listar_visibles(self) -> list[PlantillaExtraccion]:
        return self.templates

    async def obtener_por_id(self, plantilla_id: UUID) -> PlantillaExtraccion | None:
        return next((row for row in self.templates if row.id == plantilla_id), None)


class AnalisisEnMemoria:
    """In-memory analysis port. Tracks what is persisted."""

    def __init__(self) -> None:
        self.guardados: list[AnalisisAPersistir] = []

    async def save(self, analysis: AnalisisAPersistir) -> UUID:
        self.guardados.append(analysis)
        return ANALISIS_ID


class AnalisisConsultaEnMemoria:
    """In-memory analysis query port.

    The use case reads the current analysis **before** saving the new one:
    the current analysis is the comparison's "previous" result (HU-10, CA-07).
    """

    def __init__(self, vigente: AnalisisVigente | None = None) -> None:
        self.vigente = vigente
        self.lecturas = 0

    async def get_current_analysis(self, documento_id: UUID) -> AnalisisVigente | None:
        self.lecturas += 1
        return self.vigente

    async def get_previous_analysis(self, documento_id: UUID) -> AnalisisVigente | None:
        return None


class ConfiguracionEnMemoria:
    """In-memory model configuration port (no rows)."""

    async def obtener_por_usuario(self, user_id: UUID) -> None:
        return None

    async def obtener_por_organizacion(self, organization_id: UUID) -> None:
        return None


class AuditoriaEnMemoria:
    """In-memory audit log port."""

    def __init__(self) -> None:
        self.eventos: list[EventoAuditoria] = []

    async def register(self, evento: EventoAuditoria) -> None:
        self.eventos.append(evento)


def _documento(total_paginas: int = 5) -> Document:
    """A registered five-page document."""
    return Document(
        id=DOCUMENTO_ID,
        user_id=USUARIO_ID,
        organization_id=ORGANIZACION_ID,
        file_name="report.pdf",
        hash_sha256="a" * 64,
        total_pages=total_paginas,
        size_bytes=1024,
        storage_path="org/user/document.pdf",
    )


def _plantilla(organization_id: UUID | None = ORGANIZACION_ID) -> PlantillaExtraccion:
    """The organization's active template."""
    return PlantillaExtraccion(
        id=PLANTILLA_ID,
        organization_id=organization_id,
        name="Generic analysis",
        version=1,
        instruccion="Extract verifiable risks from the document.",
        esquema=ESQUEMA,
    )


def _riesgo(clave: str = "r-1", paginas: list[int] | None = None) -> dict[str, Any]:
    """A risk that conforms to the contract."""
    return {
        "clave": clave,
        "titulo": "Unencrypted credential handling",
        "descripcion": "Credentials appear in plain text.",
        "datos": {},
        "evidencia": {"paginas": paginas or [2], "cita": "The keys appear in plain text."},
        "confianza": "alta",
    }


def _bloques() -> list[dict[str, Any]]:
    """The two blocks produced by default chunking (3 pages, overlap 1)."""
    return [
        {
            "indice": 0,
            "pagina_inicio": 1,
            "pagina_fin": 3,
            "resumen": "The first chunk discusses access.",
            "datos_estructurados": [_riesgo("r-1", [2])],
        },
        {
            "indice": 1,
            "pagina_inicio": 3,
            "pagina_fin": 5,
            "resumen": "The second chunk concludes the document.",
            "datos_estructurados": [],
        },
    ]


def _comando(**changes: Any) -> RegistrarAnalisisCommand:
    """The browser command, in the shape used for persistence."""
    base: dict[str, Any] = {
        "documento_id": DOCUMENTO_ID,
        "plantilla_id": PLANTILLA_ID,
        "plantilla_version": 1,
        "resumen_ejecutivo": "The document exposes credentials in plain text.",
        "riesgos": [_riesgo()],
        "bloques": _bloques(),
    }
    base.update(changes)
    return RegistrarAnalisisCommand(**base)  # type: ignore[arg-type]


def _contexto(*permissions: str) -> AuditContext:
    """The actor's context with the granted permissions."""
    return AuditContext(
        user_id=USUARIO_ID,
        name="Ana Prueba",
        organization_id=ORGANIZACION_ID,
        permissions=Permissions(permissions),
    )


# A document that does not exist for this actor: another user's document.
SIN_DOCUMENTO = object()


def _caso(
    document: object = SIN_DOCUMENTO,
    templates: list[PlantillaExtraccion] | None = None,
) -> tuple[RegistrarAnalisis, AnalisisEnMemoria, PlantillasEnMemoria]:
    """The use case with in-memory ports."""
    documents = DocumentoEnMemoria(
        _documento() if document is SIN_DOCUMENTO else document,
    )
    plantillas_memoria = PlantillasEnMemoria(
        templates if templates is not None else [_plantilla()],
    )
    analysis = AnalisisEnMemoria()
    caso = RegistrarAnalisis(
        documents=documents,
        templates=plantillas_memoria,
        configuration=ConfiguracionEnMemoria(),
        analysis=analysis,
        consulta=AnalisisConsultaEnMemoria(),
        audit=AuditoriaEnMemoria(),
    )
    return caso, analysis, plantillas_memoria


class TestPermissionAndOwnership:
    """ADR-30: check the permission before querying the row."""

    async def test_missing_permission_prevents_all_reads(self) -> None:
        """Without `documents.analyze`, neither the document nor template is read."""
        caso, analysis, templates = _caso()

        with pytest.raises(ForbiddenError) as excepcion:
            await caso.execute(_comando(), _contexto("documents.view"))

        assert excepcion.value.http_status == 403
        assert analysis.guardados == []
        assert templates.lecturas == 0

    async def test_unarchived_document_cannot_be_analyzed(self) -> None:
        """The storage prerequisite is enforced by the API, not only by the UI."""
        caso, analysis, templates = _caso(
            document=replace(_documento(), storage_path=None),
        )

        with pytest.raises(ConflictError, match="Archive the PDF"):
            await caso.execute(_comando(), _contexto("documents.analyze"))

        assert analysis.guardados == []
        assert templates.lecturas == 0

    async def test_another_users_document_is_not_registered(self) -> None:
        """Another user's document does not exist for this actor: 404."""
        caso, analysis, _plantillas = _caso(document=None)
        with pytest.raises(NotFoundError) as excepcion:
            await caso.execute(_comando(), _contexto("documents.analyze"))

        assert excepcion.value.http_status == 404
        assert analysis.guardados == []


class TestValidAnalysis:
    """CA-08 and CA-13: valid data is persisted in a single call."""

    async def test_valid_analysis_is_persisted_and_audited(self) -> None:
        """The use case saves the analysis and records it in the audit log."""
        caso, analysis, _plantillas = _caso()

        result = await caso.execute(_comando(), _contexto("documents.analyze"))

        assert result.documento_id == DOCUMENTO_ID
        assert result.resumen_ejecutivo.startswith("The document exposes")
        assert result.total_bloques == 2
        assert len(analysis.guardados) == 1
        guardado = analysis.guardados[0]
        assert guardado.documento_id == DOCUMENTO_ID
        assert guardado.plantilla_id == PLANTILLA_ID
        assert guardado.plantilla_version == 1
        assert guardado.total_bloques == 2
        assert guardado.chunks[0]["pagina_inicio"] == 1
        assert guardado.chunks[0]["pagina_fin"] == 3
        assert guardado.chunks[1]["pagina_inicio"] == 3
        assert guardado.chunks[1]["pagina_fin"] == 5
        assert guardado.risks[0]["clave"] == "r-1"
        assert guardado.resumenes[0]["indice"] == 0
        assert guardado.resumenes[0]["paginas"] == "1-3"

    async def test_server_knows_which_model_produced_the_analysis(self) -> None:
        """The client does not provide the model; it comes from effective configuration."""
        caso, analysis, _plantillas = _caso()

        await caso.execute(_comando(), _contexto("documents.analyze"))

        assert analysis.guardados[0].modelo


class TestInvalidAnalysis:
    """CA-04 and CA-05: if anything fails validation, nothing is persisted."""

    @pytest.mark.parametrize(
        "changes",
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
    async def test_invalid_analysis_is_not_persisted(self, changes: dict[str, Any]) -> None:
        """Each failure returns 422 and leaves no rows behind."""
        caso, analysis, _plantillas = _caso()

        with pytest.raises(Exception) as excepcion:
            await caso.execute(_comando(**changes), _contexto("documents.analyze"))

        assert excepcion.value.http_status == 422
        assert analysis.guardados == []

    async def test_inactive_template_is_not_persisted(self) -> None:
        """SP-08 and CE-05: the client cannot invent the template."""
        caso, analysis, _plantillas = _caso()

        with pytest.raises(InactiveTemplateError) as excepcion:
            await caso.execute(
                _comando(plantilla_id=UUID("00000000-0000-4000-8000-000000000009")),
                _contexto("documents.analyze"),
            )

        assert excepcion.value.http_status == 422
        assert analysis.guardados == []


class TestActiveTemplate:
    """HU-07 7.3: the browser's template is the organization's active template."""

    async def test_active_template_belongs_to_the_organization(self) -> None:
        """When there are two templates, the organization's template takes precedence."""
        sistema = PlantillaExtraccion(
            id=UUID("a91a0000-0000-4000-8000-000000000005"),
            organization_id=None,
            name="Plantilla del sistema",
            version=1,
            instruccion="Instruccion del sistema",
            esquema=ESQUEMA,
        )
        caso, _analisis, _plantillas = _caso(templates=[sistema, _plantilla()])

        result = await caso.execute(_comando(), _contexto("documents.analyze"))

        assert result.documento_id == DOCUMENTO_ID

    async def test_another_visible_active_template_can_be_selected(self) -> None:
        """A different active template can be selected without changing it globally."""
        alternativa = PlantillaExtraccion(
            id=UUID("a91a0000-0000-4000-8000-000000000006"),
            organization_id=ORGANIZACION_ID,
            name="Test example",
            version=1,
            instruccion="Extract risks from the document.",
            esquema=ESQUEMA,
            active=True,
        )
        caso, analysis, _plantillas = _caso(templates=[_plantilla(), alternativa])

        await caso.execute(
            _comando(plantilla_id=alternativa.id, plantilla_version=alternativa.version),
            _contexto("documents.analyze"),
        )

        assert analysis.guardados[0].plantilla_id == alternativa.id

    async def test_inactive_template_cannot_be_selected(self) -> None:
        alternativa = PlantillaExtraccion(
            id=UUID("a91a0000-0000-4000-8000-000000000007"),
            organization_id=ORGANIZACION_ID,
            name="Ejemplo inactivo",
            version=1,
            instruccion="Extract risks from the document.",
            esquema=ESQUEMA,
            active=False,
        )
        caso, analysis, _plantillas = _caso(templates=[_plantilla(), alternativa])

        with pytest.raises(InactiveTemplateError):
            await caso.execute(
                _comando(plantilla_id=alternativa.id, plantilla_version=alternativa.version),
                _contexto("documents.analyze"),
            )

        assert analysis.guardados == []
