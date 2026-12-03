"""Seeds five example templates to exercise HU-11.

The templates are created in the given organization and never overwrite a
version that already exists. The content comes from the findings summary of
the example PDF.

Each template describes the `data` object of a risk, not the risk itself: the
browser pipeline wraps the template schema inside the envelope
`{summary, risks[{key, title, description, data, evidence, confidence}]}`
(`frontend/src/services/analysisPipeline.ts`, `mapSchema` and
`validateMapOutput`). The envelope already carries `title` and `description`,
so they are not template fields, and the instruction must not ask the model for
one object per finding.

To activate an example template you must pass `--activate`. That option
deactivates the active templates of the organization and leaves only the
chosen one active: the change affects the new analyses, never the historical
ones. When the run leaves the organization without any active version, its own
or the generic system one, the script warns: analyses fail with "No active
template versions are available for analysis." until a version is activated.

Rows created by the defective version of this seeder are corrected by
`scripts.repair_sample_templates`, which inserts a new version and never
mutates an existing row (ADR-50, ADR-51).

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
from typing import Any
from uuid import UUID, uuid5

import httpx

from app.config import get_config

SAMPLE_TEMPLATE_NAMESPACE = UUID("9a4860fa-9c0a-4a3c-a5d3-843be49c2fe1")
DEFAULT_ACTIVE_TEMPLATE_NAME = "Vulnerability report v1"

NO_ACTIVE_VERSION_WARNING = (
    "Warning: this organization has no active template version. Analyses will fail with "
    '"No active template versions are available for analysis." until one is activated.'
)


@dataclass(frozen=True)
class SampleTemplate:
    name: str
    fields: tuple[str, ...]
    description: str


@dataclass(frozen=True)
class SeedResult:
    created: tuple[str, ...]
    has_active_version: bool


# The fields describe the `data` object of a risk. `title` and `description`
# belong to the envelope of the pipeline, so they are not declared here.
TEMPLATES = (
    SampleTemplate(
        "Vulnerability report v1",
        ("code", "score", "severity", "recommendation"),
        "Summary of findings with score, severity, description, and mitigation.",
    ),
    SampleTemplate(
        "Prioritized vulnerability summary",
        ("code", "score", "severity"),
        "Identify and prioritize findings using their reported score and severity.",
    ),
    SampleTemplate(
        "Mitigation recommendations",
        ("code", "recommendation"),
        "Finding description and mitigation recommendation stated in the document.",
    ),
    SampleTemplate(
        "Finding description and severity",
        ("code", "severity"),
        "Summary of impact and severity as stated in the source.",
    ),
    SampleTemplate(
        "Finding score and mitigation",
        ("code", "score", "recommendation"),
        "Reported score and mitigation measure associated with the finding.",
    ),
)

# `title` and `description` are no longer template fields, but their
# descriptions are kept because `scripts.repair_sample_templates` rebuilds the
# schema of the rows written by the defective seeder with them.
FIELD_DESCRIPTIONS = {
    "code": "Finding identifier as shown in the document.",
    "title": "Finding title.",
    "score": "Reported finding score; do not calculate or infer.",
    "severity": "Reported severity; do not infer it from the score.",
    "description": "Finding description stated in the source.",
    "recommendation": "Recommendation or mitigation stated in the source.",
}

INSTRUCTION = (
    "For every risk of the response, fill only its data fields with the values stated in "
    "the document; the response already carries the title and the description of each risk. "
    "Preserve values exactly as they appear in the document: do not infer severity or "
    "scores, do not fill missing data, and do not invent recommendations. Use null when a "
    "field is absent."
)


def build_schema(template: SampleTemplate) -> dict[str, object]:
    """Return the JSON Schema of the `data` object of a risk for this template."""
    return {
        "type": "object",
        "properties": {
            field: {
                "type": ["number", "null"] if field == "score" else ["string", "null"],
                "description": FIELD_DESCRIPTIONS[field],
            }
            for field in template.fields
        },
        "required": [],
        "additionalProperties": False,
    }


def build_instruction(template: SampleTemplate) -> str:
    """Return the instruction sent with every prompt for this template."""
    return f"{INSTRUCTION} {template.description}"


def sample_template_id(organization_id: str, name: str) -> str:
    """Return the deterministic id of the row this seeder writes for a template."""
    return str(uuid5(SAMPLE_TEMPLATE_NAMESPACE, f"{organization_id}:{name}"))


def rest_headers(key: str) -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def check_response(response: httpx.Response, operation: str) -> None:
    if not response.is_success:
        raise RuntimeError(f"{operation}: HTTP {response.status_code} {response.text}")


def resolve_organization_id(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    organization: str | None,
    organization_id: UUID | None,
) -> str:
    """Return the id of the single organization named or identified by the arguments."""
    filters = (
        {"select": "id", "id": f"eq.{organization_id}"}
        if organization_id is not None
        else {"select": "id", "name": f"eq.{organization}"}
    )
    response = client.get(f"{url}/rest/v1/organizations", headers=headers, params=filters)
    check_response(response, "Could not retrieve the organization")
    organizations = response.json()
    if len(organizations) != 1:
        identifier = str(organization_id) if organization_id is not None else repr(organization)
        raise RuntimeError(
            f"Expected one organization with identifier/name {identifier}; "
            f"found {len(organizations)}. No templates were written."
        )
    return str(organizations[0]["id"])


def has_active_version(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    organization_id: str,
) -> bool:
    """Return whether an active version is visible to the organization.

    The generic system template (`organization_id is null`) is visible to every
    organization, so it counts: the browser offers every active visible version
    (ADR-82) and only fails when there is none at all.
    """
    for organization_filter in (f"eq.{organization_id}", "is.null"):
        response = client.get(
            f"{url}/rest/v1/extraction_templates",
            headers=headers,
            params={
                "select": "id",
                "organization_id": organization_filter,
                "active": "eq.true",
                "deleted_at": "is.null",
                "limit": 1,
            },
        )
        check_response(response, "Could not check the active template versions")
        if response.json():
            return True
    return False


def run(
    organization: str | None,
    organization_id: UUID | None,
    activate: bool,
    active_template_name: str,
) -> SeedResult:
    config = get_config()
    url = config.supabase_url.rstrip("/")
    headers = rest_headers(config.supabase_service_role_key)
    created: list[str] = []

    with httpx.Client(timeout=30.0) as client:
        organization_id = resolve_organization_id(
            client, url, headers, organization, organization_id
        )

        ids: dict[str, str] = {}
        for example in TEMPLATES:
            template_id = sample_template_id(organization_id, example.name)
            ids[example.name] = template_id
            existing = client.get(
                f"{url}/rest/v1/extraction_templates",
                headers=headers,
                params={"select": "id", "id": f"eq.{template_id}"},
            )
            check_response(existing, f"Could not check {example.name}")
            if existing.json():
                continue

            row: dict[str, Any] = {
                "id": template_id,
                "organization_id": organization_id,
                "name": example.name,
                "version": 1,
                "schema": build_schema(example),
                "instruction": build_instruction(example),
                "active": False,
            }
            inserted = client.post(
                f"{url}/rest/v1/extraction_templates",
                headers={**headers, "Prefer": "return=minimal"},
                json=row,
            )
            check_response(inserted, f"Could not seed {example.name}")
            created.append(example.name)

        if activate:
            if active_template_name not in ids:
                raise ValueError(f"The active template must be one of: {', '.join(ids)}")
            deactivated = client.patch(
                f"{url}/rest/v1/extraction_templates",
                headers={**headers, "Prefer": "return=minimal"},
                params={"organization_id": f"eq.{organization_id}", "active": "eq.true"},
                json={"active": False},
            )
            check_response(deactivated, "Could not deactivate the previous templates")
            activated = client.patch(
                f"{url}/rest/v1/extraction_templates",
                headers={**headers, "Prefer": "return=minimal"},
                params={"id": f"eq.{ids[active_template_name]}"},
                json={"active": True},
            )
            check_response(activated, "Could not activate the example template")

        active = has_active_version(client, url, headers, organization_id)

    return SeedResult(created=tuple(created), has_active_version=active)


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
        result = run(
            args.organization,
            args.organization_id,
            args.activate,
            args.active_template,
        )
    except (httpx.HTTPError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"New templates: {len(result.created)}")
    for name in result.created:
        print(f"- {name}")
    if args.activate:
        print(f"Template active for new analyses: {args.active_template}")
    if not result.has_active_version:
        print(NO_ACTIVE_VERSION_WARNING, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
