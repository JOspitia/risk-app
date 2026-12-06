"""Pure rules for the risk lifecycle (HU-13)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

RISK_STATUSES = (
    "open",
    "in_remediation",
    "pending_retest",
    "pending_validation",
    "accepted",
    "closed",
)
RISK_DECISIONS = ("acceptance", "remediation")


def sanitize_search(text: str) -> str:
    """Limit search input so it cannot introduce PostgREST filter syntax."""
    return re.sub(r"[^\w@.+ -]", "", text, flags=re.UNICODE).strip()


def date_from_value(value: Any) -> date | None:
    """Normalize ISO values received from PostgREST or DTOs."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def is_overdue(risk: dict[str, Any], today: date) -> bool:
    """A past target date makes any non-closed risk overdue."""
    target_date = date_from_value(risk.get("target_date"))
    return risk.get("status") != "closed" and target_date is not None and target_date < today


def is_acceptance_current(risk: dict[str, Any], today: date) -> bool:
    """An acceptance/remediation remains current through its expiry date."""
    expiry = date_from_value(risk.get("decision_at")) or date_from_value(risk.get("target_date"))
    return (
        risk.get("status") == "accepted"
        and risk.get("decision") in RISK_DECISIONS
        and expiry is not None
        and expiry >= today
    )


def has_follow_up_this_month(history: list[dict[str, Any]], today: date) -> bool:
    """A follow-up created in the current calendar month covers the month."""
    for entry in history:
        created_at = entry.get("created_at")
        if isinstance(created_at, str):
            try:
                created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()
            except ValueError:
                continue
        elif isinstance(created_at, datetime):
            created_at = created_at.date()
        if (
            isinstance(created_at, date)
            and (created_at.year, created_at.month) == (today.year, today.month)
            and entry.get("type") == "followup"
        ):
            return True
    return False


def needs_follow_up(risk: dict[str, Any], history: list[dict[str, Any]], today: date) -> bool:
    """Return whether a risk is open, not currently accepted, and lacks a monthly follow-up."""
    return (
        risk.get("status") != "closed"
        and not is_acceptance_current(risk, today)
        and not has_follow_up_this_month(history, today)
    )


def validate_risk_management(
    *, status: str, decision: str | None, decision_date: date | None, closure_note: str | None
) -> None:
    """Reject unsupported statuses and incomplete closure/acceptance data."""
    from app.domain.errors import InvalidOperationError

    if status not in RISK_STATUSES:
        raise InvalidOperationError("The vulnerability status is invalid")
    if decision is not None and decision not in RISK_DECISIONS:
        raise InvalidOperationError("The decision type is invalid")
    if status == "closed" and not (closure_note or "").strip():
        raise InvalidOperationError("Enter a closure validation note")
    if status == "accepted" and (decision not in RISK_DECISIONS or decision_date is None):
        raise InvalidOperationError("An acceptance requires a decision type and expiry date")
