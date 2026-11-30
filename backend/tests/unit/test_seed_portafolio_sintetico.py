from __future__ import annotations

import pytest
from scripts.seed_portafolio_sintetico import (
    HALLAZGOS,
    _bloques,
    _comprobar_supabase_local,
    _resumenes,
    _riesgos,
)


def test_el_fixture_transcribe_los_seis_hallazgos_y_no_inventa_confianza() -> None:
    riesgos = _riesgos("a" * 64)

    assert len(HALLAZGOS) == len(riesgos) == 6
    assert [riesgo["datos"]["codigo"] for riesgo in riesgos] == [
        "C.1",
        "C.2",
        "C.3",
        "C.4",
        "C.5",
        "C.6",
    ]
    assert [riesgo["datos"]["puntaje"] for riesgo in riesgos] == [
        9.1,
        8.1,
        7.4,
        5.9,
        4.8,
        2.7,
    ]
    assert all(riesgo["confianza"] is None for riesgo in riesgos)
    assert len({riesgo["clave"] for riesgo in riesgos}) == 6
    assert all(riesgo["datos"]["codigo"] != riesgo["clave"] for riesgo in riesgos)


def test_los_bloques_conservan_paginas_citas_y_resumenes_del_informe() -> None:
    riesgos = _riesgos("b" * 64)
    bloques = _bloques(riesgos)
    resumenes = _resumenes(bloques)

    assert [(b["pagina_inicio"], b["pagina_fin"]) for b in bloques] == [
        (1, 3),
        (4, 6),
        (7, 9),
        (10, 10),
    ]
    assert [r["evidencia"]["paginas"][0] for r in riesgos] == [4, 5, 6, 7, 8, 9]
    assert sum(len(b["datos_estructurados"]) for b in bloques) == 6
    assert len(resumenes) == len(bloques)
    assert "synthetic" in resumenes[0]["resumen"]


@pytest.mark.parametrize(
    "url",
    [
        "https://example.supabase.co",
        "http://127.0.0.1:54322",
        "http://localhost:54321/path",
    ],
)
def test_el_seeder_rechaza_destinos_que_no_son_supabase_local(url: str) -> None:
    with pytest.raises(RuntimeError, match="only writes to local Supabase"):
        _comprobar_supabase_local(url)


def test_el_seeder_acepta_la_url_local_del_stack() -> None:
    _comprobar_supabase_local("http://127.0.0.1:54321")
