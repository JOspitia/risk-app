"""Measures the API latency under the expected load of the demo.

The deployment target is a serverless function whose default limit is 300
seconds per request, so the gate "the API responds in under 300 seconds under
expected load" needs a measurement, not an opinion.

**Expected load** is the concurrency the demo produces: ten concurrent clients
(a demo room seats about ten analysts) issuing the read mix the interface
uses, for one minute. The measurement is a floor for the contract, not a
performance benchmark: it proves that no request reaches the 300-second limit
and that no request fails with a 5xx.

The script is read-only: it signs in, reads, and reports. It creates a local
test user when the credentials are not supplied, and it never touches the
archived files.

Usage from `backend/`::

    uv run python -m scripts.load_test_api --create-user
    uv run python -m scripts.load_test_api --email <email> --password <password>
    uv run python -m scripts.load_test_api --duration 120 --concurrency 20

The exit code is 0 when every request answered in under the threshold and no
request failed with a 5xx, and 1 otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

DEFAULT_THRESHOLD_SECONDS = 300.0
DEFAULT_CONCURRENCY = 10
DEFAULT_DURATION_SECONDS = 60
READ_PATHS = (
    "/health",
    "/api/v1/auth/me",
    "/api/v1/documents",
    "/api/v1/jobs",
)


@dataclass
class Outcome:
    latencies: list[float] = field(default_factory=list)
    statuses: dict[int, int] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)


def cli_output(arguments: list[str]) -> str | None:
    import subprocess

    try:
        completed = subprocess.run(
            arguments, capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return completed.stdout


def cli_value(key: str) -> str | None:
    raw = cli_output(["supabase", "status", "-o", "env"]) or ""
    for line in raw.splitlines():
        name, _, value = line.partition("=")
        if name.strip() == key:
            return value.strip().strip('"')
    return None


def cli_service_role_key() -> str | None:
    raw = cli_output(
        ["supabase", "projects", "api-keys", "--reveal", "--output-format", "json"]
    )
    if not raw:
        return None
    try:
        payload: Any = json.loads(raw)
    except json.JSONDecodeError:
        return None
    entries = payload.get("api_keys") or payload.get("keys") or []
    for entry in entries:
        if (entry.get("name") or entry.get("type")) == "service_role":
            return entry.get("api_key") or entry.get("key")
    return None


async def create_user(supabase_url: str, service_role: str) -> tuple[str, str]:
    """Creates a confirmed local user and returns its email and password."""
    email = f"load-test-{uuid.uuid4().hex[:12]}@example.com"
    password = uuid.uuid4().hex + "Aa1!"
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{supabase_url}/auth/v1/admin/users",
            headers={
                "apikey": service_role,
                "Authorization": f"Bearer {service_role}",
                "Content-Type": "application/json",
            },
            json={"email": email, "password": password, "email_confirm": True},
        )
        response.raise_for_status()
    return email, password


async def register_profile(
    supabase_url: str, service_role: str, email: str, password: str
) -> str:
    """Registers the profile and the membership of the test user.

    The application creates the profile when a user signs up; a user created
    through the admin API has none, and the API answers 403 to a user without
    a profile. The organization is the first one of the project, or a new one
    when the project has none.
    """
    rest = f"{supabase_url}/rest/v1"
    headers = {
        "apikey": service_role,
        "Authorization": f"Bearer {service_role}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        users = await client.get(
            f"{rest}/profiles?email=eq.{email}&select=id", headers=headers
        )
        rows = users.json() if users.status_code == 200 else []
        user_id: str | None = rows[0]["id"] if rows else None
        if user_id is None:
            listing = await client.get(
                f"{supabase_url}/auth/v1/admin/users?per_page=200",
                headers={
                    "apikey": service_role,
                    "Authorization": f"Bearer {service_role}",
                },
            )
            for entry in listing.json().get("users", []):
                if entry.get("email") == email:
                    user_id = entry["id"]
                    break
        if user_id is None:
            raise SystemExit("The created user could not be read back.")

        organizations = await client.get(
            f"{rest}/organizations?select=id&limit=1", headers=headers
        )
        organization_rows = organizations.json() if organizations.status_code == 200 else []
        if organization_rows:
            organization_id = organization_rows[0]["id"]
        else:
            created = await client.post(
                f"{rest}/organizations",
                headers=headers,
                json={"name": "Load Test", "slug": f"load-test-{uuid.uuid4().hex[:8]}"},
            )
            created.raise_for_status()
            organization_id = created.json()[0]["id"]

        profile = await client.post(
            f"{rest}/profiles",
            headers=headers,
            json={
                "id": user_id,
                "organization_id": organization_id,
                "role": "analyst",
                "first_name": "Load",
                "last_name": "Test",
                "email": email,
                "must_change_password": False,
                "active": True,
            },
        )
        profile.raise_for_status()
        membership = await client.post(
            f"{rest}/organization_members",
            headers=headers,
            json={
                "organization_id": organization_id,
                "user_id": user_id,
                "role": "analyst",
            },
        )
        membership.raise_for_status()
    return user_id


async def delete_user(supabase_url: str, service_role: str, user_id: str) -> None:
    """Removes the test user and its rows."""
    rest = f"{supabase_url}/rest/v1"
    headers = {
        "apikey": service_role,
        "Authorization": f"Bearer {service_role}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        await client.delete(f"{rest}/organization_members?user_id=eq.{user_id}", headers=headers)
        await client.delete(f"{rest}/profiles?id=eq.{user_id}", headers=headers)
        await client.delete(
            f"{supabase_url}/auth/v1/admin/users/{user_id}",
            headers={
                "apikey": service_role,
                "Authorization": f"Bearer {service_role}",
            },
        )


async def sign_in(supabase_url: str, anon_key: str, email: str, password: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{supabase_url}/auth/v1/token?grant_type=password",
            headers={"apikey": anon_key, "Content-Type": "application/json"},
            json={"email": email, "password": password},
        )
        response.raise_for_status()
        payload = response.json()
    token = payload.get("access_token")
    if not token:
        raise SystemExit("The authentication response carried no access token.")
    return token


async def worker(
    client: httpx.AsyncClient,
    base_url: str,
    token: str,
    outcome: Outcome,
    deadline: float,
) -> None:
    headers = {"Authorization": f"Bearer {token}"}
    index = 0
    while time.monotonic() < deadline:
        path = READ_PATHS[index % len(READ_PATHS)]
        index += 1
        started = time.monotonic()
        try:
            response = await client.get(f"{base_url}{path}", headers=headers)
        except httpx.HTTPError as error:
            outcome.failures.append(f"{path}: {error.__class__.__name__}")
            continue
        elapsed = time.monotonic() - started
        outcome.latencies.append(elapsed)
        status = response.status_code
        outcome.statuses[status] = outcome.statuses.get(status, 0) + 1
        if status >= 500:
            outcome.failures.append(f"{path}: HTTP {status}")


async def measure(
    base_url: str, token: str, concurrency: int, duration: int, threshold: float
) -> Outcome:
    outcome = Outcome()
    deadline = time.monotonic() + duration
    async with httpx.AsyncClient(timeout=httpx.Timeout(300.0)) as client:
        await asyncio.gather(
            *[
                worker(client, base_url, token, outcome, deadline)
                for _ in range(concurrency)
            ]
        )
    return outcome


def report(outcome: Outcome, threshold: float) -> bool:
    if not outcome.latencies:
        print("No request completed.", file=sys.stderr)
        return False
    ordered = sorted(outcome.latencies)
    p50 = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
    worst = ordered[-1]
    print(f"requests: {len(ordered)}")
    print(f"p50: {p50:.3f} s")
    print(f"p95: {p95:.3f} s")
    print(f"max: {worst:.3f} s (threshold {threshold:.0f} s)")
    print(f"statuses: {dict(sorted(outcome.statuses.items()))}")
    if outcome.failures:
        print(f"failures: {len(outcome.failures)}")
        for failure in outcome.failures[:10]:
            print(f"  {failure}")
    passed = worst < threshold and not outcome.failures
    print("result:", "pass" if passed else "fail")
    return passed


async def run(arguments: argparse.Namespace) -> bool:
    supabase_url = arguments.supabase_url or cli_value("API_URL") or ""
    anon_key = arguments.anon_key or cli_value("ANON_KEY") or ""
    if not supabase_url or not anon_key:
        raise SystemExit(
            "The Supabase URL and the anon key are required: pass --supabase-url and "
            "--anon-key, or run the command where `supabase status` reports them."
        )
    email, password = arguments.email, arguments.password
    user_id: str | None = None
    service_role: str | None = None
    if arguments.create_user:
        service_role = cli_value("SERVICE_ROLE_KEY") or os.environ.get(
            "SUPABASE_SERVICE_ROLE_KEY"
        ) or cli_service_role_key() or ""
        if not service_role:
            raise SystemExit(
                "The service role key is required to create the test user: sign in to "
                "the Supabase CLI or set SUPABASE_SERVICE_ROLE_KEY."
            )
        email, password = await create_user(supabase_url, service_role)
        user_id = await register_profile(supabase_url, service_role, email, password)
    if not email or not password:
        raise SystemExit(
            "Provide --email and --password, or --create-user to create a test user."
        )
    token = await sign_in(supabase_url, anon_key, email, password)
    try:
        outcome = await measure(
            arguments.url,
            token,
            arguments.concurrency,
            arguments.duration,
            arguments.threshold,
        )
    finally:
        if user_id and service_role:
            await delete_user(supabase_url, service_role, user_id)
    return report(outcome, arguments.threshold)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--supabase-url", default=None)
    parser.add_argument("--anon-key", default=None)
    parser.add_argument("--email", default=None)
    parser.add_argument("--password", default=None)
    parser.add_argument(
        "--create-user",
        action="store_true",
        help="Create a confirmed test user with the service role key",
    )
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--duration", type=int, default=DEFAULT_DURATION_SECONDS)
    parser.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_THRESHOLD_SECONDS,
        help="Maximum accepted latency in seconds (default: 300)",
    )
    arguments = parser.parse_args()
    return 0 if asyncio.run(run(arguments)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
