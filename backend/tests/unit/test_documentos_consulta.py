"""Contratos de salida de la consulta de documentos (HU-09)."""

from __future__ import annotations

import pytest

from app.adapters.http.schemas.documentos import RiesgoResource
from app.adapters.supabase.documentos import _a_documento

pytestmark = pytest.mark.unit


def test_el_dto_del_riesgo_descarta_campos_internos() -> None:
    riesgo = RiesgoResource.model_validate(
        {
            "clave": "r-1",
            "titulo": "Hallazgo",
            "descripcion": "Descripcion verificable.",
            "datos": {"categoria": "operativo"},
            "evidencia": {"paginas": [1], "cita": "Cita literal"},
            "confianza": "alta",
            "usuario_id": "interno",
            "hash_sha256": "interno",
            "ruta_archivo": "interno",
        },
    )

    respuesta = riesgo.model_dump()
    assert respuesta["clave"] == "r-1"
    assert "usuario_id" not in respuesta
    assert "hash_sha256" not in respuesta
    assert "ruta_archivo" not in respuesta


def test_confianza_ausente_no_invalida_hallazgos_transcritos_manualmente() -> None:
    riesgo = RiesgoResource.model_validate(
        {
            "clave": "C.1",
            "titulo": "Broken authorization",
            "descripcion": "A synthetic finding.",
            "datos": {"codigo": "C.1"},
            "evidencia": {"paginas": [4], "cita": "Source quote"},
            "confianza": None,
        },
    )
    assert riesgo.confianza is None


def test_un_documento_sin_organizacion_se_mapea_como_personal() -> None:
    documento = _a_documento(
        {
            "id": "c7f420c7-1d7f-4e47-9548-773cff78e400",
            "usuario_id": "be1ea5bd-2ad9-4766-a2b9-7952ac31f923",
            "organizacion_id": None,
            "nombre_archivo": "personal.pdf",
            "hash_sha256": "a" * 64,
            "total_paginas": 1,
            "tamano_bytes": 1024,
        },
    )

    assert documento.organizacion_id is None
