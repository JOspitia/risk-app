"""Troceado determinista por rangos de pagina, compartido por contrato con TypeScript.

La funcion es la **autoridad** del numero de bloques y de los rangos que se
esperan: el backend la usa para exigir que lo que llega del navegador
coincida bloque por bloque (CA-02 y SP-07 de la HU-07).

Los fallos son de **configuracion**, no del documento que se procesa: el
tamano de bloque y el solapamiento los decide el equipo, no el cliente
(EC-05).
"""

from __future__ import annotations

from app.domain.errors import (
    SolapamientoInvalidoError,
    ValidacionError,
    VentanaDeContextoInsuficienteError,
)


def rangos_de_paginas(
    total_paginas: int,
    paginas_por_bloque: int,
    solapamiento: int,
) -> list[tuple[int, int]]:
    """Devuelve rangos 1-based inclusivos, sin huecos y con overlap controlado."""
    if total_paginas < 1:
        raise ValidacionError("El documento debe tener al menos una pagina")
    if paginas_por_bloque < 1:
        raise VentanaDeContextoInsuficienteError(
            "El tamano de bloque debe ser positivo: la ventana de contexto no "
            "permite ni una pagina por bloque"
        )
    if solapamiento < 0 or solapamiento >= paginas_por_bloque:
        raise SolapamientoInvalidoError(
            f"El solapamiento debe estar entre 0 y {paginas_por_bloque - 1} paginas, "
            "segun el tamano de bloque derivado"
        )

    rangos: list[tuple[int, int]] = []
    inicio = 1
    while inicio <= total_paginas:
        fin = min(inicio + paginas_por_bloque - 1, total_paginas)
        rangos.append((inicio, fin))
        if fin == total_paginas:
            break
        inicio = fin - solapamiento + 1
    return rangos
