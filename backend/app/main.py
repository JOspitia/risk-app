"""Application composition root: connect the components here.

This is the **only** place that knows FastAPI, adapters, and use cases exist.
Everything else works through ports.

Startup **fails** when a required environment variable is missing. An
incomplete configuration that starts is worse than one that fails immediately,
because the failure would otherwise appear in production instead of development.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.adapters.http.error_handlers import register_handlers
from app.adapters.http.health import router as health_router
from app.adapters.http.middleware import AuditContextMiddleware
from app.adapters.http.routers.auth import router as router_auth
from app.adapters.http.routers.configuration import router as router_configuration
from app.adapters.http.routers.dashboard import router as router_dashboard
from app.adapters.http.routers.documents import router as router_documents
from app.adapters.http.routers.inference import router as router_inference
from app.adapters.http.routers.jobs import router as router_jobs
from app.adapters.http.routers.permissions import router as permissions_router
from app.adapters.http.routers.reanalysis import router as router_reanalysis
from app.adapters.http.routers.risks import router as router_risks
from app.adapters.http.routers.roles import router as router_roles
from app.adapters.http.routers.saved_risk_views import router as router_saved_risk_views
from app.adapters.http.routers.templates import router as router_templates
from app.adapters.http.routers.users import router as router_users
from app.adapters.supabase.client import create_http_client
from app.config import Config, get_config

logger = logging.getLogger(__name__)


def _operation_id(route: APIRoute) -> str:
    """Build stable, English OpenAPI operation IDs from the public route."""
    method = min(route.methods or {"GET"}).lower()
    path = re.sub(r"\{[^}]+\}", "by_id", route.path).strip("/").replace("/", "_")
    return f"{method}_{path}"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup and shutdown.

    Shutdown closes the Supabase HTTP client. Otherwise, the process exits with
    an open connection and `docker compose down` takes longer.
    """
    config: Config = app.state.config
    logging.basicConfig(
        level=config.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger.info("Risk-app starting up. JWT issuer: %s", config.jwt_issuer)

    yield

    http_client: httpx.AsyncClient | None = app.state.http_client
    if http_client is not None:
        await http_client.aclose()
    logger.info("Risk-app shutting down")


def create_app(
    config: Config | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    """Build the FastAPI application.

    Routers are mounted here. Each endpoint is defined in its router, and all
    routers are registered in one place: scattered registration makes it
    impossible to answer "which endpoints exist?".

    `config` and `http_client` can be injected to test the application without
    a network or database. By default, they are loaded from the environment.
    """
    config = config or get_config()
    http_client = http_client or create_http_client(
        config.supabase_url,
        config.supabase_anon_key,
    )

    app = FastAPI(
        title="Risk-app",
        description="Private document analysis API.",
        version="0.1.0",
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )

    app.state.config = config
    app.state.http_client = http_client

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register the authentication filter **exactly once**:
    # registering it twice doubles the work per request and creates two
    # audit contexts (`SKILL.md` 7).
    app.add_middleware(
        AuditContextMiddleware,
        config=config,
    )

    # Use a single error handler: the envelope is the same for success and
    # error responses (Gate 5).
    register_handlers(app)

    # Mount the routers here. Registration is centralized: each router is added
    # in one place, making it easy to answer "which endpoints exist?".
    app.include_router(health_router)
    app.include_router(router_auth)
    app.include_router(router_roles)
    app.include_router(permissions_router)
    app.include_router(router_users)
    app.include_router(router_configuration)
    app.include_router(router_documents)
    app.include_router(router_inference)
    app.include_router(router_reanalysis)
    app.include_router(router_templates)
    app.include_router(router_jobs)
    # Register the static saved-views path before the findings' /{risk_id} route.
    app.include_router(router_saved_risk_views)
    app.include_router(router_risks)
    app.include_router(router_dashboard)

    return app


app = create_app()
