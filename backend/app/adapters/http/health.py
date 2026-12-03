"""Service health router.

It serves two purposes, so it lives in its own router instead of in `main.py`:

1. The container's **`HEALTHCHECK`** checks whether the process is alive. Without
   it, Docker cannot distinguish a starting container from a failed one.
2. The deployment checks readiness before routing traffic.

It **requires no authentication** and **exposes no system data**. It is the only
API route that responds without a token, so it cannot leak protected information.
It reports that the process started and configuration was read.

All business endpoints require a token and permission. This exception is
deliberate.

Both routes return the same **response envelope** as the rest of the API, so
clients use a single response shape even for an unauthenticated endpoint.

The router has **two probes**, and the separation is deliberate:

- `GET /health` is the **liveness probe**: it checks the process, not the
  database. The container's `HEALTHCHECK` uses it and checks only the exit code.
  If it depended on the database, a Supabase outage would repeatedly restart a
  healthy FastAPI container.
- `GET /ready` is the **readiness probe**: it checks the database. If Supabase
  is unavailable or the schema has not been applied, it returns 503 so the
  orchestrator stops routing traffic instead of restarting processes.

The decision is recorded in `docs/PENDING-DECISIONS.md` (DP-16) and
`docs/ARCHITECTURE.md` 8.1.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.adapters.http.responses import ApiResponse
from app.adapters.http.schemas.health import AvailabilityResource
from app.adapters.supabase.client import DataClient
from app.adapters.supabase.health import SupabaseHealthRepository
from app.application.use_cases.check_availability import CheckAvailability
from app.config import get_config

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> ApiResponse[dict[str, str]]:
    """Check that the process is alive.

    Return `200` with a minimal body. Deliberately **do not** check the Supabase
    connection: a database outage is a database issue, and a `/health` endpoint
    that depends on it would report the entire service as down and cause the
    orchestrator to restart healthy processes.
    """
    return ApiResponse.ok({"state": "ok"})


@router.get("/health/config")
async def health_config() -> ApiResponse[dict[str, str | bool]]:
    """Check that configuration was loaded and required values are present.

    Do not return configuration values, only whether they are present. Returning
    the Supabase URL or JWT issuer would leak infrastructure details to anyone
    who calls this route.
    """
    config = get_config()
    return ApiResponse.ok(
        {
            "state": "ok",
            "supabase_url_configured": bool(config.supabase_url),
            "anon_key_configured": bool(config.supabase_anon_key),
            "service_role_key_configured": bool(config.supabase_service_role_key),
        }
    )


@router.get("/ready")
async def ready(request: Request) -> ApiResponse[AvailabilityResource]:
    """Readiness probe: report whether the service can receive traffic.

    Unlike `/health`, this probe **checks the database**. It queries the public
    `public.health` view with the **public key**, never the service key. The
    service key bypasses RLS and would misrepresent what the server can access.

    Return 200 with the standard envelope when the database responds and the
    schema is applied; otherwise return 503. The 503 comes from the domain error
    domain's service-unavailable error, not an exception; the global handler maps it.

    Like `/health`, this platform probe requires no authentication. It returns
    system catalog counts, not personal data.
    """
    # The process client, **without a token**: the request uses the public key
    # (the client's `apikey`) and no `Authorization` header, so PostgREST treats
    # it as `anon`. The view is readable by `anon` and `authenticated`. The
    # service key must never be used here: it bypasses RLS and misrepresents
    # what the server can access.
    client = DataClient(http=request.app.state.http_client)
    use_case = CheckAvailability(health=SupabaseHealthRepository(client))
    result = await use_case.execute()
    return ApiResponse.ok(
        data=AvailabilityResource.from_model(result),
        message="Service is available",
    )
