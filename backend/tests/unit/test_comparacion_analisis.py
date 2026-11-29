"""La comparacion pura de dos analisis del mismo documento (HU-10, T2).

La comparacion es **codigo puro**: no lee la base, no conoce HTTP y no
depende de ningun framework. Por eso se prueba aqui, sin dobles y sin red.

| Prueba | Cubre |
|---|---|
| `test_los_riesgos_se_emparejan_por_clave` | CA-12 |
| `test_un_riesgo_persistente_dice_si_cambio_su_datos` | CA-12 |
| `test_los_campos_detectados_son_las_claves_con_valor` | S15 |
| `test_los_campos_perdidos_son_la_diferencia` | CA-07 |
| `test_plantillas_distintas_se_reportan` | CA-12 |
| `test_no_se_comparan_dos_documentos_distintos` | CA-13 |
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.domain.errors import ComparacionEntreDocumentosError
from app.domain.services.comparacion_analisis import (
    AnalisisComparable,
    comparar_analisis,
    contar_campos_detectados,
)

DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000002")
OTRO_DOCUMENTO_ID = UUID("d81a0000-0000-4000-8000-000000000009")
PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000003")
OTRA_PLANTILLA_ID = UUID("e91a0000-0000-4000-8000-000000000008")


def _riesgo(clave: str, titulo: str = "Manejo de credenciales", **datos: Any) -> dict[str, Any]:
    """Un riesgo con la forma del contrato del resultado."""
    return {
        "clave": clave,
        "titulo": titulo,
        "descripcion": "Las credenciales aparecen en texto plano.",
        "datos": dict(datos),
        "evidencia": {"paginas": [2], "cita": "Las claves en texto plano."},
        "confianza": "alta",
    }


def _analisis(
    riesgos: list[dict[str, Any]],
    *,
    documento_id: UUID = DOCUMENTO_ID,
    plantilla_id: UUID = PLANTILLA_ID,
    plantilla_version: int = 1,
) -> AnalisisComparable:
    """Un analisis reducido a lo que la comparacion necesita."""
    return AnalisisComparable(
        documento_id=documento_id,
        plantilla_id=plantilla_id,
        plantilla_version=plantilla_version,
        riesgos=riesgos,
    )


class TestEmparejamientoPorClave:
    """CA-12: la comparacion es por riesgo, no solo un conteo."""

    def test_los_riesgos_se_emparejan_por_clave(self) -> None:
        """`r-a` y `r-b` persisten, `r-c` es nuevo y `r-d` desaparecio."""
        anterior = _analisis([_riesgo("r-a"), _riesgo("r-b"), _riesgo("r-d")])
        actual = _analisis([_riesgo("r-a"), _riesgo("r-b"), _riesgo("r-c")])

        comparacion = comparar_analisis(anterior, actual)

        assert [riesgo.clave for riesgo in comparacion.persisten] == ["r-a", "r-b"]
        assert [riesgo.clave for riesgo in comparacion.nuevos] == ["r-c"]
        assert [riesgo.clave for riesgo in comparacion.desaparecidos] == ["r-d"]

    def test_un_riesgo_persistente_dice_si_cambio_su_datos(self) -> None:
        """`datos_cambiaron` compara el contenido de `datos`, no la clave."""
        anterior = _analisis([_riesgo("r-a", severidad="Alta")])
        actual = _analisis([_riesgo("r-a", severidad="Baja")])

        comparacion = comparar_analisis(anterior, actual)

        assert len(comparacion.persisten) == 1
        assert comparacion.persisten[0].datos_cambiaron is True

    def test_un_riesgo_igual_no_reporta_cambio_de_datos(self) -> None:
        """El mismo riesgo con los mismos datos no es un cambio."""
        anterior = _analisis([_riesgo("r-a", severidad="Alta")])
        actual = _analisis([_riesgo("r-a", severidad="Alta")])

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.persisten[0].datos_cambiaron is False

    def test_el_titulo_del_riesgo_persistente_es_el_del_analisis_actual(self) -> None:
        """El titulo identifica el riesgo en su estado vigente."""
        anterior = _analisis([_riesgo("r-a", titulo="Titulo viejo")])
        actual = _analisis([_riesgo("r-a", titulo="Titulo nuevo")])

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.persisten[0].titulo == "Titulo nuevo"


class TestCamposDetectados:
    """S15: los campos detectados son las claves de `datos` con valor."""

    def test_los_campos_detectados_son_las_claves_con_valor(self) -> None:
        """Una clave sin valor (`null`) no cuenta: el campo no se detecto."""
        riesgos = [
            _riesgo("r-a", severidad="Alta", categoria="Seguridad"),
            _riesgo("r-b", severidad=None, categoria="Seguridad"),
            _riesgo("r-c", severidad="Baja"),
        ]

        assert contar_campos_detectados(riesgos) == 2

    def test_un_analisis_sin_riesgos_no_tiene_campos_detectados(self) -> None:
        """Sin riesgos no hay campos: el conteo es cero, no un error."""
        assert contar_campos_detectados([]) == 0

    def test_los_campos_perdidos_son_la_diferencia(self) -> None:
        """`campos_perdidos` es lo que el analisis nuevo tiene de menos."""
        anterior = _analisis(
            [
                _riesgo("r-a", severidad="Alta", categoria="Seguridad", impacto="Alto"),
                _riesgo("r-b", severidad="Baja", categoria="Proceso"),
            ]
        )
        actual = _analisis([_riesgo("r-a", severidad="Alta", categoria="Seguridad")])

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.campos_anterior == 3
        assert comparacion.campos_actual == 2
        assert comparacion.campos_perdidos == 1

    def test_un_analisis_nuevo_con_mas_campos_no_reporta_campos_perdidos(self) -> None:
        """EC-04: si el resultado nuevo trae mas campos, no hay nada perdido."""
        anterior = _analisis([_riesgo("r-a", severidad="Alta")])
        actual = _analisis([_riesgo("r-a", severidad="Alta", categoria="Seguridad")])

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.campos_perdidos == 0


class TestPlantillasDistintas:
    """CA-12: si las plantillas son distintas, la comparacion lo advierte."""

    def test_plantillas_distintas_se_reportan(self) -> None:
        """Cambia el id de la plantilla: los criterios de extraccion cambian."""
        anterior = _analisis([_riesgo("r-a")], plantilla_id=PLANTILLA_ID)
        actual = _analisis([_riesgo("r-a")], plantilla_id=OTRA_PLANTILLA_ID)

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.plantillas_distintas is True

    def test_cambiar_solo_la_version_tambien_es_otra_plantilla(self) -> None:
        """La version es parte de la plantilla: una version nueva es otra."""
        anterior = _analisis([_riesgo("r-a")], plantilla_version=1)
        actual = _analisis([_riesgo("r-a")], plantilla_version=2)

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.plantillas_distintas is True

    def test_la_misma_plantilla_no_se_reporta_como_distinta(self) -> None:
        """Misma plantilla, misma version: nada que advertir."""
        anterior = _analisis([_riesgo("r-a")])
        actual = _analisis([_riesgo("r-a")])

        comparacion = comparar_analisis(anterior, actual)

        assert comparacion.plantillas_distintas is False


class TestClaveEntreDocumentos:
    """CA-13: la clave es opaca y solo tiene sentido dentro de su analisis."""

    def test_no_se_comparan_dos_documentos_distintos(self) -> None:
        """Comparar analisis de dos documentos es un error, no un diff."""
        anterior = _analisis([_riesgo("r-a")], documento_id=DOCUMENTO_ID)
        actual = _analisis([_riesgo("r-a")], documento_id=OTRO_DOCUMENTO_ID)

        with pytest.raises(ComparacionEntreDocumentosError) as excepcion:
            comparar_analisis(anterior, actual)

        assert excepcion.value.status_http == 422
        assert excepcion.value.codigo == "comparacion_entre_documentos"
