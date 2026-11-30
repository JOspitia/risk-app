"""Siembra cinco plantillas de ejemplo para probar HU-11.

Las plantillas se crean en la organizacion indicada y no sobrescriben una
version que ya exista. El contenido se deriva del resumen de hallazgos del
PDF de ejemplo.

Para activar una plantilla de ejemplo se debe pasar `--activar`. Esa opcion
desactiva las plantillas activas de la organizacion y deja activa solo la
elegida: el cambio afecta los analisis nuevos, nunca los historicos.

Uso desde `backend/`::

    uv run python -m scripts.seed_plantillas_ejemplo --organizacion-id <UUID>
    uv run python -m scripts.seed_plantillas_ejemplo --organizacion-id <UUID> --activar
    uv run python -m scripts.seed_plantillas_ejemplo --organizacion-id <UUID> --activar \\
      --plantilla-activa "Mitigacion de hallazgos"
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from uuid import UUID, uuid5

import httpx

from app.config import obtener_config

NAMESPACE_PLANTILLAS_EJEMPLO = UUID("9a4860fa-9c0a-4a3c-a5d3-843be49c2fe1")
NOMBRE_ACTIVO_POR_DEFECTO = "Informe de vulnerabilidades v1"


@dataclass(frozen=True)
class PlantillaEjemplo:
    nombre: str
    campos: tuple[str, ...]
    descripcion: str


PLANTILLAS = (
    PlantillaEjemplo(
        "Informe de vulnerabilidades v1",
        ("codigo", "titulo", "puntaje", "severidad", "descripcion", "recomendacion"),
        "Resumen de hallazgos con puntuacion, severidad, descripcion y mitigacion.",
    ),
    PlantillaEjemplo(
        "Resumen priorizado de vulnerabilidades",
        ("codigo", "titulo", "puntaje", "severidad"),
        "Identificacion y priorizacion de hallazgos mediante su puntaje y severidad reportados.",
    ),
    PlantillaEjemplo(
        "Recomendaciones de mitigacion",
        ("codigo", "titulo", "descripcion", "recomendacion"),
        "Descripcion del hallazgo y recomendacion de mitigacion indicada en el documento.",
    ),
    PlantillaEjemplo(
        "Descripcion y severidad de hallazgos",
        ("codigo", "titulo", "severidad", "descripcion"),
        "Resumen del impacto y severidad tal como aparecen en la fuente.",
    ),
    PlantillaEjemplo(
        "Puntaje y mitigacion de hallazgos",
        ("codigo", "titulo", "puntaje", "recomendacion"),
        "Puntaje reportado y medida de mitigacion asociada al hallazgo.",
    ),
)

DESCRIPCIONES_CAMPOS = {
    "codigo": "Identificador del hallazgo tal como aparece en el documento.",
    "titulo": "Titulo del hallazgo.",
    "puntaje": "Puntaje reportado para el hallazgo; no calcular ni inferir.",
    "severidad": "Severidad reportada; no inferirla del puntaje.",
    "descripcion": "Descripcion del hallazgo indicada en la fuente.",
    "recomendacion": "Recomendacion o mitigacion indicada en la fuente.",
}

INSTRUCCION = (
    "Extrae un objeto por cada hallazgo de seguridad encontrado. Conserva los valores "
    "tal como aparecen en el documento; no infieras severidad ni puntajes, no completes "
    "datos ausentes y no inventes recomendaciones. Si un campo no aparece, usa null."
)


def _esquema(plantilla: PlantillaEjemplo) -> dict[str, object]:
    return {
        "type": "object",
        "properties": {
            campo: {
                "type": ["number", "null"] if campo == "puntaje" else ["string", "null"],
                "description": DESCRIPCIONES_CAMPOS[campo],
            }
            for campo in plantilla.campos
        },
        "required": [],
        "additionalProperties": False,
    }


def _cabeceras(llave: str) -> dict[str, str]:
    return {
        "apikey": llave,
        "Authorization": f"Bearer {llave}",
        "Content-Type": "application/json",
    }


def _comprobar(respuesta: httpx.Response, operacion: str) -> None:
    if not respuesta.is_success:
        raise RuntimeError(f"{operacion}: HTTP {respuesta.status_code} {respuesta.text}")


def ejecutar(
    organizacion: str | None,
    organizacion_id: UUID | None,
    activar: bool,
    nombre_activo: str,
) -> list[str]:
    config = obtener_config()
    url = config.supabase_url.rstrip("/")
    cabeceras = _cabeceras(config.supabase_service_role_key)
    creadas: list[str] = []

    with httpx.Client(timeout=30.0) as cliente:
        filtros = (
            {"select": "id", "id": f"eq.{organizacion_id}"}
            if organizacion_id is not None
            else {"select": "id", "nombre": f"eq.{organizacion}"}
        )
        respuesta = cliente.get(
            f"{url}/rest/v1/organizaciones",
            headers=cabeceras,
            params=filtros,
        )
        _comprobar(respuesta, "No se pudo consultar la organizacion")
        organizaciones = respuesta.json()
        if len(organizaciones) != 1:
            identificador = (
                str(organizacion_id) if organizacion_id is not None else repr(organizacion)
            )
            raise RuntimeError(
                f"Se esperaba una organizacion con identificador/nombre {identificador}; "
                f"se encontraron {len(organizaciones)}. No se escribieron plantillas."
            )
        organizacion_id = str(organizaciones[0]["id"])

        ids: dict[str, str] = {}
        for ejemplo in PLANTILLAS:
            plantilla_id = str(
                uuid5(NAMESPACE_PLANTILLAS_EJEMPLO, f"{organizacion_id}:{ejemplo.nombre}")
            )
            ids[ejemplo.nombre] = plantilla_id
            existente = cliente.get(
                f"{url}/rest/v1/plantillas_extraccion",
                headers=cabeceras,
                params={"select": "id", "id": f"eq.{plantilla_id}"},
            )
            _comprobar(existente, f"No se pudo comprobar {ejemplo.nombre}")
            if existente.json():
                continue

            fila = {
                "id": plantilla_id,
                "organizacion_id": organizacion_id,
                "nombre": ejemplo.nombre,
                "version": 1,
                "esquema": _esquema(ejemplo),
                "instruccion": f"{INSTRUCCION} {ejemplo.descripcion}",
                "activa": False,
            }
            insertada = cliente.post(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**cabeceras, "Prefer": "return=minimal"},
                json=fila,
            )
            _comprobar(insertada, f"No se pudo sembrar {ejemplo.nombre}")
            creadas.append(ejemplo.nombre)

        if activar:
            if nombre_activo not in ids:
                raise ValueError(f"La plantilla activa debe ser una de: {', '.join(ids)}")
            desactivadas = cliente.patch(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**cabeceras, "Prefer": "return=minimal"},
                params={"organizacion_id": f"eq.{organizacion_id}", "activa": "eq.true"},
                json={"activa": False},
            )
            _comprobar(desactivadas, "No se pudieron desactivar las plantillas anteriores")
            activada = cliente.patch(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**cabeceras, "Prefer": "return=minimal"},
                params={"id": f"eq.{ids[nombre_activo]}"},
                json={"activa": True},
            )
            _comprobar(activada, "No se pudo activar la plantilla de ejemplo")

    return creadas


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    grupo_organizacion = parser.add_mutually_exclusive_group(required=True)
    grupo_organizacion.add_argument(
        "--organizacion",
        help="Nombre exacto y unico de la organizacion",
    )
    grupo_organizacion.add_argument("--organizacion-id", type=UUID, help="UUID de la organizacion")
    parser.add_argument(
        "--activar",
        action="store_true",
        help="Deja activa solo la plantilla de ejemplo elegida para analisis nuevos",
    )
    parser.add_argument(
        "--plantilla-activa",
        default=NOMBRE_ACTIVO_POR_DEFECTO,
        help=f"Nombre a activar (por defecto: {NOMBRE_ACTIVO_POR_DEFECTO})",
    )
    argumentos = parser.parse_args()
    try:
        creadas = ejecutar(
            argumentos.organizacion,
            argumentos.organizacion_id,
            argumentos.activar,
            argumentos.plantilla_activa,
        )
    except (httpx.HTTPError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"Plantillas nuevas: {len(creadas)}")
    for nombre in creadas:
        print(f"- {nombre}")
    if argumentos.activar:
        print(f"Plantilla activa para analisis nuevos: {argumentos.plantilla_activa}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
