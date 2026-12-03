"""Seed a local demo analysis from the synthetic PDF.

The script does not run an LLM: it transcribes the six findings published in
the document and creates the document, the chunks, the analysis and the
risks, to validate the portfolio screens. It only writes against the local
Supabase. It deletes no rows and does not replace the management fields if
it is run again.

Usage from ``backend/``::

    uv run python -m scripts.seed_synthetic_portfolio
    uv run python -m scripts.seed_synthetic_portfolio --email administrator@example.test
    uv run python -m scripts.seed_synthetic_portfolio --pdf <path-to-pdf>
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

from app.config import get_config

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PDF = ROOT / "odd" / "tasks" / "docs" / "Synthetic_Vulnerability_Assessment.pdf"
NAMESPACE = UUID("e71845a2-9f47-4811-b2da-064b8292f60c")
DOCUMENT_NAME = "Synthetic_Vulnerability_Assessment.pdf"
DEMO_SERVICE = "Synthetic web application"
DEMO_VERSION = "1.0"
DEMO_REPORT = "Synthetic vulnerability assessment"
DEMO_DUE_DATE = date(2026, 12, 12)
TOTAL_PAGES = 10


@dataclass(frozen=True)
class Finding:
    code: str
    title: str
    score: float
    severity: str
    description: str
    recommendation: str
    evidence_page: int
    quote: str


# Transcription of the table on page 3 and of the description of each finding on
# pages 4 to 9. The scores and severities are the ones the PDF prints; its
# appendix states explicitly that the scale is synthetic and not approved.
FINDINGS = (
    Finding(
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
    Finding(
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
    Finding(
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
    Finding(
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
    Finding(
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
    Finding(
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


def _uuid(name: str) -> str:
    return str(uuid5(NAMESPACE, name))


def _build_risks(pdf_hash: str) -> list[dict[str, Any]]:
    return [
        {
            # This key is a stable technical identity for the fixture; the visible
            # code C.1-C.6 stays as the business data extracted from the PDF.
            "key": _uuid(f"{pdf_hash}:{finding.code}"),
            "title": finding.title,
            "description": finding.description,
            "data": {
                "code": finding.code,
                "score": finding.score,
                "severity": finding.severity,
                "recommendation": finding.recommendation,
            },
            "evidence": {
                "pages": [finding.evidence_page],
                "quote": finding.quote,
            },
            # The PDF does not report the confidence of an LLM; it is not invented.
            "confidence": None,
        }
        for finding in FINDINGS
    ]


def _build_chunks(risks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_code = {
        str(risk["data"]["code"]): risk for risk in risks if isinstance(risk.get("data"), dict)
    }
    groups: tuple[tuple[int, int, str, list[str]], ...] = (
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
            "chunk_index": index,
            "start_page": start,
            "end_page": end,
            "summary": summary,
            "structured_data": [by_code[code] for code in codes],
        }
        for index, (start, end, summary, codes) in enumerate(groups)
    ]


def _build_summaries(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the `document_analyses.summaries` entries.

    The shape is the one the use case persists and the repository reads:
    `index`, `pages`, `summary`, and `structured_data`. `chunk_index` is the
    `chunks` table column, not a key of this JSON array.
    """
    return [
        {
            "index": int(block["chunk_index"]),
            "pages": f"{block['start_page']}-{block['end_page']}",
            "summary": str(block["summary"]),
            "structured_data": block["structured_data"],
        }
        for block in chunks
    ]


def _headers(key: str) -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def _check_response(response: httpx.Response, operation: str) -> None:
    if not response.is_success:
        raise RuntimeError(f"{operation}: HTTP {response.status_code} {response.text[:500]}")


def _check_local_supabase(url: str) -> None:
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


def run(pdf: Path, email: str, simulation: bool = False) -> str:
    if not pdf.is_file():
        raise FileNotFoundError(
            f"PDF not found: {pdf}. Pass a path with --pdf. The original file is not modified."
        )

    config = get_config()
    _check_local_supabase(config.supabase_url)
    pdf_content = pdf.read_bytes()
    pdf_hash = hashlib.sha256(pdf_content).hexdigest()
    url = config.supabase_url.rstrip("/")
    headers = _headers(config.supabase_service_role_key)

    with httpx.Client(timeout=60.0) as client:
        response = client.get(
            f"{url}/rest/v1/profiles",
            headers=headers,
            params={
                "select": "id,organization_id,role,first_name,last_name,second_last_name,email",
                "email": f"eq.{email}",
                "active": "eq.true",
                "deleted_at": "is.null",
            },
        )
        _check_response(response, "Could not retrieve the profile")
        profiles = response.json()
        if len(profiles) != 1:
            raise RuntimeError(f"Expected one active profile for {email!r}; found {len(profiles)}.")
        profile = profiles[0]
        user_id = str(profile["id"])
        organization_id = profile.get("organization_id")
        role = str(profile["role"])
        if not organization_id:
            memberships = client.get(
                f"{url}/rest/v1/organization_members",
                headers=headers,
                params={
                    "select": "organization_id,role",
                    "user_id": f"eq.{user_id}",
                    "order": "created_at.asc",
                    "limit": "1",
                },
            )
            _check_response(memberships, "Could not retrieve the profile membership")
            if not memberships.json():
                raise RuntimeError(
                    f"Profile {email!r} has no active organization or current membership."
                )
            membership = memberships.json()[0]
            organization_id = membership["organization_id"]
            role = str(membership["role"])
        organization_id = str(organization_id)

        document_id = _uuid(f"document:{user_id}:{pdf_hash}")
        analysis_id = _uuid(f"analysis:{document_id}")
        job_id = _uuid(f"job:{document_id}")
        obsolete_template_id = _uuid(f"template:{organization_id}:synthetic-portfolio")
        file_path = f"{organization_id}/{user_id}/{document_id}.pdf"
        risks = _build_risks(pdf_hash)
        chunks = _build_chunks(risks)
        now = datetime.now(UTC).isoformat()

        if simulation:
            print(f"PDF: {pdf}")
            print(f"Owner: {email} ({role})")
            print(f"Demo document: {document_id}")
            print(f"Findings: {len(risks)}; pages: {TOTAL_PAGES}; chunks: {len(chunks)}")
            return document_id

        # Earlier versions of the seeder left an inactive template of their own.
        # By ADR-52 any template of the organization shadows the system one, even
        # an inactive one; this row, created by this same fixture, is safe to
        # archive to resolve the active Generic template again.
        obsolete_template = client.patch(
            f"{url}/rest/v1/extraction_templates",
            headers={**headers, "Prefer": "return=minimal"},
            params={"id": f"eq.{obsolete_template_id}", "deleted_at": "is.null"},
            json={"deleted_at": now},
        )
        _check_response(obsolete_template, "Could not archive the obsolete inactive demo template")
        organization_template = client.get(
            f"{url}/rest/v1/extraction_templates",
            headers=headers,
            params={
                "select": "id,name,version,active",
                "organization_id": f"eq.{organization_id}",
                "active": "eq.true",
                "deleted_at": "is.null",
                "order": "version.desc,created_at.desc",
                "limit": "1",
            },
        )
        _check_response(
            organization_template, "Could not retrieve the active organization template"
        )
        active_organization_templates = organization_template.json()
        if active_organization_templates:
            active_template = active_organization_templates[0]
        else:
            organization_templates = client.get(
                f"{url}/rest/v1/extraction_templates",
                headers=headers,
                params={
                    "select": "id,active",
                    "organization_id": f"eq.{organization_id}",
                    "deleted_at": "is.null",
                    "limit": "1",
                },
            )
            _check_response(
                organization_templates, "Could not check organization template precedence"
            )
            if organization_templates.json():
                raise RuntimeError(
                    "The organization has templates but none is active. Activate one in the "
                    "template manager before seeding; the system template is intentionally "
                    "not used as a silent fallback."
                )
            generic_template = client.get(
                f"{url}/rest/v1/extraction_templates",
                headers=headers,
                params={
                    "select": "id,name,version,schema,instruction",
                    "organization_id": "is.null",
                    "active": "eq.true",
                    "deleted_at": "is.null",
                    "order": "version.desc,created_at.desc",
                    "limit": "1",
                },
            )
            _check_response(generic_template, "Could not retrieve the active system template")
            if not generic_template.json():
                raise RuntimeError("No active system template exists; the demo was not seeded.")
            active_template = generic_template.json()[0]

        # The document and the analysis use deterministic identifiers. The upserts
        # make the fixture repeatable; the human fields of the risks are
        # deliberately omitted to preserve previous management changes.
        document = {
            "id": document_id,
            "user_id": user_id,
            "organization_id": organization_id,
            "file_name": DOCUMENT_NAME,
            "sha256_hash": pdf_hash,
            "file_path": file_path,
            "size_bytes": len(pdf_content),
            "mime_type": "application/pdf",
            "total_pages": TOTAL_PAGES,
            "processing_mode": "browser_local",
            "status": "completed",
            "archived_at": now,
            "service": DEMO_SERVICE,
            "service_version": DEMO_VERSION,
            "evaluation_name": DEMO_REPORT,
            "default_owner_name": " ".join(
                str(profile.get(field) or "").strip()
                for field in ("first_name", "last_name", "second_last_name")
                if str(profile.get(field) or "").strip()
            )
            or str(profile["email"]),
            "default_owner_email": str(profile["email"]),
            "report_date": datetime.now(UTC).date().isoformat(),
            "due_date": DEMO_DUE_DATE.isoformat(),
        }
        response = client.post(
            f"{url}/rest/v1/documents",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "id"},
            json=document,
        )
        _check_response(response, "Could not create the demo document")

        response = client.post(
            f"{url}/storage/v1/object/documents/{quote(file_path, safe='/')}",
            headers={**headers, "Content-Type": "application/pdf", "x-upsert": "true"},
            content=pdf_content,
        )
        _check_response(response, "Could not archive the synthetic PDF")

        response = client.post(
            f"{url}/rest/v1/document_analyses",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "document_id"},
            json={
                "id": analysis_id,
                "document_id": document_id,
                "user_id": user_id,
                "template_id": active_template["id"],
                "template_version": active_template["version"],
                "model": "manual-demo-transcription-no-llm",
                "total_chunks": len(chunks),
                "executive_summary": (
                    "SYNTHETIC DEMONSTRATION: the PDF presents six fictional findings "
                    "(1 Critical, 2 High, 2 Moderate, and 1 Low). Scores and labels are "
                    "transcribed as shown; the appendix states that the scale is not an "
                    "approved methodology and must not be used to prioritize real vulnerabilities."
                ),
                "risks": risks,
                "summaries": _build_summaries(chunks),
            },
        )
        _check_response(response, "Could not create the demo analysis")

        updated_analysis = client.patch(
            f"{url}/rest/v1/document_analyses",
            headers={**headers, "Prefer": "return=minimal"},
            params={"document_id": f"eq.{document_id}"},
            json={
                "template_id": active_template["id"],
                "template_version": active_template["version"],
            },
        )
        _check_response(updated_analysis, "Could not bind the demo analysis to an active template")

        response = client.post(
            f"{url}/rest/v1/chunks",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "document_id,chunk_index"},
            json=[
                {
                    "document_id": document_id,
                    "user_id": user_id,
                    **block,
                }
                for block in chunks
            ],
        )
        _check_response(response, "Could not create demo chunks")

        risk_rows = [
            {
                "id": _uuid(f"risk:{document_id}:{risk['key']}"),
                "document_id": document_id,
                "analysis_id": analysis_id,
                "key": risk["key"],
                "title": risk["title"],
                "description": risk["description"],
                "confidence": risk["confidence"],
                "evidence": risk["evidence"],
                "data": risk["data"],
                "detected_in_analysis": True,
            }
            for risk in risks
        ]
        response = client.post(
            f"{url}/rest/v1/risks",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "document_id,key"},
            json=risk_rows,
        )
        _check_response(response, "Could not create demo vulnerabilities")

        owner_risks = client.patch(
            f"{url}/rest/v1/risks",
            headers={**headers, "Prefer": "return=minimal"},
            params={
                "id": f"in.({','.join(row['id'] for row in risk_rows)})",
                "assignee": "is.null",
            },
            json={"assignee": document["default_owner_name"]},
        )
        _check_response(owner_risks, "Could not set the demo owner on unassigned findings")

        # The fixture records that the synthetic analysis was loaded as a manual
        # demonstration; it does not simulate durations or LLM steps.
        response = client.post(
            f"{url}/rest/v1/jobs",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "id"},
            json={
                "id": job_id,
                "document_id": document_id,
                "user_id": user_id,
                "type": "analysis",
                "status": "completed",
                "progress": 100,
                "current_step": "synthetic_demo_loaded",
                "mode": "browser_local",
                "started_at": now,
                "finished_at": now,
                "duration_ms": 0,
            },
        )
        _check_response(response, "Could not create the demo job")

        response = client.post(
            f"{url}/rest/v1/job_activities",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "job_id,report_id"},
            json={
                "job_id": job_id,
                "report_id": "synthetic-demo-loaded",
                "type": "persistence",
                "message": (
                    "Synthetic PDF findings and report transcribed for local demonstration; "
                    "no LLM analysis was run."
                ),
                "duration_ms": 0,
            },
        )
        _check_response(response, "Could not create demo job activity")

    return document_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--email",
        default="administrator@example.test",
        help="Local profile email to assign the document to (default: administrator@example.test).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=DEFAULT_PDF,
        help=(
            "Path to the synthetic PDF; defaults to "
            "odd/tasks/docs/Synthetic_Vulnerability_Assessment.pdf."
        ),
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Validate the PDF and profile and show the plan without writing to Supabase.",
    )
    args = parser.parse_args()
    try:
        document_id = run(args.pdf, args.email, args.simulate)
    except (FileNotFoundError, httpx.HTTPError, RuntimeError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if args.simulate:
        print("Simulation complete; no data was written.")
    else:
        print(f"Demo document ready: {document_id}")
        print("Findings: C.1-C.6. Review /summary and /risks in the app.")
        print("The report and its scale are synthetic; they do not represent real vulnerabilities.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
