"""Repairs the sample templates written by the defective version of the seeder.

The defective seeder declared `title` and `description` as data fields and told
the model to return one object per finding. The browser pipeline wraps the
template schema as the `data` object of each risk inside the envelope
`{summary, risks[{key, title, description, data, evidence, confidence}]}`
(`frontend/src/services/analysisPipeline.ts`), so both defects make an analysis
extract nothing.

The repair **inserts a corrected version and never mutates an existing row**:
analyses reference `template_id` and `template_version`, so the history of a
version must stay consistent (ADR-50, ADR-51).

For each of the five templates of `scripts.seed_sample_templates` in the given
organization, the row the seeder created (id = `uuid5` of organization and
name) is repaired only when **all** of these hold:

* the row exists and was not deleted;
* it is still the highest version of its `(organization_id, name)` group, so
  nobody edited the template through the application;
* its `schema` and `instruction` still match the defective output.

Anything else is skipped and reported with the reason. The new row gets
`version = max(version) + 1`, the corrected schema and instruction, and
`active = true`. The previously active version of the same
`(organization_id, name)` is deactivated **before** the insert, because the
partial unique index allows only one active version per group.

Usage from `backend/`::

    uv run python -m scripts.repair_sample_templates --organization-id <UUID>
    uv run python -m scripts.repair_sample_templates --organization "Organization name"

Add ``--dry-run`` to report the same decisions without writing anything. Use it
first against the target database: it shows which templates would be repaired
and which would be skipped, so the write is a decision and not a surprise.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

from app.config import get_config
from scripts.seed_sample_templates import (
    NO_ACTIVE_VERSION_WARNING,
    TEMPLATES,
    SampleTemplate,
    build_instruction,
    build_schema,
    check_response,
    has_active_version,
    resolve_organization_id,
    rest_headers,
    sample_template_id,
)

SEEDED_ROW_COLUMNS = "id,organization_id,name,version,schema,instruction,active,deleted_at"

# Instruction written by the defective seeder. Kept verbatim: a row is only
# repaired when it still carries exactly this text plus the template
# description.
DEFECTIVE_INSTRUCTION = (
    "Extract one object for each security finding. Preserve values exactly as they appear "
    "in the document; do not infer severity or scores, fill missing data, or invent "
    "recommendations. Use null when a field is absent."
)

# Fields declared by the defective seeder, per template name. `title` and
# `description` collided with the fields the envelope already carries.
DEFECTIVE_FIELDS: dict[str, tuple[str, ...]] = {
    "Vulnerability report v1": (
        "code",
        "title",
        "score",
        "severity",
        "description",
        "recommendation",
    ),
    "Prioritized vulnerability summary": ("code", "title", "score", "severity"),
    "Mitigation recommendations": ("code", "title", "description", "recommendation"),
    "Finding description and severity": ("code", "title", "severity", "description"),
    "Finding score and mitigation": ("code", "title", "score", "recommendation"),
}


@dataclass(frozen=True)
class RepairDecision:
    repair: bool
    reason: str


@dataclass(frozen=True)
class RepairOutcome:
    name: str
    repaired: bool
    detail: str


def defective_template(template: SampleTemplate) -> SampleTemplate:
    """Return the template as the defective seeder declared it."""
    return SampleTemplate(
        name=template.name,
        fields=DEFECTIVE_FIELDS[template.name],
        description=template.description,
    )


def defective_schema(template: SampleTemplate) -> dict[str, object]:
    """Return the schema the defective seeder wrote for this template."""
    return build_schema(defective_template(template))


def defective_instruction(template: SampleTemplate) -> str:
    """Return the instruction the defective seeder wrote for this template."""
    return f"{DEFECTIVE_INSTRUCTION} {template.description}"


def decide_repair(
    row: dict[str, Any] | None,
    latest_version: int | None,
    template: SampleTemplate,
    organization_id: str,
) -> RepairDecision:
    """Decide whether the seeded row must be repaired.

    `row` is the row the seeder created, or `None` when it does not exist.
    `latest_version` is the highest version of the `(organization_id, name)`
    group among the rows that were not deleted, or `None` when the group has
    no such row.
    """
    if row is None:
        return RepairDecision(False, "the seeder never created this template")
    if row.get("deleted_at") is not None:
        return RepairDecision(False, "the seeded row was deleted")
    if str(row.get("organization_id")) != organization_id or row.get("name") != template.name:
        return RepairDecision(
            False, "the row does not belong to this organization and template name"
        )
    if latest_version is None or int(row["version"]) != latest_version:
        return RepairDecision(
            False,
            "a newer version already exists, so the template was edited through the application",
        )
    if row.get("schema") != defective_schema(template):
        return RepairDecision(False, "the schema no longer matches the defective output")
    if row.get("instruction") != defective_instruction(template):
        return RepairDecision(False, "the instruction no longer matches the defective output")
    return RepairDecision(True, "the row still matches the defective output")


def read_seeded_row(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    template_id: str,
) -> dict[str, Any] | None:
    response = client.get(
        f"{url}/rest/v1/extraction_templates",
        headers=headers,
        params={"select": SEEDED_ROW_COLUMNS, "id": f"eq.{template_id}", "limit": 1},
    )
    check_response(response, "Could not read the seeded template")
    rows = response.json()
    return rows[0] if rows else None


def read_latest_version(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    organization_id: str,
    name: str,
) -> int | None:
    response = client.get(
        f"{url}/rest/v1/extraction_templates",
        headers=headers,
        params={
            "select": "version",
            "organization_id": f"eq.{organization_id}",
            "name": f"eq.{name}",
            "deleted_at": "is.null",
            "order": "version.desc",
            "limit": 1,
        },
    )
    check_response(response, f"Could not read the versions of {name}")
    rows = response.json()
    return int(rows[0]["version"]) if rows else None


def run(
    organization: str | None,
    organization_id: UUID | None,
    *,
    dry_run: bool = False,
) -> list[RepairOutcome]:
    config = get_config()
    url = config.supabase_url.rstrip("/")
    headers = rest_headers(config.supabase_service_role_key)
    outcomes: list[RepairOutcome] = []

    with httpx.Client(timeout=30.0) as client:
        organization_id = resolve_organization_id(
            client, url, headers, organization, organization_id
        )

        for template in TEMPLATES:
            row = read_seeded_row(
                client, url, headers, sample_template_id(organization_id, template.name)
            )
            latest_version = read_latest_version(
                client, url, headers, organization_id, template.name
            )
            decision = decide_repair(row, latest_version, template, organization_id)
            if not decision.repair:
                # Printed as it happens: a failure in a later template must not
                # hide what was already decided.
                print(f"Skipped {template.name}: {decision.reason}")
                outcomes.append(RepairOutcome(template.name, False, decision.reason))
                continue

            # The version follows the maximum, not the active one: versions need
            # not be consecutive. The row is inserted, never updated (ADR-50).
            new_version = (latest_version if latest_version is not None else 0) + 1
            if dry_run:
                # The decision is reported and nothing is written: the operator
                # reviews what would happen before running the repair for real.
                print(f"Would repair {template.name}: version {new_version} would become active")
                outcomes.append(
                    RepairOutcome(template.name, True, f"would create version {new_version}")
                )
                continue
            deactivated = client.patch(
                f"{url}/rest/v1/extraction_templates",
                headers={**headers, "Prefer": "return=minimal"},
                params={
                    "organization_id": f"eq.{organization_id}",
                    "name": f"eq.{template.name}",
                    "active": "eq.true",
                },
                json={"active": False},
            )
            check_response(
                deactivated, f"Could not deactivate the active version of {template.name}"
            )
            inserted = client.post(
                f"{url}/rest/v1/extraction_templates",
                headers={**headers, "Prefer": "return=minimal"},
                json={
                    "organization_id": organization_id,
                    "name": template.name,
                    "version": new_version,
                    "schema": build_schema(template),
                    "instruction": build_instruction(template),
                    "active": True,
                },
            )
            check_response(inserted, f"Could not insert the corrected version of {template.name}")
            print(f"Repaired {template.name}: version {new_version} is now active")
            outcomes.append(RepairOutcome(template.name, True, f"version {new_version}"))

        active = has_active_version(client, url, headers, organization_id)

    if not active:
        print(NO_ACTIVE_VERSION_WARNING, file=sys.stderr)
    return outcomes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    organization_group = parser.add_mutually_exclusive_group(required=True)
    organization_group.add_argument(
        "--organization",
        help="Exact, unique organization name",
    )
    organization_group.add_argument("--organization-id", type=UUID, help="Organization UUID")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report what would be repaired without writing anything",
    )
    args = parser.parse_args()
    try:
        outcomes = run(args.organization, args.organization_id, dry_run=args.dry_run)
    except (httpx.HTTPError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    repaired = [outcome for outcome in outcomes if outcome.repaired]
    print(f"{'Would repair' if args.dry_run else 'Repaired'}: {len(repaired)}")
    print(f"Skipped: {len(outcomes) - len(repaired)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
