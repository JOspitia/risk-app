"""Audits the Storage buckets of a Supabase project: object count and total size.

The free-plan storage quota of a project is 1 GB (the project's own buckets are
`documents` and `responses`, plus the `documentos`/`respuestas` pairs of the
seeded demo). The gate "the usage of the 1 GB bucket is monitored so it does
not fill during the demo" needs a repeatable check, not a one-off reading, so
this script reports the usage and **fails** when the total size reaches the
quota.

The script is read-only: it lists the buckets and their objects and never
writes, moves, or deletes anything.

Credentials are never printed. They come from the environment
(`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`) or, when they are absent, from
the authenticated Supabase CLI session
(`supabase projects api-keys --reveal`, see
`docs/CLOUD-DATABASE-OPERATIONS.md`, section 5.1).

Usage from `backend/`::

    uv run python -m scripts.audit_storage_usage
    uv run python -m scripts.audit_storage_usage --quota-bytes 1073741824
    uv run python -m scripts.audit_storage_usage --url https://<ref>.supabase.co

The exit code is 0 when the usage is below the quota and 1 when it is not, so
the command can be used as a pre-demo gate.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Any

import httpx

DEFAULT_QUOTA_BYTES = 1024 * 1024 * 1024
BUCKET_LIST_PAGE_SIZE = 1000


def cli_service_role_key() -> str | None:
    """Reads the `service_role` key from the authenticated CLI session."""
    for entry in cli_api_keys():
        name = entry.get("name") or entry.get("type")
        if name == "service_role":
            return entry.get("api_key") or entry.get("key")
    return None


def cli_api_keys() -> list[dict[str, Any]]:
    """Returns the API key entries of the authenticated CLI session."""
    try:
        completed = subprocess.run(
            [
                "supabase",
                "projects",
                "api-keys",
                "--reveal",
                "--output-format",
                "json",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return []
    try:
        payload: Any = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return []
    entries = payload.get("api_keys") or payload.get("keys") or []
    if isinstance(entries, dict):
        entries = entries.get("api_keys", [])
    return [entry for entry in entries if isinstance(entry, dict)]


def cli_linked_project_url() -> str | None:
    """Returns the URL of the project the CLI session has linked."""
    try:
        completed = subprocess.run(
            ["supabase", "projects", "list", "--output-format", "json"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    try:
        payload: Any = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return None
    projects = payload.get("projects") or []
    for project in projects:
        if project.get("linked"):
            return f"https://{project['ref']}.supabase.co"
    return None


def _is_local(url: str) -> bool:
    return any(host in url for host in ("127.0.0.1", "localhost"))


def resolve_credentials(url: str | None, key: str | None) -> tuple[str, str]:
    resolved_url = url or ""
    resolved_key = key or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""
    if not resolved_key:
        resolved_key = cli_service_role_key() or ""
    if not resolved_url:
        environment_url = os.environ.get("SUPABASE_URL") or ""
        # A local URL in the environment does not match a cloud key: prefer the
        # linked project of the CLI session in that case.
        if environment_url and not _is_local(environment_url):
            resolved_url = environment_url
        else:
            resolved_url = cli_linked_project_url() or environment_url
    if not resolved_url or not resolved_key:
        raise SystemExit(
            "Missing credentials: pass --url and --key, set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY, or sign in to the Supabase CLI."
        )
    return resolved_url, resolved_key


def _headers(key: str) -> dict[str, str]:
    return {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }


def list_objects(
    client: httpx.Client, base_url: str, key: str, bucket: str, prefix: str
) -> list[dict[str, Any]]:
    response = client.post(
        f"{base_url}/object/list/{bucket}",
        headers=_headers(key),
        json={"prefix": prefix, "limit": BUCKET_LIST_PAGE_SIZE},
    )
    response.raise_for_status()
    payload = response.json()
    return payload if isinstance(payload, list) else []


def object_size(client: httpx.Client, base_url: str, key: str, bucket: str, path: str) -> int:
    response = client.get(f"{base_url}/object/info/{bucket}/{path}", headers=_headers(key))
    if response.status_code != 200:
        return 0
    payload = response.json()
    return int(payload.get("size") or 0)


def collect_objects(
    client: httpx.Client, base_url: str, key: str, bucket: str, prefix: str = ""
) -> list[tuple[str, int]]:
    """Walks the bucket recursively; the object paths are nested by folder."""
    found: list[tuple[str, int]] = []
    for entry in list_objects(client, base_url, key, bucket, prefix):
        name = entry.get("name") or ""
        if not name:
            continue
        path = f"{prefix}{name}"
        if list_objects(client, base_url, key, bucket, f"{path}/"):
            found.extend(collect_objects(client, base_url, key, bucket, f"{path}/"))
        else:
            found.append((path, object_size(client, base_url, key, bucket, path)))
    return found


def audit(url: str, key: str) -> list[dict[str, Any]]:
    base_url = f"{url.rstrip('/')}/storage/v1"
    with httpx.Client(timeout=60) as client:
        response = client.get(f"{base_url}/bucket", headers=_headers(key))
        response.raise_for_status()
        buckets = response.json()
        report: list[dict[str, Any]] = []
        for bucket in buckets:
            name = bucket.get("name")
            objects = collect_objects(client, base_url, key, name)
            report.append(
                {
                    "bucket": name,
                    "public": bucket.get("public"),
                    "file_size_limit_bytes": bucket.get("file_size_limit"),
                    "objects": len(objects),
                    "total_bytes": sum(size for _, size in objects),
                }
            )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=None, help="Supabase project URL")
    parser.add_argument("--key", default=None, help="Service role key")
    parser.add_argument(
        "--quota-bytes",
        type=int,
        default=DEFAULT_QUOTA_BYTES,
        help="Quota in bytes (default: 1 GiB)",
    )
    parser.add_argument("--json", action="store_true", help="Print the raw report")
    arguments = parser.parse_args()

    url, key = resolve_credentials(arguments.url, arguments.key)
    report = audit(url, key)
    total = sum(entry["total_bytes"] for entry in report)
    threshold = arguments.quota_bytes

    if arguments.json:
        print(json.dumps({"buckets": report, "total_bytes": total}, indent=2))
    else:
        for entry in report:
            print(
                f"{entry['bucket']}: {entry['objects']} object(s), "
                f"{entry['total_bytes']} bytes "
                f"(per-file limit {entry['file_size_limit_bytes']} bytes)"
            )
        print(f"total: {total} bytes of {threshold} bytes ({total / threshold:.2%})")

    if total >= threshold:
        print("The storage usage reached the quota.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
