"""La comparacion entre dos analisis del mismo documento (HU-10, T2).

El reanálisis produce un analisis **nuevo** con la plantilla vigente, y el
anterior se conserva (CA-02). Esta es la logica que los compara: que
riesgos persisten, cuales son nuevos y cuales desaparecieron, y cuantos
campos de la plantilla se detectaron en cada uno (CA-07, CA-12).

**Es codigo puro**: no lee la base, no conoce HTTP y no depende de ningun
framework. Por eso vive en el dominio y se prueba sin dobles ni red.

**La clave es opaca.** Cada riesgo lleva una `clave` que genera el pipeline
y que **solo tiene sentido dentro del analisis que la produjo**
(`docs/CONTRATO-RESULTADO-ANALISIS.md`). Por eso el emparejamiento por
clave vale **dentro de un documento** y en ningun otro: comparar dos
documentos distintos es un error, no un diff (CA-13).

**El conteo de campos es un supuesto explicito** (S15): un campo esta
detectado si su clave aparece en `datos` con un valor distinto de `null` en
al menos un riesgo del analisis. PP-13 sigue abierta: los campos concretos
los define el cliente.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.domain.errors import ComparacionEntreDocumentosError


@dataclass(frozen=True)
class AnalisisComparable:
    """Un analisis, reducido a lo que la comparacion necesita.

    No es la entidad del analisis: es la proyeccion minima, para que la
    comparacion no dependa de como se persiste el resultado.
    """

    documento_id: UUID
    plantilla_id: UUID | None
    plantilla_version: int | None
    riesgos: list[dict[str, Any]]


@dataclass(frozen=True)
class RiesgoComparado:
    """Un riesgo de la comparacion.

    `datos_cambiaron` solo tiene sentido en los riesgos que persisten: en
    los nuevos y los desaparecidos no hay con que compararlos, y vale
    `False`.
    """

    clave: str
    titulo: str
    datos_cambiaron: bool


@dataclass(frozen=True)
class Comparacion:
    """El resultado de comparar dos analisis del mismo documento.

    `campos_perdidos` es la diferencia entre los campos detectados del
    analisis anterior y los del actual, y **nunca** es negativo: si el
    analisis nuevo detecto mas campos, no se perdio ninguno.
    """

    campos_anterior: int
    campos_actual: int
    campos_perdidos: int
    persisten: tuple[RiesgoComparado, ...]
    nuevos: tuple[RiesgoComparado, ...]
    desaparecidos: tuple[RiesgoComparado, ...]
    plantillas_distintas: bool


def contar_campos_detectados(riesgos: list[dict[str, Any]]) -> int:
    """Los campos de la plantilla que el analisis detecto (S15).

    Son las claves **distintas** de `datos` que aparecen con un valor
    distinto de `null` en al menos un riesgo. Un campo que todos los riesgos
    traen en `null` no se detecto: la plantilla lo pedia y el documento no
    lo tiene.
    """
    campos: set[str] = set()
    for riesgo in riesgos:
        datos = riesgo.get("datos")
        if not isinstance(datos, dict):
            continue
        for campo, valor in datos.items():
            if valor is not None:
                campos.add(campo)
    return len(campos)


def comparar_analisis(anterior: AnalisisComparable, actual: AnalisisComparable) -> Comparacion:
    """Compara el analisis anterior con el actual, del mismo documento.

    Los riesgos se emparejan por `clave` (CA-12). Los que estan en los dos
    analisis **persisten**; los que solo estan en el actual son **nuevos**;
    los que solo estan en el anterior **desaparecieron**.

    Si los dos analisis son de **documentos distintos**, la operacion no
    tiene sentido: la clave es opaca y no significa nada fuera del analisis
    que la produjo (CA-13).
    """
    if anterior.documento_id != actual.documento_id:
        raise ComparacionEntreDocumentosError()

    riesgos_anteriores = _por_clave(anterior.riesgos)
    riesgos_actuales = _por_clave(actual.riesgos)

    persisten: list[RiesgoComparado] = []
    for clave, riesgo_anterior in riesgos_anteriores.items():
        riesgo_actual = riesgos_actuales.get(clave)
        if riesgo_actual is None:
            continue
        persisten.append(
            RiesgoComparado(
                clave=clave,
                titulo=_titulo(riesgo_actual, riesgo_anterior),
                datos_cambiaron=_datos(riesgo_anterior) != _datos(riesgo_actual),
            )
        )

    nuevos = tuple(
        RiesgoComparado(clave=clave, titulo=_titulo(riesgo), datos_cambiaron=False)
        for clave, riesgo in riesgos_actuales.items()
        if clave not in riesgos_anteriores
    )
    desaparecidos = tuple(
        RiesgoComparado(clave=clave, titulo=_titulo(riesgo), datos_cambiaron=False)
        for clave, riesgo in riesgos_anteriores.items()
        if clave not in riesgos_actuales
    )

    campos_anterior = contar_campos_detectados(anterior.riesgos)
    campos_actual = contar_campos_detectados(actual.riesgos)

    return Comparacion(
        campos_anterior=campos_anterior,
        campos_actual=campos_actual,
        campos_perdidos=max(0, campos_anterior - campos_actual),
        persisten=tuple(persisten),
        nuevos=nuevos,
        desaparecidos=desaparecidos,
        plantillas_distintas=(
            anterior.plantilla_id != actual.plantilla_id
            or anterior.plantilla_version != actual.plantilla_version
        ),
    )


def _por_clave(riesgos: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Los riesgos del analisis, indexados por su clave.

    El contrato del resultado garantiza que las claves son unicas dentro
    de un analisis; si alguma se repite, gana la **primera**: el orden del
    analisis es el orden en que los riesgos aparecieron.
    """
    indexados: dict[str, dict[str, Any]] = {}
    for riesgo in riesgos:
        clave = str(riesgo.get("clave") or "")
        if not clave or clave in indexados:
            continue
        indexados[clave] = riesgo
    return indexados


def _titulo(riesgo: dict[str, Any], respaldo: dict[str, Any] | None = None) -> str:
    """El titulo del riesgo, con el del otro analisis como respaldo."""
    titulo = str(riesgo.get("titulo") or "")
    if titulo:
        return titulo
    return str((respaldo or {}).get("titulo") or "")


def _datos(riesgo: dict[str, Any]) -> dict[str, Any]:
    """Los `datos` del riesgo: los campos que define la plantilla."""
    datos = riesgo.get("datos")
    return dict(datos) if isinstance(datos, dict) else {}
