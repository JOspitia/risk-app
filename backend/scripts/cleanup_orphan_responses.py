"""Finds and removes the PDF responses that no row points at any more.

The deletion of a report removes its response objects and their rows
(ADR-57). The objects that were left behind **before** that flow existed are
still in the `responses` bucket: the rows cascaded, the files stayed in
Storage forever. Nothing in the application can remove them, because the
policy of the bucket asks for a document that is not deleted, and their
document is a tombstone.

This script is the maintenance path for that leak. It is **read-only by
default**: it lists the objects of the bucket, compares them with the rows of
`risk_responses` and `pentest_responses`, and reports every object that no row
points at, or whose document is already deleted. With `--apply` it removes
those objects with the service role, which is the only credential that can
delete an object of a deleted document.

An object is an orphan when:

- no row of `risk_responses` or `pentest_responses` points at it, or
- its document is deleted, so no user can reach it anymore.

Credentials are never printed. They come from the environment
(`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`) or, when they are absent, from
the authenticated Supabase CLI session (see
`docs/CLOUD-DATABASE-OPERATIONS.md`, section 5.1).

Usage from `backend/`::

    uv run python -m scripts.cleanup_orphan_responses
    uv run python -m scripts.cleanup_orphan_responses --apply
    uv run python -m scripts.cleanup_orphan_responses --url https://<ref>.supabase.co

The exit code is 0 when there is nothing to clean, and 1 when there are
orphans and `--apply` was not used: the command is usable as a gate.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

import httpx

from scripts.audit_storage_usage import (
    _headers,
    collect_objects,
    resolve_credentials,
)

BUCKET = "responses"
PAGES = 1000


def _rest_rows(
    client: httpx.Client,
    rest_url: str,
    key: str,
    table: str,
    columns: str,
    filters: str = "",
) -> list[dict[str, Any]]:
    """Read the rows of a table with the service role."""
    query = f"{rest_url}/{table}?select={columns}"
    if filters:
        query = f"{query}&{filters}"
    response = client.get(query, headers=_headers(key))
    response.raise_for_status()
    payload = response.json()
    return payload if isinstance(payload, list) else []


def _all_rows(
    client: httpx.Client,
    rest_url: str,
    key: str,
    table: str,
    columns: str,
) -> list[dict[str, Any]]:
    """Read every row of a table, page by page."""
    rows: list[dict[str, Any]] = []
    start = 0
    while True:
        page = _rest_rows(
            client,
            rest_url,
            key,
            table,
            columns,
            f"limit={PAGES}&offset={start}",
        )
        rows.extend(page)
        if len(page) < PAGES:
            return rows
        start += PAGES


def _document_of(path: str, risk_documents: dict[str, str]) -> str | None:
    """The document a response object belongs to, when it can be told.

    The path of a finding is `{user}/{risk}/{file}` and the path of a pentest
    is `{user}/pentest/{document}/{file}`.
    """
    parts = path.split("/")
    if len(parts) >= 3 and parts[1] == "pentest":
        return parts[2]
    if len(parts) >= 3:
        return risk_documents.get(parts[1])
    return None


def find_orphans(
    client: httpx.Client,
    project_url: str,
    key: str,
) -> list[tuple[str, str]]:
    """Return the orphaned objects of the bucket, with the reason of each."""
    storage_url = f"{project_url.rstrip('/')}/storage/v1"
    rest_url = f"{project_url.rstrip('/')}/rest/v1"
    # The paths of the responses are nested by folder, so the bucket is walked.
    paths = [path for path, _ in collect_objects(client, storage_url, key, BUCKET)]

    pointed: set[str] = set()
    for table in ("risk_responses", "pentest_responses"):
        for row in _all_rows(client, rest_url, key, table, "file_path"):
            value = row.get("file_path")
            if isinstance(value, str):
                pointed.add(value)

    risk_documents = {
        str(row["id"]): str(row["document_id"])
        for row in _all_rows(client, rest_url, key, "risks", "id,document_id")
        if row.get("id") and row.get("document_id")
    }
    deleted_documents = {
        str(row["id"])
        for row in _all_rows(client, rest_url, key, "documents", "id,deleted_at")
        if row.get("deleted_at")
    }

    orphans: list[tuple[str, str]] = []
    for path in paths:
        if path not in pointed:
            orphans.append((path, "no row points at this object"))
            continue
        document_id = _document_of(path, risk_documents)
        if document_id is not None and document_id in deleted_documents:
            orphans.append((path, "the document is deleted"))
    return orphans


def remove_objects(
    client: httpx.Client,
    project_url: str,
    key: str,
    paths: list[str],
) -> None:
    """Remove the objects with the service role."""
    storage_url = f"{project_url.rstrip('/')}/storage/v1"
    for path in paths:
        response = client.request(
            "DELETE",
            f"{storage_url}/object/{BUCKET}",
            headers=_headers(key),
            json={"prefixes": [path]},
        )
        response.raise_for_status()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=None, help="The URL of the Supabase project")
    parser.add_argument("--key", default=None, help="The service role key")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Remove the orphans. Without it, the script only reports them.",
    )
    arguments = parser.parse_args()

    url, key = resolve_credentials(arguments.url, arguments.key)
    with httpx.Client(timeout=60.0) as client:
        orphans = find_orphans(client, url, key)
        if not orphans:
            print(f"orphans in the `{BUCKET}` bucket: 0")
            print("result: nothing to clean")
            return 0
        print(f"orphans in the `{BUCKET}` bucket: {len(orphans)}")
        for path, reason in orphans:
            print(f"  {path}: {reason}")
        if not arguments.apply:
            print("\nresult: there are orphans; run again with --apply to remove them")
            return 1
        remove_objects(client, url, key, [path for path, _ in orphans])
    print(f"removed: {len(orphans)}")
    print("result: the orphans were removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
