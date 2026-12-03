"""Seeds five example templates to exercise HU-11.

The templates are created in the given organization and never overwrite a
version that already exists. The content comes from the findings summary of
the example PDF.

To activate an example template you must pass `--activate`. That option
deactivates the active templates of the organization and leaves only the
chosen one active: the change affects the new analyses, never the historical
ones.

Usage from `backend/`::

    uv run python -m scripts.seed_sample_templates --organization-id <UUID>
    uv run python -m scripts.seed_sample_templates --organization-id <UUID> --activate
    uv run python -m scripts.seed_sample_templates --organization-id <UUID> --activate \\
      --active-template "Finding remediation"
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from uuid import UUID, uuid5

import httpx

from app.config import get_config

SAMPLE_TEMPLATE_NAMESPACE = UUID("9a4860fa-9c0a-4a3c-a5d3-843be49c2fe1")
DEFAULT_ACTIVE_TEMPLATE_NAME = "Vulnerability report v1"


@dataclass(frozen=True)
class SampleTemplate:
    name: str
    fields: tuple[str, ...]
    description: str


TEMPLATES = (
    SampleTemplate(
        "Vulnerability report v1",
        ("codigo", "titulo", "puntaje", "severidad", "descripcion", "recomendacion"),
        "Summary of findings with score, severity, description, and mitigation.",
    ),
    SampleTemplate(
        "Prioritized vulnerability summary",
        ("codigo", "titulo", "puntaje", "severidad"),
        "Identify and prioritize findings using their reported score and severity.",
    ),
    SampleTemplate(
        "Mitigation recommendations",
        ("codigo", "titulo", "descripcion", "recomendacion"),
        "Finding description and mitigation recommendation stated in the document.",
    ),
    SampleTemplate(
        "Finding description and severity",
        ("codigo", "titulo", "severidad", "descripcion"),
        "Summary of impact and severity as stated in the source.",
    ),
    SampleTemplate(
        "Finding score and mitigation",
        ("codigo", "titulo", "puntaje", "recomendacion"),
        "Reported score and mitigation measure associated with the finding.",
    ),
)

FIELD_DESCRIPTIONS = {
    "codigo": "Finding identifier as shown in the document.",
    "titulo": "Finding title.",
    "puntaje": "Reported finding score; do not calculate or infer.",
    "severidad": "Reported severity; do not infer it from the score.",
    "descripcion": "Finding description stated in the source.",
    "recomendacion": "Recommendation or mitigation stated in the source.",
}

INSTRUCTION = (
    "Extract one object for each security finding. Preserve values exactly as they appear "
    "in the document; do not infer severity or scores, fill missing data, or invent "
    "recommendations. Use null when a field is absent."
)


def _schema(template: SampleTemplate) -> dict[str, object]:
    return {
        "type": "object",
        "properties": {
            field: {
                "type": ["number", "null"] if field == "puntaje" else ["string", "null"],
                "description": FIELD_DESCRIPTIONS[field],
            }
            for field in template.fields
        },
        "required": [],
        "additionalProperties": False,
    }


def _headers(key: str) -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def _check_response(response: httpx.Response, operation: str) -> None:
    if not response.is_success:
        raise RuntimeError(f"{operation}: HTTP {response.status_code} {response.text}")


def run(
    organization: str | None,
    organization_id: UUID | None,
    activate: bool,
    active_template_name: str,
) -> list[str]:
    config = get_config()
    url = config.supabase_url.rstrip("/")
    headers = _headers(config.supabase_service_role_key)
    created: list[str] = []

    with httpx.Client(timeout=30.0) as client:
        filters = (
            {"select": "id", "id": f"eq.{organization_id}"}
            if organization_id is not None
            else {"select": "id", "nombre": f"eq.{organization}"}
        )
        response = client.get(
            f"{url}/rest/v1/organizaciones",
            headers=headers,
            params=filters,
        )
        _check_response(response, "Could not retrieve the organization")
        organizations = response.json()
        if len(organizations) != 1:
            identifier = str(organization_id) if organization_id is not None else repr(organization)
            raise RuntimeError(
                f"Expected one organization with identifier/name {identifier}; "
                f"found {len(organizations)}. No templates were written."
            )
        organization_id = str(organizations[0]["id"])

        ids: dict[str, str] = {}
        for example in TEMPLATES:
            template_id = str(uuid5(SAMPLE_TEMPLATE_NAMESPACE, f"{organization_id}:{example.name}"))
            ids[example.name] = template_id
            existing = client.get(
                f"{url}/rest/v1/plantillas_extraccion",
                headers=headers,
                params={"select": "id", "id": f"eq.{template_id}"},
            )
            _check_response(existing, f"Could not check {example.name}")
            if existing.json():
                continue

            row = {
                "id": template_id,
                "organizacion_id": organization_id,
                "nombre": example.name,
                "version": 1,
                "esquema": _schema(example),
                "instruccion": f"{INSTRUCTION} {example.description}",
                "activa": False,
            }
            inserted = client.post(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**headers, "Prefer": "return=minimal"},
                json=row,
            )
            _check_response(inserted, f"Could not seed {example.name}")
            created.append(example.name)

        if activate:
            if active_template_name not in ids:
                raise ValueError(f"The active template must be one of: {', '.join(ids)}")
            deactivated = client.patch(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**headers, "Prefer": "return=minimal"},
                params={"organizacion_id": f"eq.{organization_id}", "activa": "eq.true"},
                json={"activa": False},
            )
            _check_response(deactivated, "Could not deactivate the previous templates")
            activated = client.patch(
                f"{url}/rest/v1/plantillas_extraccion",
                headers={**headers, "Prefer": "return=minimal"},
                params={"id": f"eq.{ids[active_template_name]}"},
                json={"activa": True},
            )
            _check_response(activated, "Could not activate the example template")

    return created


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    organization_group = parser.add_mutually_exclusive_group(required=True)
    organization_group.add_argument(
        "--organization",
        help="Exact, unique organization name",
    )
    organization_group.add_argument("--organization-id", type=UUID, help="Organization UUID")
    parser.add_argument(
        "--activate",
        action="store_true",
        help="Activate only the selected example template for new analyses",
    )
    parser.add_argument(
        "--active-template",
        default=DEFAULT_ACTIVE_TEMPLATE_NAME,
        help=f"Template to activate (default: {DEFAULT_ACTIVE_TEMPLATE_NAME})",
    )
    args = parser.parse_args()
    try:
        created = run(
            args.organization,
            args.organization_id,
            args.activate,
            args.active_template,
        )
    except (httpx.HTTPError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"New templates: {len(created)}")
    for name in created:
        print(f"- {name}")
    if args.activate:
        print(f"Template active for new analyses: {args.active_template}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
