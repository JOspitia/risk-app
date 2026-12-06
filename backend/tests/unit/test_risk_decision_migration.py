"""The migration that renames the risk decision vocabulary.

The decision value is part of the data model and of the API contract, so the
migration, the RPC and the domain have to accept the same values. These tests
read the migration file and pin that agreement, so a future rename cannot
leave one of the three behind.
"""

from pathlib import Path

import pytest

from app.domain.services.risk_rules import RISK_DECISIONS

MIGRATIONS = Path(__file__).parents[3] / "supabase" / "migrations"
MIGRATION = MIGRATIONS / "042_risk_decision_remediation.sql"

pytestmark = pytest.mark.unit


def _migration_sql() -> str:
    return MIGRATION.read_text(encoding="utf-8")


def test_migration_renames_the_existing_rows_and_replaces_the_constraint() -> None:
    sql = _migration_sql()

    assert "drop constraint if exists risks_decision_check" in sql
    assert "update public.risks set decision = 'remediation' where decision = 'exception'" in sql
    assert "delete from public.risks" not in sql


def test_the_constraint_the_rpc_and_the_domain_accept_the_same_values() -> None:
    sql = _migration_sql()
    accepted = "('acceptance', 'remediation')"

    assert f"decision in {accepted}" in sql
    assert f"p_decision not in {accepted}" in sql
    assert accepted == "(" + ", ".join(f"'{value}'" for value in RISK_DECISIONS) + ")"
