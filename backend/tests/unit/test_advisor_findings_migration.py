"""The migration that corrects the advisor findings.

The readiness probe reads the schema catalog with the querying role, and the
trigger functions are not callable by an anonymous visitor. Those are
properties of the database objects, so the migration file is what pins them:
the statements it declares are the ones the local and the cloud databases
received.
"""

from pathlib import Path

import pytest

MIGRATIONS = Path(__file__).parents[3] / "supabase" / "migrations"
MIGRATION = MIGRATIONS / "043_advisor_findings_health_view_and_acl.sql"

pytestmark = pytest.mark.unit


def _migration_sql() -> str:
    return MIGRATION.read_text(encoding="utf-8")


def test_the_health_view_reads_with_the_privileges_of_the_querying_role() -> None:
    sql = _migration_sql()

    assert "create or replace view public.health" in sql
    assert "with (security_invoker = true)" in sql


def test_the_catalogs_are_readable_by_the_role_the_probe_uses() -> None:
    sql = _migration_sql()

    assert "create policy roles_read_anon on public.roles" in sql
    assert "create policy permissions_read_anon on public.permissions" in sql
    assert "for select to anon" in sql


def test_the_session_claim_helper_has_a_fixed_search_path() -> None:
    sql = _migration_sql()

    assert "create or replace function security.token_session_id()" in sql
    assert "set search_path = ''" in sql


def test_the_trigger_functions_are_not_callable_by_an_anonymous_visitor() -> None:
    sql = _migration_sql()

    for function in ("protect_privileged_columns", "record_job_completion_activity"):
        assert f"revoke all on function public.{function}() from anon" in sql
