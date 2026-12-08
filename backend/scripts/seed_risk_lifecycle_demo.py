"""Seed a demonstration lifecycle for every vulnerability of the local stack.

The portfolio charts read the management fields of `public.risks` and the
history in `public.risk_history`: status, owner, target date, decision, age and
monthly follow-ups. An analysis alone leaves all of them empty, so every widget
shows a single bucket. This script fills them with **demonstration data** so the
charts can be reviewed locally.

It only writes against the local Supabase stack and refuses any other target. It
never touches a document, an analysis or a chunk: it updates the management
columns of the vulnerabilities and appends history rows.

Nothing is written without `--apply`: the default run prints the plan. The
previous values are stored in `.scratch/demo-lifecycle-backup.json`, so
`--revert` restores them and removes the history rows this script created.

The values are invented for the demonstration. They do not describe a real
management decision, and the owners are demonstration names.

Usage from ``backend/``::

    uv run python -m scripts.seed_risk_lifecycle_demo
    uv run python -m scripts.seed_risk_lifecycle_demo --apply
    uv run python -m scripts.seed_risk_lifecycle_demo --revert
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID, uuid5

import httpx

from app.config import get_config

ROOT = Path(__file__).resolve().parents[2]
BACKUP_PATH = ROOT / ".scratch" / "demo-lifecycle-backup.json"
NAMESPACE = UUID("0f4b8e2a-6c1d-4f73-9a5e-1b2c3d4e5f60")
MARKER = "DEMO LIFECYCLE"
DEMO_ACTOR = "Demo seeder"
DEMO_ASSIGNEES = ("Ana Demo", "Bruno Demo", "Carla Demo", "Diego Demo")

RISK_FIELDS = (
    "id,document_id,key,title,status,assignee,target_date,decision,decision_at,notes,created_at"
)
# The columns this script overwrites; the backup stores exactly these.
MANAGED_FIELDS = (
    "status",
    "assignee",
    "target_date",
    "decision",
    "decision_at",
    "notes",
    "created_at",
)
ALLOWED_STATUSES = frozenset(
    {"open", "in_remediation", "pending_retest", "pending_validation", "accepted", "closed"}
)
ALLOWED_DECISIONS = frozenset({"acceptance", "remediation"})


@dataclass(frozen=True)
class Profile:
    """One demonstration lifecycle, applied to the vulnerabilities in order."""

    status: str
    assignee: str | None
    target_offset: int | None
    decision: str | None
    decision_offset: int | None
    age_days: int
    follow_up: bool


# The cycle covers every metric of the board: the five open states, both
# decisions, closed work, overdue target dates, current and expired
# acceptances, monthly follow-ups, unassigned work, and the four age buckets.
PROFILES = (
    Profile("open", None, 30, None, None, 3, False),
    Profile("in_remediation", DEMO_ASSIGNEES[0], 10, None, None, 12, True),
    Profile("in_remediation", DEMO_ASSIGNEES[1], -5, None, None, 20, False),
    Profile("pending_retest", DEMO_ASSIGNEES[0], 20, None, None, 45, True),
    Profile("pending_validation", DEMO_ASSIGNEES[2], -12, None, None, 60, False),
    Profile("accepted", DEMO_ASSIGNEES[1], 90, "acceptance", 90, 100, False),
    Profile("accepted", DEMO_ASSIGNEES[2], -10, "remediation", -10, 80, False),
    Profile("closed", DEMO_ASSIGNEES[0], -30, None, None, 75, False),
    Profile("closed", DEMO_ASSIGNEES[3], None, None, None, 5, False),
    Profile("open", DEMO_ASSIGNEES[3], -2, None, None, 120, False),
)


@dataclass(frozen=True)
class PlannedRisk:
    """The values one vulnerability would receive, and the history they imply."""

    risk: dict[str, Any]
    profile: Profile
    values: dict[str, Any]
    history: list[dict[str, Any]]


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


def _load_risks(client: httpx.Client, url: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    """Return the vulnerabilities of the documents that are not deleted."""
    documents = client.get(
        f"{url}/rest/v1/documents",
        headers=headers,
        params={"select": "id,deleted_at", "limit": "1000"},
    )
    _check_response(documents, "Could not read the documents")
    visible = {row["id"] for row in documents.json() if row.get("deleted_at") is None}

    response = client.get(
        f"{url}/rest/v1/risks",
        headers=headers,
        params={"select": RISK_FIELDS, "limit": "1000"},
    )
    _check_response(response, "Could not read the vulnerabilities")
    rows = response.json()
    if len(rows) == 1000:
        raise RuntimeError("More than 1000 vulnerabilities: the plan would be incomplete.")
    return sorted(
        (row for row in rows if row["document_id"] in visible),
        key=lambda row: (row["document_id"], row["key"]),
    )


def _history_rows(risk_id: str, profile: Profile, now: str) -> list[dict[str, Any]]:
    """Build the history rows of one vulnerability, with deterministic ids.

    Every row carries the same keys: a bulk insert through PostgREST rejects a
    payload whose objects do not match, so the columns that only a status change
    uses are sent as `null`.
    """
    rows: list[dict[str, Any]] = []

    def row(
        kind: str, note: str, previous_status: str | None = None, new_status: str | None = None
    ) -> dict[str, Any]:
        return {
            "id": str(uuid5(NAMESPACE, f"{risk_id}:{kind}")),
            "risk_id": risk_id,
            "user_name": DEMO_ACTOR,
            "type": kind,
            "note": f"{MARKER}: {note}",
            "previous_status": previous_status,
            "new_status": new_status,
            "created_at": now,
        }

    if profile.status != "open":
        rows.append(
            row(
                "status",
                f"status set to {profile.status} for the local charts.",
                previous_status="open",
                new_status=profile.status,
            )
        )
    if profile.decision is not None:
        rows.append(
            row("decision", f"decision '{profile.decision}' recorded for the local charts.")
        )
    if profile.assignee is not None:
        rows.append(row("assignment", "owner assigned for the local charts."))
    if profile.follow_up:
        rows.append(row("followup", "monthly follow-up recorded for the local charts."))
    return rows


def _build_plan(risks: list[dict[str, Any]], today: date, now: str) -> list[PlannedRisk]:
    plan: list[PlannedRisk] = []
    for position, risk in enumerate(risks):
        profile = PROFILES[position % len(PROFILES)]
        if profile.status not in ALLOWED_STATUSES:
            raise RuntimeError(f"Unsupported status in the plan: {profile.status}")
        if profile.decision is not None and profile.decision not in ALLOWED_DECISIONS:
            raise RuntimeError(f"Unsupported decision in the plan: {profile.decision}")
        created_at = datetime.now(UTC) - timedelta(days=profile.age_days)
        values = {
            "status": profile.status,
            "assignee": profile.assignee,
            "target_date": (
                (today + timedelta(days=profile.target_offset)).isoformat()
                if profile.target_offset is not None
                else None
            ),
            "decision": profile.decision,
            "decision_at": (
                (today + timedelta(days=profile.decision_offset)).isoformat()
                if profile.decision_offset is not None
                else None
            ),
            "notes": (
                f"{MARKER}: demonstration data for the local charts. "
                "It does not describe a real management decision."
            ),
            "created_at": created_at.isoformat(),
            "updated_at": now,
        }
        plan.append(
            PlannedRisk(
                risk=risk,
                profile=profile,
                values=values,
                history=_history_rows(str(risk["id"]), profile, now),
            )
        )
    return plan


def _age_bucket(created_at: str, now: datetime) -> str:
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    days = (now - created).days
    if days <= 7:
        return "0-7 days"
    if days <= 30:
        return "8-30 days"
    if days <= 90:
        return "31-90 days"
    return "more than 90 days"


def _expected_metrics(plan: list[PlannedRisk], today: date) -> dict[str, int]:
    """Count the metrics the board would show, with the rules of the database."""
    counts = {
        "open": 0,
        "closed": 0,
        "overdue": 0,
        "acceptance": 0,
        "pending_follow_up": 0,
        "unassigned": 0,
    }
    for item in plan:
        values = item.values
        status = str(values["status"])
        target = date.fromisoformat(values["target_date"]) if values["target_date"] else None
        decision_at = date.fromisoformat(values["decision_at"]) if values["decision_at"] else None
        acceptance_current = (
            status == "accepted"
            and values["decision"] in ALLOWED_DECISIONS
            and (decision_at or target) is not None
            and (decision_at or target) >= today
        )
        if status == "closed":
            counts["closed"] += 1
            continue
        counts["open"] += 1
        if target is not None and target < today:
            counts["overdue"] += 1
        if acceptance_current:
            counts["acceptance"] += 1
        if not acceptance_current and not item.profile.follow_up:
            counts["pending_follow_up"] += 1
        if not str(values["assignee"] or "").strip():
            counts["unassigned"] += 1
    return counts


def _print_plan(plan: list[PlannedRisk], today: date) -> None:
    now = datetime.now(UTC)
    print(f"Vulnerabilities to update: {len(plan)}")
    print("")
    print("Document | Key | Status | Owner | Target | Decision | Age | Follow-up")
    for item in plan:
        values = item.values
        document = str(item.risk["document_id"])[:8]
        key = str(item.risk["key"])[:8]
        print(
            " | ".join(
                [
                    document,
                    key,
                    str(values["status"]),
                    str(values["assignee"] or "without owner"),
                    str(values["target_date"] or "without date"),
                    str(values["decision"] or "none"),
                    _age_bucket(str(values["created_at"]), now),
                    "yes" if item.profile.follow_up else "no",
                ]
            )
        )
    print("")
    print("Expected metrics on the board:")
    for name, amount in _expected_metrics(plan, today).items():
        print(f"  {name}: {amount}")
    print(f"  history rows to append: {sum(len(item.history) for item in plan)}")


def _write_backup(plan: list[PlannedRisk]) -> None:
    """Store the values being replaced, so `--revert` can restore them."""
    if BACKUP_PATH.exists():
        print(f"A backup already exists and was kept: {BACKUP_PATH}")
        return
    BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "created_at": datetime.now(UTC).isoformat(),
        "risks": [
            {
                "id": str(item.risk["id"]),
                **{field: item.risk.get(field) for field in MANAGED_FIELDS},
            }
            for item in plan
        ],
        "history_ids": [row["id"] for item in plan for row in item.history],
    }
    BACKUP_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Backup written: {BACKUP_PATH}")


def _apply(
    client: httpx.Client, url: str, headers: dict[str, str], plan: list[PlannedRisk]
) -> None:
    for item in plan:
        response = client.patch(
            f"{url}/rest/v1/risks",
            headers={**headers, "Prefer": "return=minimal"},
            params={"id": f"eq.{item.risk['id']}"},
            json=item.values,
        )
        _check_response(response, f"Could not update the vulnerability {item.risk['id']}")

    rows = [row for item in plan for row in item.history]
    if rows:
        response = client.post(
            f"{url}/rest/v1/risk_history",
            headers={**headers, "Prefer": "resolution=merge-duplicates,return=minimal"},
            params={"on_conflict": "id"},
            json=rows,
        )
        _check_response(response, "Could not append the demonstration history")


def _revert(client: httpx.Client, url: str, headers: dict[str, str]) -> None:
    if not BACKUP_PATH.is_file():
        raise RuntimeError(f"No backup to restore: {BACKUP_PATH} does not exist.")
    payload = json.loads(BACKUP_PATH.read_text(encoding="utf-8"))
    for row in payload["risks"]:
        values = {field: row.get(field) for field in MANAGED_FIELDS}
        values["updated_at"] = datetime.now(UTC).isoformat()
        response = client.patch(
            f"{url}/rest/v1/risks",
            headers={**headers, "Prefer": "return=minimal"},
            params={"id": f"eq.{row['id']}"},
            json=values,
        )
        _check_response(response, f"Could not restore the vulnerability {row['id']}")

    history_ids = payload.get("history_ids", [])
    if history_ids:
        response = client.delete(
            f"{url}/rest/v1/risk_history",
            headers={**headers, "Prefer": "return=minimal"},
            params={"id": f"in.({','.join(history_ids)})"},
        )
        _check_response(response, "Could not remove the demonstration history")
    print(f"Restored {len(payload['risks'])} vulnerabilities and removed {len(history_ids)} rows.")


def run(apply: bool, revert: bool) -> int:
    config = get_config()
    _check_local_supabase(config.supabase_url)
    url = config.supabase_url.rstrip("/")
    headers = _headers(config.supabase_service_role_key)
    today = datetime.now(UTC).date()
    now = datetime.now(UTC).isoformat()

    with httpx.Client(timeout=60.0) as client:
        if revert:
            _revert(client, url, headers)
            return 0

        risks = _load_risks(client, url, headers)
        if not risks:
            print("No vulnerability to update: analyze a document first.")
            return 0
        plan = _build_plan(risks, today, now)
        _print_plan(plan, today)
        if not apply:
            print("")
            print("Simulation complete; no data was written. Run again with --apply.")
            return 0

        _write_backup(plan)
        _apply(client, url, headers, plan)
        print("")
        print(f"Updated {len(plan)} vulnerabilities with demonstration lifecycle data.")
        print("Open the dashboard to review the charts.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write the demonstration lifecycle. Without it, only the plan is printed.",
    )
    parser.add_argument(
        "--revert",
        action="store_true",
        help="Restore the values stored in the backup and remove the history created.",
    )
    args = parser.parse_args()
    if args.apply and args.revert:
        parser.error("--apply and --revert are mutually exclusive.")
    try:
        return run(args.apply, args.revert)
    except (httpx.HTTPError, RuntimeError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
