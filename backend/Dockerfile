# =============================================================================
# Backend Dockerfile
#
# What this is and is not (ADR-07, ARCHITECTURE.md section 9.1):
#
# - **Vercel does not run this Dockerfile in production.** Vercel's Python runtime
#   builds from source. V1 production is Vercel + Supabase.
# - This Dockerfile has two specific purposes:
#   1. **A reproducible local environment**, identical to production, without
#      requiring developers to install Python 3.14.10 and its dependencies.
#   2. **A prepared path to a private server.** If hosted mode is added later
#      (the ETL worker with an LLM at level 4), the image already exists and is tested.
#
# The image contains neither database code nor secrets: the backend connects to
# Supabase over HTTP (ADR-04), so it only needs environment variables.
#
# -----------------------------------------------------------------------------
# OPTIMIZATIONS AND WHY
#
# - **Multi-stage**: the dependency stage includes the compiler and headers that
#   `uv` needs to resolve packages with native code. The final stage does not.
# - **`uv` is not in the final image**: it is 43.8 MB and is not used at runtime.
#   It is only needed during the build.
# - **The `uv` cache is removed after installation**: downloaded packages are
#   already installed in `.venv`. Otherwise the image would contain two copies.
# - **Layer caching by directory**: files are copied from least to most likely to
#   change. `pyproject.toml` changes quarterly; `app/` changes daily. Copying the
#   code first would invalidate the dependency layer after every code change.
# - **Copy with `--chown` once**: files arrive with the correct owner, avoiding an
#   additional recursive `chown` operation on every image file.
# - **No `--no-cache` in `uv sync`**: `uv` downloads only missing packages.
# - **One `COPY` per group**: each `COPY` adds a history layer. Fewer layers mean
#   less metadata to store.
# - **Unprivileged user**: the process does not run as `root`. A compromised
#   process does not also gain control of the filesystem.
#
# What is **not** optimized, and why: `.venv` is 124 MB, mostly transitive
# dependencies of the Supabase SDK (`opentelemetry`, `sentry_sdk`, `google`, `rich`,
# `pygments`, `uvloop`, `cryptography`). Removing these packages would require
# trimming the SDK, a direct project dependency (ADR-05). Image size must not cost
# functionality.
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: dependencies
#
# Resolve and install dependencies **before** copying the code. This lets the
# dependency layer be reused after code changes.
# -----------------------------------------------------------------------------
FROM python:3.14.10-slim AS deps

# `uv` resolves and installs dependencies. Pin its exact version: a moving tool
# changes the result without an explicit decision.
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Only dependency files: this layer is invalidated only when pins change, not
# when application code changes.
#
# `uv.lock` is required: `uv sync --frozen` refuses to install without it. Without
# the lock file, builds on different days could install different versions.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev \
    && uv cache clean --force

# -----------------------------------------------------------------------------
# Stage 2: application
# -----------------------------------------------------------------------------
FROM python:3.14.10-slim AS runtime

# System user. The image does not run as `root`: a compromised process does not
# also gain control of the filesystem.
RUN groupadd --system --gid 1001 riskapp \
    && useradd --system --uid 1001 --gid riskapp --create-home riskapp

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Dependencies first, as in the previous stage. Copy them from the deps stage
# with `--chown` so they already have the correct owner.
COPY --from=deps --chown=riskapp:riskapp /app/.venv /app/.venv

# Then copy the code with `--chown`: files arrive with their final owner, so no
# recursive `chown` is needed afterward.
COPY --chown=riskapp:riskapp app/ ./app/
COPY --chown=riskapp:riskapp scripts/ ./scripts/
COPY --chown=riskapp:riskapp api/ ./api/

USER riskapp

EXPOSE 8000

# The health check matches the deployment check: if the API does not respond,
# the container is not ready.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import httpx,sys; sys.exit(0 if httpx.get('http://127.0.0.1:8000/health').status_code==200 else 1)"

# `uvicorn` uses `--host 0.0.0.0` because the app must listen beyond localhost
# inside the container for the published port to be reachable.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
