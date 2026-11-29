import json
from pathlib import Path

import pytest

from app.domain.errors import (
    SolapamientoInvalidoError,
    ValidacionError,
    VentanaDeContextoInsuficienteError,
)
from app.domain.services.chunking import rangos_de_paginas

pytestmark = pytest.mark.unit

CASOS = json.loads(
    (Path(__file__).parents[3] / "shared" / "chunking-casos.json").read_text(encoding="utf-8"),
)


@pytest.mark.parametrize("caso", CASOS, ids=lambda caso: caso["nombre"])
def test_rangos_coinciden_con_los_casos_dorados(caso: dict[str, object]) -> None:
    rangos = rangos_de_paginas(
        int(caso["total_paginas"]),
        int(caso["paginas_por_bloque"]),
        int(caso["solapamiento"]),
    )
    assert [list(rango) for rango in rangos] == caso["rangos"]


@pytest.mark.parametrize(
    ("paginas", "bloque", "overlap", "error_esperado"),
    [
        (0, 3, 1, ValidacionError),
        (2, 0, 0, VentanaDeContextoInsuficienteError),
        (4, 3, 3, SolapamientoInvalidoError),
        (4, 3, -1, SolapamientoInvalidoError),
    ],
)
def test_rechaza_configuracion_imposible(
    paginas: int,
    bloque: int,
    overlap: int,
    error_esperado: type[Exception],
) -> None:
    """Cada configuracion imposible tiene su error de dominio (EC-05)."""
    with pytest.raises(error_esperado):
        rangos_de_paginas(paginas, bloque, overlap)


def test_el_error_de_ventana_insuficiente_es_422() -> None:
    """EC-05: no es un error de formato, es de configuracion."""
    with pytest.raises(VentanaDeContextoInsuficienteError) as excepcion:
        rangos_de_paginas(2, 0, 0)

    assert excepcion.value.status_http == 422
    assert excepcion.value.codigo == "ventana_de_contexto_insuficiente"
