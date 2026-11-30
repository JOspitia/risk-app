"""Seed a local demo analysis from the synthetic PDF.

The script does not run an LLM: it transcribes the six findings published in
the document and creates the document, the blocks, the analysis and the
risks, to validate the portfolio screens. It only writes against the local
Supabase. It deletes no rows and does not replace the management fields if
it is run again.

Uso desde ``backend/``::

    uv run python -m scripts.seed_portafolio_sintetico
    uv run python -m scripts.seed_portafolio_sintetico --correo administrator@example.test
    uv run python -m scripts.seed_portafolio_sintetico --pdf <ruta-al-pdf>
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse
from uuid import UUID, uuid5

import httpx

from app.config import obtener_config

RAIZ = Path(__file__).resolve().parents[2]
PDF_POR_DEFECTO = RAIZ / "odd" / "tasks" / "docs" / "Informe_Sintetico_de_Vulnerabilidades.pdf"
ESPACIO_NOMBRES = UUID("e71845a2-9f47-4811-b2da-064b8292f60c")
NOMBRE_DOCUMENTO = "Informe_Sintetico_de_Vulnerabilidades.pdf"
SERVICIO_DEMO = "Synthetic web application"
VERSION_DEMO = "1.0"
REPORTE_DEMO = "Synthetic vulnerability assessment"
VENCIMIENTO_DEMO = date(2026, 12, 12)
TOTAL_PAGINAS = 10


@dataclass(frozen=True)
class Hallazgo:
    codigo: str
    titulo: str
    puntaje: float
    severidad: str
    descripcion: str
    recomendacion: str
    pagina_evidencia: int
    cita: str


# Transcription of the table on page 3 and of the description of each finding on
# pages 4 to 9. The scores and severities are the ones the PDF prints; its
# appendix states explicitly that the scale is synthetic and not approved.
HALLAZGOS = (
    Hallazgo(
        "C.1",
        "Broken object-level authorization in invoice API",
        9.1,
        "Critical",
        "A user could access another tenant's invoice metadata by changing a record identifier.",
        "Enforce server-side tenant ownership checks for every object request.",
        4,
        "The scenario assumes that an authenticated user can substitute a different identifier and "
        "receive metadata belonging to another tenant because the service does not verify that the "
        "requested invoice belongs to the caller's tenant.",
    ),
    Hallazgo(
        "C.2",
        "Password-reset tokens not invalidated after use",
        8.1,
        "High",
        "A reset token remains valid for a short period after a successful password change.",
        "Make reset tokens single-use, short-lived, and revoked on password change.",
        5,
        "The scenario assumes that a password-reset token remains cryptographically valid for "
        "several minutes after a successful reset.",
    ),
    Hallazgo(
        "C.3",
        "Administrative export lacks role enforcement",
        7.4,
        "High",
        "An authenticated basic user can request an administrative export function.",
        "Use deny-by-default authorization and require an explicit export-admin permission.",
        6,
        "The fictional scenario assumes that a basic analyst role can invoke the function and "
        "generate a broad report.",
    ),
    Hallazgo(
        "C.4",
        "Secrets stored in CI variables with excessive scope",
        5.9,
        "Moderate",
        "A build token is available to more pipelines than required.",
        "Replace shared tokens with short-lived, repository-scoped credentials.",
        7,
        "A long-lived build token is modeled as an organization-wide CI variable available to "
        "unrelated build jobs.",
    ),
    Hallazgo(
        "C.5",
        "Container image runs as root",
        4.8,
        "Moderate",
        "The application process uses the root user inside its container.",
        "Run as a dedicated non-root user and enforce runtime securityContext controls.",
        8,
        "The image does not declare a USER instruction, and the sample deployment lacks "
        "runAsNonRoot and allowPrivilegeEscalation controls.",
    ),
    Hallazgo(
        "C.6",
        "Verbose error responses disclose implementation detail",
        2.7,
        "Low",
        "Unhandled errors reveal internal class names and package paths.",
        "Return generic client errors and retain detailed diagnostics in protected logs.",
        9,
        "Malformed requests return detailed exception messages containing internal package names, "
        "method signatures, and framework version strings.",
    ),
)


def _uuid(nombre: str) -> str:
    return str(uuid5(ESPACIO_NOMBRES, nombre))


def _riesgos(pdf_hash: str) -> list[dict[str, Any]]:
    return [
        {
            # This key is a stable technical identity for the fixture; the visible
            # code C.1-C.6 stays as the business data extracted from the PDF.
            "clave": _uuid(f"{pdf_hash}:{hallazgo.codigo}"),
            "titulo": hallazgo.titulo,
            "descripcion": hallazgo.descripcion,
            "datos": {
                "codigo": hallazgo.codigo,
                "puntaje": hallazgo.puntaje,
                "severidad": hallazgo.severidad,
                "recomendacion": hallazgo.recomendacion,
            },
            "evidencia": {
                "paginas": [hallazgo.pagina_evidencia],
                "cita": hallazgo.cita,
            },
            # The PDF does not report the confidence of an LLM; it is not invented.
            "confianza": None,
        }
        for hallazgo in HALLAZGOS
    ]


def _bloques(riesgos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    por_codigo = {
        str(riesgo["datos"]["codigo"]): riesgo
        for riesgo in riesgos
        if isinstance(riesgo.get("datos"), dict)
    }
    grupos: tuple[tuple[int, int, str, list[str]], ...] = (
        (1, 3, "Cover, scope, and summary of the six synthetic findings.", []),
        (
            4,
            6,
            "Illustrative details for C.1-C.3: authorization, password reset, and export.",
            ["C.1", "C.2", "C.3"],
        ),
        (
            7,
            9,
            "Illustrative details for C.4-C.6: CI secret scope, running as root, and "
            "verbose errors.",
            ["C.4", "C.5", "C.6"],
        ),
        (10, 10, "The appendix states that the scale and all findings are synthetic.", []),
    )
    return [
        {
            "indice": indice,
            "pagina_inicio": inicio,
            "pagina_fin": fin,
            "resumen": resumen,
            "datos_estructurados": [por_codigo[codigo] for codigo in codigos],
        }
        for indice, (inicio, fin, resumen, codigos) in enumerate(grupos)
    ]


def _resumenes(bloques: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "indice": int(bloque["indice"]),
            "paginas": f"{bloque['pagina_inicio']}-{bloque['pagina_fin']}",
            "resumen": str(bloque["resumen"]),
            "datos": bloque["datos_estructurados"],
        }
        for bloque in bloques
    ]


def _cabeceras(llave: str) -> dict[str, str]:
    return {
        "apikey": llave,
        "Authorization": f"Bearer {llave}",
        "Content-Type": "application/json",
    }


def _comprobar(respuesta: httpx.Response, operacion: str) -> None:
    if not respuesta.is_success:
        raise RuntimeError(f"{operacion}: HTTP {respuesta.status_code} {respuesta.text[:500]}")


def _comprobar_supabase_local(url: str) -> None:
    parsed = urlparse(url)
    if (
        parsed.hostname not in {"127.0.0.1", "localhost", "host.docker.internal"}
        or parsed.port != 54321
        or parsed.path not in {"", "/"}
    ):
        raise RuntimeError(
            "This seeder only writes to local Supabase (localhost, port 54321). "
            "Check SUPABASE_URL; no data was changed."
        )


def ejecutar(pdf: Path, correo: str, simulacion: bool = False) -> str:
    if not pdf.is_file():
        raise FileNotFoundError(
            f"PDF not found: {pdf}. Pass a path with --pdf. The original file is not modified."
        )

    config = obtener_config()
    _comprobar_supabase_local(config.supabase_url)
    contenido_pdf = pdf.read_bytes()
    pdf_hash = hashlib.sha256(contenido_pdf).hexdigest()
    url = config.supabase_url.rstrip("/")
    cabeceras = _cabeceras(config.supabase_service_role_key)

    with httpx.Client(timeout=60.0) as cliente:
        respuesta = cliente.get(
            f"{url}/rest/v1/perfiles",
            headers=cabeceras,
            params={
                "select": "id,organizacion_id,rol,nombres,apellido_1,apellido_2,correo",
                "correo": f"eq.{correo}",
                "activo": "eq.true",
                "eliminado_en": "is.null",
            },
        )
        _comprobar(respuesta, "Could not retrieve the profile")
        perfiles = respuesta.json()
        if len(perfiles) != 1:
            raise RuntimeError(
                f"Expected one active profile for {correo!r}; found {len(perfiles)}."
            )
        perfil = perfiles[0]
        usuario_id = str(perfil["id"])
        organizacion_id = perfil.get("organizacion_id")
        rol = str(perfil["rol"])
        if not organizacion_id:
            membresias = cliente.get(
                f"{url}/rest/v1/organizaciones_miembros",
                headers=cabeceras,
                params={
                    "select": "organizacion_id,rol",
                    "usuario_id": f"eq.{usuario_id}",
                    "order": "creado_en.asc",
                    "limit": "1",
                },
            )
            _comprobar(membresias, "Could not retrieve the profile membership")
            if not membresias.json():
                raise RuntimeError(
                    f"Profile {correo!r} has no active organization or current membership."
                )
            membresia = membresias.json()[0]
            organizacion_id = membresia["organizacion_id"]
            rol = str(membresia["rol"])
        organizacion_id = str(organizacion_id)

        documento_id = _uuid(f"documento:{usuario_id}:{pdf_hash}")
        analisis_id = _uuid(f"analisis:{documento_id}")
        trabajo_id = _uuid(f"trabajo:{documento_id}")
        plantilla_legada_id = _uuid(f"plantilla:{organizacion_id}:portafolio-sintetico")
        ruta_archivo = f"{organizacion_id}/{usuario_id}/{documento_id}.pdf"
        riesgos = _riesgos(pdf_hash)
        bloques = _bloques(riesgos)
        ahora = datetime.now(UTC).isoformat()

        if simulacion:
            print(f"PDF: {pdf}")
            print(f"Propietario: {correo} ({rol})")
            print(f"Demo document: {documento_id}")
            print(f"Findings: {len(riesgos)}; pages: {TOTAL_PAGINAS}; blocks: {len(bloques)}")
            return documento_id

        # Earlier versions of the seeder left an inactive template of their own.
        # By ADR-52 any template of the organization shadows the system one, even
        # an inactive one; this row, created by this same fixture, is safe to
        # archive to resolve the active Generic template again.
        plantilla_legada = cliente.patch(
            f"{url}/rest/v1/plantillas_extraccion",
            headers={**cabeceras, "Prefer": "return=minimal"},
            params={"id": f"eq.{plantilla_legada_id}", "eliminado_en": "is.null"},
            json={"eliminado_en": ahora},
        )
        _comprobar(plantilla_legada, "Could not archive the obsolete inactive demo template")
        plantilla_org = cliente.get(
            f"{url}/rest/v1/plantillas_extraccion",
            headers=cabeceras,
            params={
                "select": "id,nombre,version,activa",
                "organizacion_id": f"eq.{organizacion_id}",
                "activa": "eq.true",
                "eliminado_en": "is.null",
                "order": "version.desc,creado_en.desc",
                "limit": "1",
            },
        )
        _comprobar(plantilla_org, "Could not retrieve the active organization template")
        propias_activas = plantilla_org.json()
        if propias_activas:
            plantilla_activa = propias_activas[0]
        else:
            propias = cliente.get(
                f"{url}/rest/v1/plantillas_extraccion",
                headers=cabeceras,
                params={
                    "select": "id,activa",
                    "organizacion_id": f"eq.{organizacion_id}",
                    "eliminado_en": "is.null",
                    "limit": "1",
                },
            )
            _comprobar(propias, "Could not check organization template precedence")
            if propias.json():
                raise RuntimeError(
                    "The organization has templates but none is active. Activate one in the "
                    "template manager before seeding; the system template is intentionally "
                    "not used as a silent fallback."
                )
            generica = cliente.get(
                f"{url}/rest/v1/plantillas_extraccion",
                headers=cabeceras,
                params={
                    "select": "id,nombre,version,esquema,instruccion",
                    "organizacion_id": "is.null",
                    "activa": "eq.true",
                    "eliminado_en": "is.null",
                    "order": "version.desc,creado_en.desc",
                    "limit": "1",
                },
            )
            _comprobar(generica, "Could not retrieve the active system template")
            if not generica.json():
                raise RuntimeError("No active system template exists; the demo was not seeded.")
            plantilla_activa = generica.json()[0]

        # The document and the analysis use deterministic identifiers. The upserts
        # make the fixture repeatable; the human fields of the risks are
        # deliberately omitted to preserve previous management changes.
        documento = {
            "id": documento_id,
            "usuario_id": usuario_id,
            "organizacion_id": organizacion_id,
            "nombre_archivo": NOMBRE_DOCUMENTO,
            "hash_sha256": pdf_hash,
            "ruta_archivo": ruta_archivo,
            "tamano_bytes": len(contenido_pdf),
            "tipo_mime": "application/pdf",
            "total_paginas": TOTAL_PAGINAS,
            "modo_procesamiento": "navegador_local",
            "estado": "completado",
            "archivado_en": ahora,
            "servicio": SERVICIO_DEMO,
            "version_servicio": VERSION_DEMO,
            "nombre_evaluacion": REPORTE_DEMO,
            "owner_defecto_nombre": " ".join(
                str(perfil.get(campo) or "").strip()
                for campo in ("nombres", "apellido_1", "apellido_2")
                if str(perfil.get(campo) or "").strip()
            )
            or str(perfil["correo"]),
            "owner_defecto_email": str(perfil["correo"]),
            "fecha_reporte": datetime.now(UTC).date().isoformat(),
            "fecha_vencimiento": VENCIMIENTO_DEMO.isoformat(),
        }
        respuesta = cliente.post(
            f"{url}/rest/v1/documentos",
            headers={**cabeceras, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "id"},
            json=documento,
        )
        _comprobar(respuesta, "Could not create the demo document")

        respuesta = cliente.post(
            f"{url}/storage/v1/object/documentos/{quote(ruta_archivo, safe='/')}",
            headers={**cabeceras, "Content-Type": "application/pdf", "x-upsert": "true"},
            content=contenido_pdf,
        )
        _comprobar(respuesta, "Could not archive the synthetic PDF")

        respuesta = cliente.post(
            f"{url}/rest/v1/analisis_documentos",
            headers={**cabeceras, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "documento_id"},
            json={
                "id": analisis_id,
                "documento_id": documento_id,
                "usuario_id": usuario_id,
                "plantilla_id": plantilla_activa["id"],
                "plantilla_version": plantilla_activa["version"],
                "modelo": "transcripcion-manual-demo-no-llm",
                "total_bloques": len(bloques),
                "resumen_ejecutivo": (
                    "SYNTHETIC DEMONSTRATION: the PDF presents six fictional findings "
                    "(1 Critical, 2 High, 2 Moderate, and 1 Low). Scores and labels are "
                    "transcribed as shown; the appendix states that the scale is not an "
                    "approved methodology and must not be used to prioritize real vulnerabilities."
                ),
                "riesgos": riesgos,
                "resumenes": _resumenes(bloques),
            },
        )
        _comprobar(respuesta, "Could not create the demo analysis")

        analisis_actualizado = cliente.patch(
            f"{url}/rest/v1/analisis_documentos",
            headers={**cabeceras, "Prefer": "return=minimal"},
            params={"documento_id": f"eq.{documento_id}"},
            json={
                "plantilla_id": plantilla_activa["id"],
                "plantilla_version": plantilla_activa["version"],
            },
        )
        _comprobar(analisis_actualizado, "Could not bind the demo analysis to an active template")

        respuesta = cliente.post(
            f"{url}/rest/v1/bloques",
            headers={**cabeceras, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "documento_id,indice"},
            json=[
                {
                    "documento_id": documento_id,
                    "usuario_id": usuario_id,
                    **bloque,
                }
                for bloque in bloques
            ],
        )
        _comprobar(respuesta, "Could not create demo blocks")

        filas_riesgos = [
            {
                "id": _uuid(f"riesgo:{documento_id}:{riesgo['clave']}"),
                "documento_id": documento_id,
                "analisis_id": analisis_id,
                "clave": riesgo["clave"],
                "titulo": riesgo["titulo"],
                "descripcion": riesgo["descripcion"],
                "confianza": riesgo["confianza"],
                "evidencia": riesgo["evidencia"],
                "datos": riesgo["datos"],
                "detectado_en_analisis": True,
            }
            for riesgo in riesgos
        ]
        respuesta = cliente.post(
            f"{url}/rest/v1/riesgos",
            headers={**cabeceras, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "documento_id,clave"},
            json=filas_riesgos,
        )
        _comprobar(respuesta, "Could not create demo vulnerabilities")

        propietario_riesgos = cliente.patch(
            f"{url}/rest/v1/riesgos",
            headers={**cabeceras, "Prefer": "return=minimal"},
            params={
                "id": f"in.({','.join(fila['id'] for fila in filas_riesgos)})",
                "responsable": "is.null",
            },
            json={"responsable": documento["owner_defecto_nombre"]},
        )
        _comprobar(propietario_riesgos, "Could not set the demo owner on unassigned findings")

        # The fixture records that the synthetic analysis was loaded as a manual
        # demonstration; it does not simulate durations or LLM steps.
        respuesta = cliente.post(
            f"{url}/rest/v1/trabajos",
            headers={**cabeceras, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "id"},
            json={
                "id": trabajo_id,
                "documento_id": documento_id,
                "usuario_id": usuario_id,
                "tipo": "analisis",
                "estado": "completado",
                "progreso": 100,
                "paso_actual": "synthetic_demo_loaded",
                "modo": "navegador_local",
                "iniciado_en": ahora,
                "finalizado_en": ahora,
                "duracion_ms": 0,
            },
        )
        _comprobar(respuesta, "Could not create the demo job")

        respuesta = cliente.post(
            f"{url}/rest/v1/trabajo_actividades",
            headers={**cabeceras, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "trabajo_id,id_reporte"},
            json={
                "trabajo_id": trabajo_id,
                "id_reporte": "synthetic-demo-loaded",
                "tipo": "persistencia",
                "mensaje": (
                    "Synthetic PDF findings and report transcribed for local demonstration; "
                    "no LLM analysis was run."
                ),
                "duracion_ms": 0,
            },
        )
        _comprobar(respuesta, "Could not create demo job activity")

    return documento_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--correo",
        default="administrator@example.test",
        help="Local profile email to assign the document to (default: administrator@example.test).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=PDF_POR_DEFECTO,
        help=(
            "Path to the synthetic PDF; defaults to "
            "odd/tasks/docs/Informe_Sintetico_de_Vulnerabilidades.pdf."
        ),
    )
    parser.add_argument(
        "--simular",
        action="store_true",
        help="Validate the PDF and profile and show the plan without writing to Supabase.",
    )
    argumentos = parser.parse_args()
    try:
        documento_id = ejecutar(argumentos.pdf, argumentos.correo, argumentos.simular)
    except (FileNotFoundError, httpx.HTTPError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if argumentos.simular:
        print("Simulation complete; no data was written.")
    else:
        print(f"Demo document ready: {documento_id}")
        print("Findings: C.1-C.6. Review /resumen and /riesgos in the app.")
        print("The report and its scale are synthetic; they do not represent real vulnerabilities.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
