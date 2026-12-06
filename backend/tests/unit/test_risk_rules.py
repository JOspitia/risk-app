from datetime import date

import pytest

from app.domain.errors import InvalidOperationError
from app.domain.services.risk_rules import (
    RISK_DECISIONS,
    has_follow_up_this_month,
    is_acceptance_current,
    is_overdue,
    needs_follow_up,
    validate_risk_management,
)

pytestmark = pytest.mark.unit


def test_open_risk_with_yesterdays_due_date_is_overdue() -> None:
    assert is_overdue({"status": "in_remediation", "target_date": "2026-11-28"}, date(2026, 11, 29))


def test_due_today_is_not_overdue_and_closed_risk_never_expires() -> None:
    today = date(2026, 11, 29)
    assert not is_overdue({"status": "open", "target_date": today.isoformat()}, today)
    assert not is_overdue({"status": "closed", "target_date": "2026-11-01"}, today)


def test_current_acceptance_requires_type_and_due_date_today_or_later() -> None:
    today = date(2026, 11, 29)
    assert is_acceptance_current(
        {"status": "accepted", "decision": "remediation", "decision_at": "2026-11-29"}, today
    )
    assert not is_acceptance_current(
        {"status": "accepted", "decision": None, "decision_at": "2026-12-01"}, today
    )
    assert not is_acceptance_current(
        {"status": "accepted", "decision": "exception", "decision_at": "2026-11-29"}, today
    )
    assert not is_acceptance_current(
        {"status": "accepted", "decision": "acceptance", "decision_at": "2026-11-28"}, today
    )


def test_the_domain_vocabulary_is_acceptance_and_remediation() -> None:
    assert RISK_DECISIONS == ("acceptance", "remediation")


def test_management_refuses_a_decision_outside_the_vocabulary_for_any_status() -> None:
    for status in ("open", "in_remediation", "pending_retest", "pending_validation"):
        with pytest.raises(InvalidOperationError):
            validate_risk_management(
                status=status, decision="exception", decision_date=None, closure_note=None
            )


def test_follow_up_in_current_month_covers_month_but_other_types_do_not() -> None:
    today = date(2026, 11, 29)
    history = [
        {"type": "followup", "created_at": "2026-11-03T10:00:00Z"},
        {"type": "status", "created_at": "2026-11-28T10:00:00Z"},
    ]
    assert has_follow_up_this_month(history, today)
    assert not has_follow_up_this_month(
        [{"type": "followup", "created_at": "2026-10-31T23:59:00Z"}], today
    )


def test_follow_up_requirement_omits_closed_risks_and_current_acceptances() -> None:
    today = date(2026, 11, 29)
    assert not needs_follow_up({"status": "closed"}, [], today)
    assert not needs_follow_up(
        {"status": "accepted", "decision": "acceptance", "decision_at": "2026-12-01"},
        [],
        today,
    )
    assert not needs_follow_up(
        {"status": "open"}, [{"type": "followup", "created_at": "2026-11-01T00:00:00Z"}], today
    )
    assert needs_follow_up({"status": "open"}, [], today)


def test_management_rejects_closure_without_note_and_acceptance_without_due_date() -> None:
    import pytest

    from app.domain.errors import InvalidOperationError

    with pytest.raises(InvalidOperationError, match="closure validation"):
        validate_risk_management(
            status="closed", decision=None, decision_date=None, closure_note=" "
        )
    with pytest.raises(InvalidOperationError, match="expiry date"):
        validate_risk_management(
            status="accepted", decision="acceptance", decision_date=None, closure_note=None
        )
