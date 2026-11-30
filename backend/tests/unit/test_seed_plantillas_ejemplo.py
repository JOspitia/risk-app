"""El seeder de ejemplos usa solo campos presentes en el PDF de referencia."""

from __future__ import annotations

from scripts.seed_plantillas_ejemplo import PLANTILLAS, _esquema

from app.domain.services.validacion_esquema_plantilla import validar_esquema_plantilla


def test_hay_cinco_ejemplos_con_nombres_unicos_y_esquemas_validos() -> None:
    assert len(PLANTILLAS) == 5
    assert len({plantilla.nombre for plantilla in PLANTILLAS}) == 5

    for plantilla in PLANTILLAS:
        validar_esquema_plantilla(_esquema(plantilla))


def test_los_campos_son_los_del_resumen_de_hallazgos() -> None:
    campos = {campo for plantilla in PLANTILLAS for campo in plantilla.campos}

    assert campos == {
        "codigo",
        "titulo",
        "puntaje",
        "severidad",
        "descripcion",
        "recomendacion",
    }
