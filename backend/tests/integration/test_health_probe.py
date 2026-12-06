"""The readiness probe reads the schema catalog as an anonymous visitor.

`GET /ready` is public: it reads `public.health` with the anonymous key, and
the view reads with the privileges of the querying role (`security_invoker`).
For the counts to be the real ones, the role and permission catalogs are
readable by `anon` (ADR-86).

These tests fail when the view goes back to reading with the privileges of
its owner, or when the read policy for `anon` is dropped: the probe would
then report an empty catalog.
"""

from __future__ import annotations

import httpx
import pytest

from app.config import Config

pytestmark = pytest.mark.integration


def test_the_probe_reads_the_real_counts_with_the_anonymous_key(local_config: Config) -> None:
    response = httpx.get(
        f"{local_config.supabase_url}/rest/v1/health",
        params={"select": "roles_loaded,permissions_loaded"},
        headers={"apikey": local_config.supabase_anon_key},
        timeout=15,
    )

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["roles_loaded"] > 0
    assert rows[0]["permissions_loaded"] > 0


def test_the_catalog_is_readable_by_the_anonymous_visitor(local_config: Config) -> None:
    response = httpx.get(
        f"{local_config.supabase_url}/rest/v1/roles",
        params={"select": "key"},
        headers={"apikey": local_config.supabase_anon_key},
        timeout=15,
    )

    assert response.status_code == 200
    assert response.json()
