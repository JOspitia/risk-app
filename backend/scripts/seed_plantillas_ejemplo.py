"""Seeds five example templates to exercise HU-11.

The templates are created in the given organization and never overwrite a
version that already exists. The content comes from the findings summary of
the example PDF.

To activate an example template you must pass `--activar`. That option
deactivates the active templates of the organization and leaves only the
chosen one active: the change affects the new analyses, never the historical
ones.

Usage from `backend/`::

    uv run python -m scripts.seed_plantillas_ejemplo --organizacion-id <UUID>
    uv run python -m scripts.seed_plantillas_ejemplo --organizacion-id <UUID> --activar
    uv run python -m scripts.seed_plantillas_ejemplo --organizacion-id <UUID> --activar \\
      --plantilla-activa "Finding remediation"
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from uuid import UUID, uuid5

import httpx

from app.config import obtener_config

NAMESPACE_PLANTILLAS_EJEMPLO = UUID("9a4860fa-9c0a-4a3c-a5d3-843be49c2fe1")
NOMBRE_ACTIVO_POR_DEFECTO = "Vulnerability report v1"


@dataclass(frozen=True)
class PlantillaEjemplo:
    nombre: str
    campos: tuple[str, ...]
    descripcion: str


PLANTILLAS = (
    PlantillaEjemplo(
        "Vulnerability report v1",
        ("codigo", "titulo", "puntaje", "severidad", "descripcion", "recomendacion"),
        "Summary of findings with score, severity, description, and mitigation.",
    ),
    PlantillaEjemplo(
        "Prioritized vulnerability summary",
        ("codigo", "titulo", "puntaje", "severidad"),
        "Identify and prioritize findings using their reported score and severity.",
    ),
    PlantillaEjemplo(
        "Mitigation recommendations",
        ("codigo", "titulo", "descripcion", "recomendacion"),
        "Finding description and mitigation recommendation stated in the document.",
    ),
    PlantillaEjemplo(
        "Finding description and severity",
        ("codigo", "titulo", "severidad", "descripcion"),
        "Summary of impact and severity as stated in the source.",
    ),
    PlantillaEjemplo(
        "Finding score and mitigation",
        ("codigo", "titulo", "puntaje", "recomendacion"),
        "Reported score and mitigation measure associated with the finding.",
    ),
)

DESCRIPCIONES_CAMPOS = {
    "codigo": "Finding identifier as shown in the document.",
    "titulo": "Finding title.",
    "puntaje": "Reported finding score; do not calculate or infer.",
    "severidad": "Reported severity; do not infer it from the score.",
    "descripcion": "Finding description stated in the source.",
    "recomendacion": "Recommendation or mitigation stated in the source.",
}

INSTRUCCION = (
    "Extract one object for each security finding. Preserve values exactly as they appear "
    "in the document; do not infer severity or scores, fill missing data, or invent "
    "recommendations. Use null when a field is absent."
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
        _comprobar(respuesta, "Could not retrieve the organization")
        organizaciones = respuesta.json()
        if len(organizaciones) != 1:
            identificador = (
                str(organizacion_id) if organizacion_id is not None else repr(organizacion)
            )
            raise RuntimeError(
                f"Expected one organization with identifier/name {identificador}; "
                f"found {len(organizaciones)}. No templates were written."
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
            _comprobar(existente, f"Could not check {ejemplo.nombre}")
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
            _comprobar(insertada, f"Could not seed {ejemplo.nombre}")
            creadas.append(ejemplo.nombre)

        if activar:
            if nombre_activo not in ids:
                raise ValueError(f"The active template must be one of: {', '.join(ids)}")
            desactivadas = cliente.patch(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**cabeceras, "Prefer": "return=minimal"},
                params={"organizacion_id": f"eq.{organizacion_id}", "activa": "eq.true"},
                json={"activa": False},
            )
            _comprobar(desactivadas, "Could not deactivate the previous templates")
            activada = cliente.patch(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**cabeceras, "Prefer": "return=minimal"},
                params={"id": f"eq.{ids[nombre_activo]}"},
                json={"activa": True},
            )
            _comprobar(activada, "Could not activate the example template")

    return creadas


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    grupo_organizacion = parser.add_mutually_exclusive_group(required=True)
    grupo_organizacion.add_argument(
        "--organizacion",
        help="Exact, unique organization name",
    )
    grupo_organizacion.add_argument("--organizacion-id", type=UUID, help="UUID de la organizacion")
    parser.add_argument(
        "--activar",
        action="store_true",
        help="Activate only the selected example template for new analyses",
    )
    parser.add_argument(
        "--plantilla-activa",
        default=NOMBRE_ACTIVO_POR_DEFECTO,
        help=f"Template to activate (default: {NOMBRE_ACTIVO_POR_DEFECTO})",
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

    print(f"New templates: {len(creadas)}")
    for nombre in creadas:
        print(f"- {nombre}")
    if argumentos.activar:
        print(f"Template active for new analyses: {argumentos.plantilla_activa}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
