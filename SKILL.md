---
name: riskapp-architecture
description: |
  Method and code contracts for the Risk-app project (private document analysis:
   FastAPI + Vue + Supabase). Defines the nine API contracts (Request, Controller, Service,
   Repository, Model, Resource, Response, Exception, and Auth filter), the dependency
   invariant, per-entity decision gate, security baseline, transactions, pagination, audit
   context, ETL/LLM pipeline rules, Vue conventions, test strategy, and verification gates.
  Trigger on: "create an endpoint", "add an entity", "review the architecture", "why does
  the router call the repository", "what folder structure do we use", "how do I build the
  repository", "write the use case", "project rules", "what should I review before
  delivery", "backend structure", "frontend conventions", "refactor the pipeline", "new
  table", "migration".
  Also use when adding an endpoint, use case, port, adapter, migration, extraction template,
  or screen. Use to review existing project code against these contracts before completion.
   Do NOT use for: projects other than Risk-app, architecture decisions (recorded in
   docs/ARCHITECTURE.md and docs/PENDING-DECISIONS.md), or MGA assignment delivery.
---

# Risk-app — Method and Code Contracts

This document defines the project's **code requirements**. It says how code is written, not
what is built: the product is described in `docs/PRODUCT-CONTEXT.md` and technical decisions
are in `docs/ARCHITECTURE.md`.

The central idea: **each component has exactly one job, dependencies point in one direction,
and each piece of logic has one home.**

---

## Contents

1. [The nine contracts](#1-the-nine-contracts)
2. [Entity decision gate](#2-entity-decision-gate)
3. [Quick start: setting up a new project](#3-quick-start-setting-up-a-new-project)
4. [Data rules](#4-data-rules)
5. [Security baseline](#5-security-baseline)
6. [Transactions](#6-transactions)
7. [Dependency injection](#7-dependency-injection)
8. [Pagination](#8-pagination)
9. [Audit context](#9-audit-context)
10. [ETL and LLM pipeline](#10-etl-and-llm-pipeline)
11. [Frontend conventions](#11-frontend-conventions-vue-35)
12. [Common hard-won lessons](#12-common-hard-won-lessons)
13. [Testing strategy](#13-testing-strategy)
14. [Verification checklist](#14-verification-checklist)
15. [How we work: stories guide, the checklist verifies](#15-how-we-work-stories-guide-the-checklist-verifies)
16. [Readiness gate: is the backend ready for a frontend?](#16-readiness-gate-is-the-backend-ready-for-a-frontend)
17. [Adding a new entity](#17-adding-a-new-entity)
18. [References](#18-references)

---

## 1. The nine contracts

### 1.1 The invariant

```
Request HTTP
    |
    v
[Inbound adapter]       <- FastAPI router: validates, orchestrates, selects status
    |
    v
[Use case]               <- business logic, transaction, authorization
    |
    v
[Ports]                  <- interfaces defined by the domain
    |
    v
[Outbound adapters]      <- Supabase, LLM, storage, queue
    |
    v
[Domain entity]
```

**Dependencies point inward, in one direction only.**

- The router may call the use case. It **must not** call the repository.
- The use case may call ports. It **must not** know about HTTP, JSON, or SQL.
- The output adapter implements a port. It makes **no decisions**: it maps rows, not policies.
- The domain knows no framework: not FastAPI, SQLAlchemy, or Pydantic.

> The most common violation is a router querying the repository to check ownership or
> existence. That is business logic dressed up as a controller. It belongs in the use case.

### 1.2 Mapping table (layered <-> hexagonal)

The previous version of this guide specified a layered REST API. The contracts remain; the
vocabulary and the location of interfaces have changed.

| Original layer | Contract | Risk-app role | Location |
|---|---|---|---|
| Request | Input DTO | Adapter input schema | `adapters/http/schemas/` |
| Controller | Router | **Inbound adapter** | `adapters/http/routers/` |
| Service | Business logic | **Use case** | `application/use_cases/` |
| Service interface | Service contract | Use-case **port** | `domain/ports/` |
| Repository interface | Data contract | **Outbound port** | `domain/ports/` |
| Repository implementation | SQL | **Outbound adapter** | `adapters/supabase/` |
| Model | Entity | **Domain entity** | `domain/entities/` |
| Resource | Output DTO | Output mapper | `adapters/http/schemas/` |
| Response | Envelope | **API envelope** | `adapters/http/responses.py` |
| Exception | Domain errors | **Domain errors** + HTTP mapping | `domain/errors.py`, `adapters/http/error_handlers.py` |
| Auth filter | Authentication filter | **Middleware + guard** | `adapters/http/middleware.py`, `deps.py` |
| Audit context | Audit context | Cross-cutting context | `application/audit/` |
| Transaction manager | Unit of work | **Unit of work** (port) | `application/unit_of_work.py` |

**The dependency rule is the same in both styles.** The hexagonal version changes one thing:
**the domain defines the interface and the infrastructure implements it**, not the reverse.

### 1.3 Request (input DTO)

**Does:** receives client data; provides declarative validation and immutability.
**Does not:** contain business logic or access the database.
**Rule:** if it must be mutated after receipt, it is in the wrong place.

```python
# adapters/http/schemas/analysis.py
from pydantic import BaseModel, Field, field_validator

class CreateAnalysisRequest(BaseModel):
    """Input command. No business logic."""

    document_id: str = Field(description="UUID of the document to process")
    template_id: str | None = Field(
        default=None,
        description="Extraction template to apply. If omitted, use the active organization template",
    )

    model_config = {"extra": "forbid"}
```

`extra = "forbid"` is intentional: a client that sends an unknown key receives 422 rather
than a silent 400. This behavior is deliberate and documented.

### 1.4 Controller / input adapter

**Does:** receives the request, delegates validation, calls the use case, maps
domain -> Resource, selects the HTTP status, maps domain errors to status codes, and receives
the audit context.
**Does not:** contain business logic, SQL, ownership checks, or data transformations.
**Rule:** if this router could be copied to another project and only the business behavior
would change, it is in the wrong place.

```python
# adapters/http/routers/documents.py
from fastapi import APIRouter, Depends, status

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_document(
    cmd: CreateAnalysisRequest,
    ctx: AuditContext = Depends(audit_context),
    case: CreateDocument = Depends(create_document_case),
):
    """Registers a document and queues analysis. Returns 202; analysis is not completed here."""
    document = await case.execute(cmd, ctx)
    return ApiResponse.ok(
        data=DocumentResource.from_model(document),
        message="Document processing",
    )
```

The router **must not** contain `if user_id != document.user_id`, `await
repo.find_by_id(...)`, or a `try/except` that wraps errors in `HTTPException(500)`.

### 1.5 Service / use case

**Does:** implements actual business rules, normalization, multi-step orchestration,
transactions, business validation (duplicates, ownership, state transitions), and auditing.
**Does not:** handle HTTP, JSON, raw SQL, or construct Resources.
**Rule:** two or more database calls, or any conditional based on a database result, belongs
in a use case.

```python
# application/use_cases/create_document.py
from dataclasses import dataclass

@dataclass(frozen=True)
class CreateDocument:
    documents: DocumentRepository      # port
    documents_by_hash: DocumentsByHash  # port
    storage: Storage              # port
    queue: JobQueue                # port
    clock: Clock                       # port
    uow: UnitOfWork                    # port

    async def execute(self, cmd, ctx: AuditContext) -> Document:
        # 1. Business policy: do not process the same file twice.
        previous = await self.documents_by_hash.search(cmd.hash_sha256, ctx.user_id)
        if previous is not None:
            raise DuplicateDocumentError(previous.id)

        # 2. Business rule: the initial state is in_progress.
        document = Document(
            user_id=ctx.user_id,
            organization_id=ctx.organization_id,
            file_name=cmd.file_name,
            hash_sha256=cmd.hash_sha256,
            processing_mode=cmd.mode,
            status=DocumentStatus.IN_PROGRESS,
            created_at=self.clock.now(),
        )

        # 3. The use case, not the repository, opens the transaction.
        async with self.uow.transaction() as u:
            document_id = await u.documents.create(document)

        # 4. Queue the job. The pipeline does NOT run inside the request.
        await self.queue.enqueue(document_id=document_id)

        await ctx.audit.record("document.created", document_id)
        return document
```

> **Never wrap a domain error in a generic error.** Domain errors are unchecked and carry
> their own HTTP semantics. Catching one and converting it to `RuntimeError` prevents the
> global handler from recognizing it and degrades every business error to 500. This silently
> breaks error mapping.
> **Test:** trigger a domain error and assert the exact status code. If everything returns
> 500, an error was wrapped.

### 1.6 Repository / output port

**Does:** one query per method, row -> entity mapping, and connection handling.
**Does not:** contain business logic, chain repository methods, or branch on query results.
**Rule:** `list` / `get_by_id` / `create` / `update` / `delete` — one operation per method.

Two conventions apply:

- **One interface per repository.** This enables database-free tests and applies dependency
  inversion.
- **Session-aware variants.** Each write method receives the open session so the use case
  can include it in its transaction.

```python
# domain/ports/documents.py
from typing import Protocol, Sequence
from uuid import UUID

class DocumentRepository(Protocol):
    """Output port. Defined by the domain and implemented by the infrastructure."""

    async def list(
        self,
        user_id: UUID,
        organization_id: UUID | None,
        status: str | None,
        page: int,
        size: int,
    ) -> tuple[Sequence[Document], int]: ...

    async def get_by_id(self, document_id: UUID) -> Document | None: ...

    async def get_by_hash(
        self, hash_sha256: str, user_id: UUID
    ) -> Document | None: ...

    async def create(self, document: Document) -> UUID: ...

    async def mark_completed(
        self, document_id: UUID, total_pages: int
    ) -> None: ...

    async def mark_error(self, document_id: UUID, message: str) -> None: ...
```

```python
# adapters/supabase/documents.py
from supabase import AsyncClient

class DocumentRepositorySupabase:
    """Implements the port with the Supabase HTTP client (PostgREST).

    The request carries the user's JWT: PostgREST uses it to evaluate RLS policies.
    The repository therefore does not decide visibility.
    """

    def __init__(self, client: AsyncClient) -> None:
        self._client = client

    async def get_by_id(self, document_id: UUID) -> Document | None:
        response = await self._client.table("documents").select(
            "*",
        ).eq("id", str(document_id)).is_("deleted_at", "null").limit(1).execute()
        rows = response.data
        return map_to_entity(rows[0]) if rows else None
```

> **This adapter does not use SQLAlchemy or `asyncpg`.** Data access is over HTTP
> (ADR-04): the backend does not open a TCP connection to Postgres in the runtime path. This
> keeps the service stateless and portable to runtimes without persistent connections.
>
> **Atomicity still requires SQL**, which is why the RPC port exists: some operations must be
> transactional (registering a complete analysis, moving an analysis to history). PostgreSQL
> functions (`security definer`, with `set search_path = public` and their own permission
> checks) handle these operations through RPC. The transaction belongs inside the database.
> See section 6.1.
>
> **The repository maps rows, not policies.** RLS and permissions decide whether a document
> is visible; the repository only translates.

### 1.7 Model / domain entity

**Does:** represent the domain, remain immutable, and avoid framework annotations where
possible.
**Does not:** handle HTTP, JSON, SQL, or application logic. **Never handle serialization.**

```python
# domain/entities/document.py
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

class DocumentStatus(StrEnum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ERROR = "error"

@dataclass(frozen=True)
class Document:
    id: UUID
    user_id: UUID
    organization_id: UUID | None
    file_name: str
    hash_sha256: str
    total_pages: int | None
    processing_mode: str
    status: DocumentStatus
    error_message: str | None
    created_at: datetime
```

The entity does **not** contain `password_hash`, `deleted_at`, or internal audit columns.
Those belong to the persistence model, which is a separate concern.

### 1.8 Resource (output DTO) — the security boundary

**Does:** decides which fields leave the API, transforms formats (timestamp -> ISO-8601
string), and decouples API versioning from the domain.
**Does not:** contain business logic or access the database.
**Rule:** adding a field to the entity must **not** automatically add it to the Resource.

> **Never return a domain entity directly from a router.** That removes the only purpose of
> the Resource layer. Any sensitive model field—password hash, internal keys, soft-delete
> flags, audit columns—would leak automatically, silently, and permanently.
> **Test:** inspect the actual HTTP response body. Look for every secret carried by the model.

```python
# adapters/http/schemas/documents.py
class DocumentResource(BaseModel):
    """What the client sees. The API security boundary."""

    id: UUID
    file_name: str
    total_pages: int | None
    processing_mode: str
    status: str
    error_message: str | None
    created_at: datetime          # serialized as ISO-8601 by the global configuration

    @classmethod
    def from_model(cls, document: Document) -> "DocumentResource":
        # user_id, hash_sha256, internal organization_id: never exposed
        return cls(
            id=document.id,
            file_name=document.file_name,
            total_pages=document.total_pages,
            processing_mode=document.processing_mode,
            status=document.status.value,
            error_message=document.error_message,
            created_at=document.created_at,
        )
```

### 1.9 Response / envelope

**Does:** wraps every API response.
**Does not:** contain business logic or access the database.
**Rule:** the client receives `success`, `message`, `data`, `errors`, `timestamp`. The HTTP
status belongs in the status line and headers; repeating it in the body is redundant and
leaks implementation details.

```python
# adapters/http/responses.py
from datetime import datetime, timezone
from typing import Generic, TypeVar

T = TypeVar("T")

class ApiResponse(BaseModel, Generic[T]):
    success: bool
    message: str
    data: T | None = None
    errors: list["ErrorDetail"] | None = None
    timestamp: datetime

    @classmethod
    def ok(cls, data: T, message: str = "OK") -> "ApiResponse[T]":
        return cls(
            success=True,
            message=message,
            data=data,
            errors=None,
            timestamp=datetime.now(timezone.utc),
        )
```

### 1.10 Exception / errors

**Does:** each domain error carries its own HTTP semantics; a global handler maps it.
**Does not:** rely on generic runtime errors.

| Domain error | Status |
|---|---|
| `DomainValidationError` | 400 |
| `UnauthenticatedError` | 401 |
| `ForbiddenError` | 403 |
| `NotFoundError` | 404 |
| `ConflictError` / `DuplicateDocumentError` | 409 |
| `PayloadTooLargeError` | 413 |
| `UnexpectedError` | 500 |

```python
# domain/errors.py
class DomainError(Exception):
    """Base. Domain errors are unchecked and are not rewrapped."""
    code: str = "domain_error"
    http_status: int = 500
    message: str = "Unexpected error"

class DuplicateDocumentError(DomainError):
    code = "duplicate_document"
    http_status = 409
    def __init__(self, document_id: UUID) -> None:
        super().__init__(f"The document {document_id} was already processed")
        self.document_id = document_id
```

```python
# adapters/http/error_handlers.py
@app.exception_handler(DomainError)
async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "success": False,
            "message": str(exc),
            "data": None,
            "errors": [{"code": exc.code, "detail": str(exc)}],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
```

### 1.11 Auth filter (middleware)

**Does:** extracts the credential from the header, validates signature / expiration / issuer,
resolves the user, and builds the audit context.
**Does not:** decide permissions. The use case or guard does that.

**Version 1 rule:** token issuance follows DP-05 (Supabase Auth or a custom JWT). The two
variants are:

| Variant | Backend behavior | Applicable baseline |
|---|---|---|
| Supabase Auth | Validates the Supabase JWT (signature, `exp`, `aud`, `role`) and resolves `sub` | No password hashing, no own sessions table |
| Own JWT | Issues, signs, stores `sha256(token)` in a sessions table, revokes | The entire baseline of the security section |

In both cases, the backend **never** uses `service_role` for end-user requests: that disables
RLS and leaves isolation solely to application code.

```python
# adapters/http/middleware.py
class AuditContextMiddleware(BaseHTTPMiddleware):
    """Builds the context before the handler. Invalid credentials -> anonymous
    context, not an immediate 401. Protected endpoints call a guard."""

    async def dispatch(self, request, call_next):
        request.state.audit = await self._build_context(request)
        return await call_next(request)
```

---

## 2. Entity decision gate

**Not every entity needs all nine contracts.** Assuming that it does creates empty
abstractions: a `Create` for an entity the client never creates, or a service that only
passes through to the repository.

Apply this to each entity, from top to bottom:

| Question | If YES | If NO |
|---|---|---|
| 1. Does the **client send fields** to create or modify it? | Build a **Request** | Omit Request. Use `<Entity>Command` for clarity if useful |
| 2. Does the **client read it back**? | Build a **Resource** | Omit Resource |
| 3. Does it have **business rules** beyond CRUD: state transitions, uniqueness, ownership, limits? | Build a **use case** | A pass-through-only use case is dead weight |
| 4. Does it have **sensitive fields**? | Build a **Resource** even if the answer to question 2 is NO | - |
| 5. Is it **server-only** (sessions, audit, jobs)? | Omit Request and usually the use case: the creator owns it | - |

### 2.1 Worked example: why the gate exists

Consider a `Session` entity used for token revocation:

- Does the client send fields to create it? **No**: the server creates it during sign-in.
  -> **No Request.** A `CreateSessionRequest` would have no fields.
- Does the client read it? **Yes**: to list active devices and revoke one by ID.
  -> **Resource required**, and it **must hide the token hash**.
- Business rules? Ownership when revoking ("only the owner can revoke"). -> **Use case
  required**, because that rule does not belong in the router.
- Server-only? **Yes**.

**Result:** Entity + Resource + use case. No Request. Building all nine "because the
checklist said so" creates an empty DTO and puts an authorization error in the router.

---

## 3. Quick start: setting up a new project

Follow these steps in order. **Order matters**: create the schema before the code that queries
it.

1. **Create the skeleton.** Dependency manager, local database in a container, and
   environment-based configuration.
2. **Choose the folder strategy.** This project uses feature-oriented folders (one per
   entity) from the start: the core is already organized around ports, and there are few risk
   entities, but they have cross-dependencies.
3. **Write the migration** with the complete security schema.
4. **Verify that the migration applies cleanly to an empty database.** Run it and read the
   actual error. A migration that has never run does not work.
5. **Implement the contracts** in section 1.
6. **Wire dependency injection.** Dependencies should be resolvable in any order.
7. **Apply the decision gate** in section 2 to each entity. Not every entity needs everything.
8. **Implement the security baseline** (section 5).
9. **Write tests** as you work, not at the end.
10. **Pass the verification checklist** (`CHECKLIST.md`) and the **readiness gate** (section 16).

Do not skip step 4. Every serious issue in section 12 involved a migration or mapping that
was never executed.

**Read the tests before writing the feature.** The testing strategy (section 13) defines the
required behavior: duplicate handling, soft-delete visibility, and immediate revocation.
Writing tests afterward means writing down what the code already does.

### 3.1 Environment configuration

**Secrets come from the environment.** Never hard-code them or commit a usable default.

```python
# config.py
from pydantic_settings import BaseSettings, SettingsConfigDict

class Configuration(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # No default: startup fails if missing. At least 32 characters.
    supabase_jwt_secret: str = Field(min_length=32)
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str

    # Only for the development migration-validation script.
    # Not part of the runtime path.
    database_url: str

    max_upload_mb: int = 50
    cors_origins: list[str] = Field(default_factory=list)

    log_level: str = "INFO"
```

**Fail fast when configuration is missing.** A default secret is a vulnerability; a missing
secret that prevents startup is a feature. Validate configuration at startup, before serving
traffic.

> **Never commit a real secret or provide a usable default.** The only acceptable default for
> a signing key is "absent", and its absence must abort startup.

### 3.2 Commands

These are the feedback loop. They must be available before writing code.

```
uv sync                        # install dependencies
supabase start                 # local stack: Postgres + Auth + PostgREST + Storage
supabase db reset              # destroys and recreates the database from the migrations
                               #   <- fastest way to test
supabase migration new         # creates a new migration (pure SQL)
supabase db push               # applies the migrations to the Supabase project
uv run pytest                  # full suite
uv run pytest -m unit          # unit tests only, no database
uv run pytest -m integration   # against real Supabase
uv run ruff check .            # lint
uv run ruff format .           # formatting
uv run mypy app                # types
uv run fastapi dev             # local server with reload
```

> **Use one migration tool.** The schema lives in `supabase/migrations/*.sql` and is applied
> by the Supabase CLI. This project does **not** use Alembic (ADR-32): the two tools would
> conflict over the same database because `supabase db reset` deletes `alembic_version`, and
> Alembic cannot deploy to Supabase Cloud.

> **Check the build step you actually use.** A command that compiles only production sources
> reports success even if tests do not compile. Prefer the command that compiles everything.

### 3.3 Local database

`[DECIDED]` The local **Supabase** stack (CLI) is the development database: it includes
Postgres, Auth, PostgREST, and Storage with the same shape as production. This avoids the
classic "works locally, fails in production" problem caused by version or RLS differences.

```
supabase start          # starts the complete local stack
supabase status         # URL and keys of the local stack
supabase db reset       # destroys and recreates the database  <- the fastest way to test
                        #   that the migrations apply cleanly
supabase migration new  # creates a new migration
```

The project also keeps a minimal `docker compose` setup for the queue service (Redis) needed
by the version 2 worker.

**Always set the time zone.** Otherwise, timestamp semantics differ between local and
production, making every date assertion environment-dependent.

---

## 4. Data rules

### 4.1 Required fields from day one

Retrofitting security into a live schema is much more expensive than starting with it.

| Field | Purpose |
|---|---|
| `created_at` / `updated_at` | Audit metadata |
| `deleted_at` | Soft delete. `NULL` means active. The row remains for audit and referential integrity |
| `sha256_hash` | Content identity: uploading the same file twice does not duplicate work |
| `organization_id` | Sharing scope (RLS) |

### 4.2 Soft delete

- Every read filters on `deleted_at IS NULL`.
- Uniqueness queries (for example, `sha256_hash`) must also filter soft-deleted records;
  otherwise, a deleted document blocks re-upload forever.
- Hard deletion is an administrative operation with its own permission.

### 4.3 The `password_hash NOT NULL` invariant

`password_hash NOT NULL` means **every row is a credential**. It eliminates the
"account without a password" state.

For higher-level account creation without a password (administrator, seed, invitation),
generate a **non-usable hash** instead of allowing `NULL`: hash a cryptographically secure
random value. The account exists and is structurally valid, but cannot authenticate until
registration or a reset assigns a real credential.

> Do not add a repository method that creates an account "without a password." It is a trap:
> it looks convenient, violates `NOT NULL` once the schema is correct, and forces every
> caller to invent its own workaround.

### 4.4 Columns: one shared constant

When a model gains a field, **every** projection, `RETURNING` clause, and row mapper must
change. A mismatch appears as a runtime failure far from the edit that caused it.

```python
# adapters/supabase/columns.py
DOCUMENT_COLUMNS = (
    "id, user_id, organization_id, file_name, sha256_hash, "
    "total_pages, processing_mode, status, error_message, "
    "created_at, updated_at, deleted_at"
)
```

Duplicating the projection across queries guarantees that they will drift.

---

## 5. Security baseline

### 5.1 Password hashing — OUT OF SCOPE

`[DECIDED]` **This does not apply to this project.** Supabase Auth issues credentials and
handles password hashing. The project does not replicate `auth.users`, and the backend never
sees a password.

The general rule is retained in case the project ever issues its own credentials:

Use **argon2id** (preferred) or **bcrypt**. Never implement hashing by hand.

| Property | Value |
|---|---|
| Salt | Automatic, per hash, approximately 128 bits |
| Cost factor | Adjustable. 10 is a reasonable bcrypt minimum; increase it as hardware improves |
| Rainbow tables | Defeated by a per-hash salt |
| Timing attacks | Verification uses a constant-time comparison |

The work factor scales with the attacker's hardware, not yours. Increase it over time; it is
designed to rise.

> **Never copy a password hash from a fixture, blog, or another project.** A hash you did not
> generate verifies against a password you do not know. It fails **silently**: the user is
> found, comparison fails, a 401 is returned, and the logs do not say "incorrect hash."
> **Rule:** generate each seed hash with the actual library and verify it with the real
> verification function before versioning it. A sign-in test with a seeded user is mandatory.

### 5.2 Authentication with Supabase Auth — DECIDED

`[DECIDED]` **Supabase Auth issues the JWT; the backend validates it.** ADR-05, ADR-31.

The backend validates the JWT issued by Supabase:

```
1. Extract the bearer token from the `Authorization` header.
2. Verify the signature. Obtain the public key from the project's JWKS at
   `{SUPABASE_URL}/auth/v1/.well-known/jwks.json`. Older projects using HS256 use
   `SUPABASE_JWT_SECRET`.
3. Verify `exp`, `aud`, and `iss`. The expected issuer is `{SUPABASE_URL}/auth/v1`, not a
   string invented by the application.
4. Verify that `session_id` has not been revoked (see session revocation below).
5. Resolve the user's profile and organization membership.
6. Build the `AuditContext` from the authenticated user and organization.
7. Authentication failure returns 401; protected routes must not continue with an anonymous
   context.
```

**Rules:**

- Requests **forward the user's JWT** to Supabase over PostgREST so RLS filters access.
  End-user requests must not use `service_role`, which bypasses RLS.
- The narrowly scoped user-administration adapter is the only application path allowed to
  use `service_role`; business-data adapters forward the user's JWT.
- The frontend uses the Supabase SDK for sign-in. The backend **does not issue tokens**:
  there is no token-issuance endpoint. `signInWithPassword` is called directly through the
  SDK; `POST /api/v1/auth/login` must not be added.

### 5.3 Session revocation — DECIDED

`[DECIDED]` **Signing out invalidates the token immediately, not only when it expires.** ADR-31.

JWTs are stateless: verifying the signature, `exp`, `aud`, and `iss` does not detect that a
session has signed out. In Supabase Auth, `signOut()` revokes the *refresh token*, but the
*access token* remains cryptographically valid until its `exp` (one hour by default). Local
validation alone cannot satisfy an acceptance criterion requiring an immediate 401.

**Implementation:**

1. Supabase access tokens include a `session_id` claim.
2. `POST /api/v1/auth/logout` extracts `session_id` and calls the `revoke_session` RPC,
   which records it in `revoked_sessions` with the user ID and token expiration.
3. Authentication middleware checks revocation on each request. A revoked, unexpired
   session receives **401**.
4. The row expires with the token and stores only the session ID, user ID, and timestamps —
   never the token itself.

The cost is one indexed database lookup per request. Checking the session with the Auth
server on every request would add one network call per request and is not justified at this
scale.

**The revocation record is append-only.** Never delete a row to "unrevoke" a session; wait
for it to expire.

### 5.4 User-managed session revocation — OUT OF SCOPE

`[DECIDED]` User-managed session lists and revocation controls are out of scope. Supabase
Auth manages the sessions. The immediate sign-out revocation described in section 5.3 is a
separate, implemented security requirement; it records revoked session IDs, not tokens.

### 5.4 Account status checks — OUT OF SCOPE

`[DECIDED]` Account status (active, locked, verified) is managed by Supabase Auth. The
backend does not implement password-attempt lockouts or a retry counter: it does not handle
passwords.

The general rule remains applicable if this decision changes:

Status fields have no effect unless sign-in enforces them:

- Inactive, deleted, or locked -> reject **before** checking the password.
- Failed password -> increment `failed_login_attempts`; when the threshold is reached, set
  `locked_until`.
- Successful sign-in -> reset the counter and set `last_login_at`.

> **A `can_login()` helper in a model that nothing calls is worse than not having it.** It
> looks implemented, passes code review, and leaves account lockout completely inert. Every
> status field needs a read path and a write path, or it is decoration.
> **Test:** attempt sign-in with a disabled account and a locked account. Both must be rejected.

### 5.5 Timing oracle for unknown users — OUT OF SCOPE

`[DECIDED]` This does not apply to backend sign-in, which is handled by Supabase Auth. The
general rule still applies to endpoints that accept an email address to look up a profile,
and to any other email-based search.

When an email does not exist, returning immediately skips password comparison, and the
response **time** can reveal which addresses are registered.

Mitigate this by performing a dummy verification against a fixed hash when the user is not
found, so both paths take similar time.

> Be honest in code and documentation about which mitigations are actually implemented. Do
> not claim a defense that the code does not enforce.

### 5.6 File uploads

- Validate the file's **actual type** (magic bytes), not only its extension. **In the
  browser**: the backend never sees the file and cannot inspect its magic bytes. Validate it
  before upload, and restrict allowed MIME types on the bucket.
- Enforce the size limit **before** reading the file into memory.
- Sanitize the filename; never use a client-provided name as a disk filename.
- **Archive the file** in private storage (ADR-20), and delete it when deleting the document.
  Do not delete it "when the pipeline finishes": the pipeline is not its only consumer.
- In v1 the file **uploads directly from the browser to storage**. It does not pass through
  a function: request bodies are limited to 4.5 MB, and a 100-page PDF is much larger.
- Analysis runs in the browser on the local file. Archiving the file does not mean the
  server processes it.
- When the backend confirms upload (`POST /api/v1/documents/{id}/file`), **query the
  object's metadata** in Storage: existence, actual size, and stored MIME type. If the object
  does not match the client-declared metadata, do not confirm the storage path.

---

## 6. Transactions

In hexagonal architecture, a transaction is a **port** (`UnitOfWork`) used by the use case.
HTTP access changes **how it is implemented**: instead of opening and closing a SQL session,
the application requests one atomic operation from the database.

```python
# application/unit_of_work.py
class UnitOfWork(Protocol):
    """One transaction. One use case, one commit."""

    documents: DocumentRepository
    blocks: BlockRepository
    analyses: AnalysisRepository

    async def __aenter__(self) -> "UnitOfWork": ...
    async def __aexit__(self, exc_type, exc, tb) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...
```

The use-case pattern:

```python
async with self.uow as u:
    try:
        document_id = await u.analyses.record(document, blocks, analysis)
        await u.commit()
    except Exception:
        await u.rollback()
        raise
```

**Rule:** never mix an auto-commit write into a transaction block. One operation, one
transaction, one commit.

**How to implement this without a TCP connection.** Request the atomic operation from
PostgreSQL through RPC (section 6.1): one function inserts the document, its chunks, and its
analysis, or inserts nothing. The database, not the backend, guarantees atomicity. Therefore,
the persistence port declares **one operation**, not several.

Do **not** open a TCP connection, start a Python transaction, and send statements one at a
time. That contradicts ADR-04 and makes the service depend on a connection pool that Vercel
Functions do not maintain.

```python
# The repository requests the atomic operation. It does not compose multiple writes.
async def record(self, document: Document, blocks: list[Block], analysis: Analysis) -> UUID:
    response = await self._client.rpc(
        "save_analysis",
        {
            "p_document_id": str(document.id),
            "p_blocks": [b.to_dict() for b in blocks],
            "p_executive_summary": analysis.executive_summary,
            "p_risks": analysis.risks,
            "p_template_id": str(analysis.template_id),
            "p_template_version": analysis.template_version,
            "p_model": analysis.model,
            "p_total_blocks": len(blocks),
        },
    ).execute()
    return UUID(response.data)
```

### 6.1 Transactions without a TCP connection (PostgREST)

`[DECIDED]` The backend talks to Supabase **over HTTP**, not over a TCP connection to Postgres.
That keeps it stateless and portable across function platforms. See ADR-04.

The price is that **PostgREST has no multi-statement transactions**. The atomic operation
"save document + N blocks + analysis" is solved with a **Postgres function** called by RPC:

```sql
-- supabase/migrations/005_rpc_functions.sql
create or replace function public.save_analysis(
  p_document_id        uuid,
  p_blocks             jsonb,
  p_executive_summary  text,
  p_risks              jsonb,
  p_template_id        uuid,
  p_template_version   int,
  p_model              text,
  p_total_blocks       int
) returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
  v_block jsonb;
  v_index int := 0;
  v_document uuid;
  v_analysis_id uuid;
  v_previous_template uuid;
  v_previous_version int;
  v_previous_model text;
  v_previous_summary text;
  v_previous_risks jsonb;
  v_previous_summaries jsonb;
  v_has_previous boolean := false;
begin
  -- 1. Isolation is NOT taken for granted: it is checked here, inside the transaction.
  select d.id into v_document
  from public.documents d
  where d.id = p_document_id
    and d.user_id = auth.uid()
    and d.deleted_at is null;

  if v_document is null then
    raise exception 'not_found' using errcode = 'P0002';
  end if;

  -- 2. The current analysis is captured BEFORE overwriting it: afterwards it no longer exists.
  select a.id, a.template_id, a.template_version, a.model,
         a.executive_summary, a.risks, a.summaries
  into v_analysis_id, v_previous_template, v_previous_version, v_previous_model,
       v_previous_summary, v_previous_risks, v_previous_summaries
  from public.document_analyses a
  where a.document_id = v_document;

  v_has_previous := v_analysis_id is not null;

  delete from public.blocks where document_id = v_document;

  for v_block in select * from jsonb_array_elements(p_blocks) loop
    insert into public.blocks (
      document_id, user_id, index, start_page, end_page,
      summary, structured_data
    )
    values (
      v_document, auth.uid(), v_index,
      (v_block->>'start_page')::int, (v_block->>'end_page')::int,
      v_block->>'summary', v_block->'structured_data'
    );
    v_index := v_index + 1;
  end loop;

  -- 3. The current analysis. One per document.
  insert into public.document_analyses (
    document_id, user_id, template_id, template_version, model,
    total_blocks, executive_summary, risks, summaries
  )
  values (
    v_document, auth.uid(), p_template_id, p_template_version, p_model,
    p_total_blocks, p_executive_summary, p_risks,
    (select coalesce(jsonb_agg(jsonb_build_object(
        'index', b.index,
        'pages', b.start_page || '-' || b.end_page,
        'summary', b.summary
     ) order by b.index), '[]'::jsonb)
     from public.blocks b where b.document_id = v_document)
  )
  on conflict (document_id) do update set
    template_id = excluded.template_id,
    template_version = excluded.template_version,
    model = excluded.model,
    total_blocks = excluded.total_blocks,
    executive_summary = excluded.executive_summary,
    risks = excluded.risks,
    summaries = excluded.summaries
  returning id into v_analysis_id;

  -- 4. The previous analysis moves to history (ADR-25).
  if v_has_previous then
    insert into public.analysis_history (
      document_id, user_id, template_id, template_version, model,
      executive_summary, risks, summaries, replaced_by, created_at
    )
    values (
      v_document, auth.uid(), v_previous_template, v_previous_version,
      v_previous_model, v_previous_summary, v_previous_risks,
      v_previous_summaries, v_analysis_id, now()
    );
  end if;

  -- 5. The document and the job are closed in the SAME transaction.
  update public.documents
  set status = 'completed', error_message = null, updated_at = now()
  where id = v_document;

  update public.jobs
  set status = 'completed', finished_at = now(),
      duration_ms = extract(epoch from (now() - started_at)) * 1000
  where document_id = v_document and status in ('queued', 'in_progress');

  return v_document;
end;
$$;
```

> **`summaries` is built inside the database.** The client sends the blocks, not the
> duplicated summaries array. If the payload carried both, a 250-page document
> (125 blocks) would send twice what is necessary and would approach the
> 4.5 MB limit of Vercel Functions. See I-10 in the validation report.

Rules for the Postgres functions:

- `security definer` changes the execution context: **the function has to check the
  permission by hand**, because RLS does not apply inside a `definer` running with the
  owner's role. The check goes inside the function, in the same transaction.
- `set search_path = public` is mandatory: without it, the function is vulnerable to object
  hijacking.
- The JSONB enters through the function body and is validated in Python **before** calling.
  The function is not the trust boundary.
- `raise exception ... using errcode` makes it possible to map the error to a concrete HTTP
  code in the global handler.

**Consequence for ports:** the persistence port declares atomic persistence as **one call**
(`save_analysis`), not three separate calls. The use case does not need to know that a
PostgreSQL function implements it.

**`save_analysis` also handles reanalysis.** The same function handles initial analysis and
reanalyzing a document (HU-10): if a current analysis exists, it moves to history and the
new analysis replaces it. Everything occurs in one transaction: either both changes commit,
or neither does.

---

## 7. Dependency injection

Manual `new` stops scaling beyond a few components. In FastAPI, the dependency is declared
with `Depends` and composition lives in a single place.

```python
# adapters/http/deps.py
def create_document_case(
    uow: UnitOfWork = Depends(unit_of_work),
    documents: DocumentRepository = Depends(document_repository),
    storage: Storage = Depends(storage),
    queue: JobQueue = Depends(queue),
    clock: Clock = Depends(system_clock),
) -> CreateDocument:
    return CreateDocument(
        documents=documents,
        documents_by_hash=documents,
        storage=storage,
        queue=queue,
        clock=clock,
        uow=uow,
    )
```

Rules:

- **Constructor injection** in all domain and application code. It makes dependencies
  explicit and keeps the class testable without a framework.
- The **router** is the only place where FastAPI and the dependencies are known.
- Ports are resolved in a single composition module, not scattered across the routers.
- The authentication filter is registered **exactly once**. Registering it twice produces
  twice the work per request and two audit contexts.

---

## 8. Pagination

**Request:** `(page, size)` with default values — page 1, size 20, maximum 100. It is
**clamped**, not rejected.

**Response:** the data page plus the metadata the UI needs to render the controls.

```json
{
  "data": [],
  "page": 1,
  "size": 20,
  "total": 47,
  "totalPages": 3,
  "hasNext": true,
  "hasPrevious": false
}
```

Return the metadata. A client that receives only a bare array cannot build the pagination
controls without a second request.

---

## 9. Audit context

An object that carries **who** is making the request, built by the middleware before the
handler and passed to the use cases.

**Fields:** user ID (null if anonymous), user name, session ID or token (the revocation
key), role, organization ID, action, client IP.

**Rules:**

- Use cases receive this object and **never see the token**.
- Invalid, expired, or revoked credentials produce an **anonymous** context, not an
  immediate 401. Endpoints that require authentication call a guard.
- For tests, the middleware is replaced by one that sets the context directly.

The audit log writes to a **separate channel** from the business logs, with independent
retention. Audit data and debugging data have different life cycles and audiences; routing
them together means that you cannot keep the audit records without keeping the debugging
noise, or drop the noise without dropping the audit.

> **The document content is never logged.** Not in audit, not in logs, not in traces, not
> in metrics.

### 9.1 Roles and permissions

**Does:** determine what each user can do, with a matrix that lives in data.
**Does not:** replace RLS. They are complementary layers: **RLS filters rows**, the
**permission filters actions**.

**Rules:**

- The permission is checked **in the use case**. A router that queries the permission and a
  use case that checks it again is redundant; a router that queries it and a use case that
  does not is a hole.
- A **missing permission is denied**. Never "allowed by default".
- **The response depends on the order of the checks, and the order is fixed** (ADR-30):

  | Situation | Response |
  |---|---|
  | The user **does not have the permission** the action requires | **403** |
  | The user **does have the permission**, but the row does not appear (it does not exist, or it belongs to another organization and RLS filtered it) | **404** |

  The use case checks **the permission first** and the row afterwards. That is why it does
  not need `service_role` to distinguish "it does not exist" from "you cannot see it": if
  the permission is missing, the response is 403 without having queried anything; if the
  permission is present, the query with the user's JWT already applied RLS, and whatever
  does not appear is answered with 404.

- Why not always answer 404: a 403 is honest when the user **already knows** that the
  resource exists, because it is in their own organization. Hiding it adds no security:
  the permission already blocks the action.
- Why not always answer 403: a 403 on a resource of **another organization** would confirm
  that the identifier exists. There it is 404.
- The check produces `ForbiddenError`, a domain error with status 403.

```python
# domain/services/permissions.py
@dataclass(frozen=True)
class Permissions:
    """A user's effective permissions, resolved once per request."""

    _granted: frozenset[str]

    def require(self, permission: str) -> None:
        if permission not in self._granted:
            raise ForbiddenError(f"The permission '{permission}' is missing")

    def allows(self, permission: str) -> bool:
        return permission in self._granted
```

```python
# application/use_cases/delete_document.py
async def execute(self, cmd, ctx: AuditContext) -> None:
    ctx.permissions.require("documents.delete")          # <- here, not in the router

    document = await self.documents.get_by_id(cmd.document_id)
    if document is None:
        raise NotFoundError("Document not found")
    if document.user_id != ctx.user_id and not ctx.permissions.allows(
        "analyses.view_all"
    ):
        raise ForbiddenError("Cannot delete another user's document")

    await self.documents.mark_deleted(cmd.document_id)
```

**The matrix lives in data.** A permission is a row in `permissions` and its assignment a
row in `role_permissions`. Adding `templates.edit` is an `insert`, not a deployment.

```sql
insert into permissions (key, description) values ('templates.edit', 'Modify templates');
insert into role_permissions (role, permission) values ('admin', 'templates.edit');
```

### 9.2 User administration

Creating users in Supabase requires `service_role`, which as a general rule must not touch
the backend. The exception is **narrow, delimited, and documented**:

- `service_role` lives **only** in `adapters/supabase/admin.py`.
- That adapter exposes **only** provisioning operations: create user, assign role and
  organization, deactivate, reset password.
- No end-user request router reaches it. The only endpoint that invokes it requires
  `users.manage`.
- Every operation is recorded in the audit log with the actor.
- `service_role` **never** reads or writes business data: for that, the user's JWT is
  forwarded and RLS filters.

> Documenting the exception is mandatory. A rule "do not use service_role" without naming
> the exception produces two examples: the one who evades it without saying so, and the one
> who needs it and does not document it.

### 9.3 The email port
`[DECIDED]` Sending email is an **outbound** capability, like the LLM or the database: a
port is defined and the infrastructure implements it. An email provider is never called
from a use case.

```python
# domain/ports/notifier.py
class EmailNotifier(Protocol):
    """Outbound port. Send email, do not decide what is written."""

    async def send_temporary_credential(
        self, email: str, temporary_password: str, confirmation_link: str
    ) -> None: ...
```

Implementations:

- **Real:** a provider (Resend, Amazon SES, or SMTP). It requires one more environment
  variable and, in the case of SMTP, sender and TLS configuration.
- **Development:** one that only writes the email to the log. Without it, the user
  registration flow cannot be tested without hiring an email service.

**The email body belongs to the use case, the sending belongs to the adapter.** If tomorrow
it changes to a single-use link instead of an auto-generated password, the only file that
changes is the one that composes the message.

**Security rules for the email with credentials:**

- The temporary password is generated with a cryptographic generator, not with `random`.
- The profile is marked with `must_change_password = true`, and the frontend forces the
  change on the first sign-in. The temporary password stops working forever.
- The email is **never** recorded in business logs. That it was sent is recorded, not its
  content.

```python
# domain/services/credentials.py
import secrets

def generate_temporary_password(length: int = 20) -> str:
    """Single-use credential for user registration.

    It is generated with secrets, not with random: a predictable password for a
    newly created user is an open door, not a convenience.
    """
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))
```

### 9.4 The storage port

`[DECIDED]` Saving and reading files is an **outbound** capability, like the LLM, email, or
the database. A port is defined and the infrastructure implements it.

```python
# domain/ports/storage.py
from typing import Protocol

class File(Protocol):
    name: str
    mime_type: str
    size: int
    content: bytes

class Storage(Protocol):
    """Outbound port. Save, download, and delete files.

    It does not decide who can see what: the use case resolves that, with the permission.
    """

    async def save(self, bucket: str, path: str, file: File) -> str: ...

    # `as_download=True` asks for the URL as an attachment (Content-Disposition: attachment),
    # not for viewing in line. A PDF with embedded JavaScript served in line executes
    # in the browser origin: that is why downloading a document is always
    # a download, never a view.
    async def signed_url(
        self, bucket: str, path: str, duration_s: int, *, as_download: bool = True
    ) -> str: ...

    async def delete(self, bucket: str, path: str) -> None: ...
```

Implementations:

- **Supabase Storage** (v1): private bucket, RLS on `storage.objects`, object key
  `{organization_id}/{user_id}/{document_id}.pdf`. The signed download URL is requested
  **with the download option** (`download=True`): without it, Supabase serves the object in
  line.
- **S3** or **SFTP** (future, if the customer has their own): another adapter. The use cases
  do not change.

**The file does not pass through the backend.** `[DECIDED]` The upload goes **directly from
the browser to storage**. Reason: the body of a Vercel function is limited to 4.5 MB and a
100-page PDF weighs between 5 and 30 MB. Besides, the file never sits in the function's
memory.

```
POST /documents
  -> validates size and MIME type, creates the document and the job
  -> returns { document_id, job_id, signed_upload_url }

Browser
  -> PUT of the PDF to that URL, directly to storage
  -> POST /documents/{id}/file  -> the backend stores the path
```

**Storage security rules:**

- The bucket is **private**. Never public. No public URL.
- **The signed URL is issued in the backend**, not in the client, and only if the permission
  exists. Maximum duration of **1 hour**.
- **The bucket enforces the limits**: `file_size_limit` and `allowed_mime_types`. Supabase
  signed URLs **cannot carry size or type**, so the bucket limit is the second line of
  defense. The first is the backend validation before signing.
- **The object key encodes the scope** (`organization_id/user_id/document_id.pdf`), so that
  the RLS policy is resolved by prefix.
- **Deleting the document deletes the file.** A soft delete in the database without deleting
  the object leaves a live PDF that the interface no longer shows. That is a leak, not a
  detail.
- **A file is never stored as base64 inside the database.** The binary lives in storage; in
  the database only the path, the hash, the size, and the type.

> A signed URL works for anyone who has it, until it expires. Hence the short life, and
> hence that it is issued from the only place that knows whether the permission exists.

---

## 10. ETL and LLM pipeline

### 10.1 Pipeline rules

1. **In v1 the pipeline runs in the user's browser.** The document does not leave their
   device. The API only receives results that are already computed and validated.
2. **The analysis queue is client-side.** The server tracks the state (`jobs`), not the
   execution. There is no server queue in v1.
3. **The pipeline is idempotent.** Reprocessing an already completed document does not
   duplicate rows.
4. **The text is validated before persisting.** The LLM output is validated against the
   template schema; invalid JSON never reaches the database.
5. **A document without a text layer is marked as an explicit error**, not as an empty
   analysis with status `completed`.
6. **The Reduce phase receives the partial summaries**, never the complete document, and it
   is **hierarchical** when the summaries do not fit in the context window.
7. **The hash identifies the content.** The same payload is not processed twice.
8. **The block size is derived from the model's context window**, not fixed by hand. See
   section 10.2.
9. **An abandoned job is detected and released.** Heartbeat per progress report and a
   maintenance task that marks jobs without a heartbeat as `interrupted`.

### 10.2 Chunking (pure domain rule)

Chunking depends on nothing external: it is a pure function of the text and of the
configuration. It lives in the domain, **it is shared with the frontend**, and it is tested
without a database or network.

```python
# domain/services/chunking.py
def split_into_blocks(
    pages: Sequence[str],
    page_size: int,
    page_overlap: int,
) -> list[Block]:
    """Splits the text by pages into blocks of N pages with overlap.

    Invariant: the blocks cover every page; the only overlap is the configured one.
    """
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    if page_overlap >= page_size:
        raise ValueError("page_overlap must be smaller than page_size")

    blocks: list[Block] = []
    step = page_size - page_overlap
    index = 0
    start = 0
    while start < len(pages):
        end = min(start + page_size, len(pages))
        blocks.append(
            Block(
                index=index,
                start_page=start + 1,
                end_page=end,
                text="\n\n".join(pages[start:end]),
            )
        )
        index += 1
        start += step
    return blocks
```

**The number of chunks depends on overlap, not just chunk size.** With
`page_size = 3` and `page_overlap = 1`, the step is 2, and a 100-page document
produces `ceil((100 - 1) / 2) = 50` chunks. Not 34: that number comes from dividing 100 by
3 and ignoring overlapping windows.

```python
def count_blocks(total_pages: int, page_size: int, page_overlap: int) -> int:
    step = page_size - page_overlap
    return max(1, ceil((total_pages - page_overlap) / step))
```

**Overlap is not free.** With 50 chunks, the system processes `50 * 3 = 150` pages for a
100-page document: 50% more work. That is the cost of preventing data at a chunk boundary
from being lost. The default overlap is one page, the minimum that still serves this purpose.

#### 10.2.2 A token limit, not only a page limit

`[DECIDED]` **Page count is an estimate; the actual limit is tokens.**

Page counts are unreliable for real documents: a page with a dense table or financial
appendix may contain 2,000 to 3,000 tokens, while a page of running text may contain 400.
With `tokens_per_page = 700` and three pages per chunk, a chunk may contain 9,000 tokens
in a 4,096-token context window. The symptom is not "the chunk is large"; the model
**returns garbage** or silently truncates its response.

Therefore, after splitting by page, **each chunk is further split by length**:

```python
# domain/services/chunking.py
CHARACTERS_PER_TOKEN = 3.5   # Spanish: approximately 3.5 characters per token

def estimated_tokens(text: str) -> int:
    return int(len(text) / CHARACTERS_PER_TOKEN)

def split_by_tokens(
    block: Block,
    max_tokens: int,
) -> list[Block]:
    """Split an oversized chunk without splitting a page in half."""
    if estimated_tokens(block.text) <= max_tokens:
        return [block]
    parts: list[Block] = []
    for page in block.pages:          # the chunk retains its individual pages
        parts.append(Block(index=0, start_page=..., end_page=..., text=page))
    return parts
```

Subdivision **never splits a page in half**: a split table is unreadable. If a single page
exceeds the maximum, process it on its own and flag it for review: the document has an
oversized page; the chunker is not at fault.

The configured `tokens_per_page` is **an estimate for initial chunking**, not a guarantee.
At runtime, Map uses a stricter effective budget: it subtracts the maximum output, prompt,
and schema from the context window, with a safety margin. Check that budget for every chunk;
never split a page.

#### 10.2.3 Derive chunk size from the context window

`[DECIDED]` Chunk size is not hard-coded. WebLLM's precompiled models default to a
**4,096-token** context window, and ten pages of dense text can contain 4,000 to 6,000
tokens. They may not fit. The symptom is not "the chunk is large" but "the model returns
garbage," which is much harder to diagnose.

```python
# domain/services/chunking.py
def calculate_pages_per_block(
    context_window: int,
    reserved_tokens: int,
    tokens_per_page: int,
) -> int:
    """Derive chunk size from the model's context window.

    With a 4,096-token window, 1,200 reserved tokens, and 700 tokens per page: 4 pages.
    With 900 tokens per page: 3 pages.

    The result is an initial estimate. Check the actual limit per chunk using estimated
    tokens (section 10.2.2).

    **This function does not receive `page_overlap`, intentionally.** Overlap does not
    change how many pages fit in the context window; it changes **how far to advance** between
    chunks. Size comes from tokens (`usable // tokens_per_page`), the step comes from
    overlap (`size - overlap`), and the chunk count comes from both (`count_blocks`).
    These are three separate questions, so they use three separate functions.
    """
    usable = context_window - reserved_tokens
    if usable <= 0:
        raise InsufficientContextWindowError(
            f"The {context_window}-token context window cannot fit the prompt and output"
        )
    return max(1, usable // tokens_per_page)
```

Estimate `tokens_per_page` (approximately 600 to 900) and **calibrate it with real
documents**. It is not a library constant; it is an engine-configuration parameter, so it
belongs in the database, not in code.

**The value changes with the engine.** The value 3 is not hard-coded; it is derived from the
active model's context window.

| Engine | Window | Pages per block | Hierarchical Reduce |
|---|---|---|---|
| Browser models (WebLLM) | 4.096 | 3 | Required (~50 summaries in 100 pages) |
| Small server model | 8.192 | 8 | Required |
| Large-window hosted provider | 200.000 | ~200 | Unnecessary: fits in one pass |

When the engine changes, the derived value changes on its own. That is why the engine is
configurable per user and per organization, and why a block of 3 pages is not a hard-coded
assumption: it is the result of a formula with the window of the model being used.

**Hierarchical Reduce.** With 3 pages per block, 100 pages produce ~50 partial summaries. At
~200 tokens each that is ~10,000 tokens: they do not fit in 4K. Reduce groups the summaries
into batches that fit, reduces each batch, and reduces the intermediate results.

```python
# domain/services/reduction.py
def hierarchical_reduce(
    summaries: Sequence[str],
    context_window: int,
    tokens_per_summary: int,
    max_per_batch: int,
) -> list[str]:
    """Groups the summaries into batches that fit and returns summaries per batch."""
    return [
        summaries[i : i + max_per_batch]
        for i in range(0, len(summaries), max_per_batch)
    ]
```

For documents of up to ~200 pages, two levels of reduction are enough.

### 10.3 Structured LLM output

#### The port, and why there is more than one implementation

The LLM engine is a **port**. Today it has a local implementation (WebLLM in the browser).
In the future, the port could have an adapter for a hosted provider if the customer has a
contract with one.

Rules for adding a hosted implementation:

1. **It requires its own ADR** that records: which provider, which data leaves, which
   regions, which contract backs it, and who approved it.
2. **It is not a default.** The system starts with the local implementation.
3. **It is not mixed**: one request does not go to a hosted provider and another to a local
   one without the user knowing. The mode is chosen and shown.
4. The **text that leaves** is still the document's text. That is why the decision requires
   the customer's contract to cover it explicitly, not that it "be available".

The reason this is cheap: the LLM engine is a port, not an embedded call. One more adapter is
written and the use cases, the domain, and the interface do not change.

> **The privacy rule and the interchangeability rule do not contradict each other.** One says
> that the default is local. The other says that the default can be changed, with a record.
> What is not allowed is changing it without it being written down.

#### Browser adapter (primary path, v1)

The engine runs in the browser's Web Worker. The browser adapter is not a backend outbound
adapter: it lives in the frontend. The backend does **not** implement the LLM port in v1; it
only receives and validates it.

```typescript
// frontend/src/workers/llm.worker.ts
import { WebWorkerMLCEngine, type MLCEngineConfig } from '@mlc-ai/web-llm'

export async function analyzeBlock(
  engine: WebWorkerMLCEngine,
  prompt: string,
  schema: object,
  temperature: number,
  attempts = 2,
): Promise<object> {
  let lastError: Error | null = null

  for (let attempt = 0; attempt <= attempts; attempt++) {
    const response = await engine.chat.completions.create({
      messages: [{ role: 'user', content: prompt }],
      temperature: temperature,
      // Grammar-constrained generation: it greatly reduces invalid JSON,
      // but it does NOT replace the backend validation.
      // NOTE: `schema` is a JSON STRING, not an object. WebLLM serializes it.
      response_format: {
        type: 'json_object',
        schema: JSON.stringify(schema),
      },
    })

    try {
      const content = response.choices[0]?.message?.content ?? '{}'
      return JSON.parse(content)
    } catch (error) {
      lastError = error as Error
      prompt = prompt + '\n\nThe previous response was not valid JSON: ' + String(error)
    }
  }

  throw new Error('The model output does not meet the schema: ' + String(lastError))
}
```

The definitive validation happens in the backend, against the template schema. The client
**is not a trust boundary**.

**Which JSON Schema constructs the engine supports.** Constrained generation uses XGrammar,
which supports a **bounded subset** of JSON Schema. The extraction template has to declare
only what the engine understands:

| Supported | Avoided |
|---|---|
| `type`, `properties`, `required`, `items`, `enum` | `oneOf`, `anyOf`, `allOf`, `not` |
| `additionalProperties: false` | `patternProperties`, `dependentSchemas` |
| `type: ["string", "null"]` for optionals | `if` / `then` / `else` |

The template **validates on the server** that its schema falls within the subset before
accepting it. A template with `oneOf` is not a runtime error: it is a template that cannot
be used with constrained generation, and the backend says so when saving it, not when the
model has already failed.

**A field cannot repeat the envelope.** The schema describes the `data` object of a finding
inside the fixed envelope `{summary, risks[{key, title, description, data, evidence,
confidence}]}`, so a **top-level** field named `key`, `title`, `description`, `evidence`,
or `confidence` is rejected when the template is saved: the model is asked for something
the response already carries, returns an empty `data`, and the analysis extracts nothing. A
nested object may declare its own `title`. The guided form of the editor refuses those
names before calling the API, and the backend refuses them for every client (ADR-84).

**`schema` is serialized, not passed as an object.** WebLLM expects `schema` as a JSON
**string** (`JSON.stringify(schema)`). Passing it as an object does not fail with a clear
error: it produces unconstrained generation, and the symptom is invalid JSON in the output,
very far from the cause.

#### Server adapter (v2)

```python
# adapters/llm/ollama.py
class OllamaLLMEngine:
    """Outbound adapter. Its only job: talk to the local engine and return JSON.

    The privacy rule lives here: this adapter has no default destination that is a
    third-party API.
    """

    def __init__(self, base_url: str, model: str, client: httpx.AsyncClient) -> None:
        self._base_url = base_url
        self._model = model
        self._client = client

    async def extract(
        self, prompt: str, schema: type[BaseModel], temperature: float
    ) -> BaseModel:
        last_error: Exception | None = None
        for attempt in range(3):
            response = await self._client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "messages": [{"role": "user", "content": prompt}],
                    "format": schema.model_json_schema(),  # structured output
                    "options": {"temperature": temperature},
                },
                timeout=300,
            )
            response.raise_for_status()
            try:
                return schema.model_validate_json(response.json()["message"]["content"])
            except ValidationError as exc:
                # Retry with the validation error in the prompt.
                last_error = exc
                prompt = prompt + "\n\nThe previous response does not meet the schema: " + str(exc)
        raise InvalidResponseError(str(last_error))
```

The **use case** does not know where the call goes. The privacy policy is verified in the
adapter.

### 10.4 Job tracking: progress, duration, and activity

An analysis is long. The user has to know **how much is left, how long it has been running,
and what has happened**, without reloading the page and without blocking the application.

**One single model for both modes.** Tracking does not live "in the browser" or "on the
server": it lives in the `jobs` table, and both modes write to it with the same contract.
The UI consumes a single endpoint and the data model does not change when the mode changes.

**Rules:**

- `progress` is an integer from 0 to 100 and **never decreases**. No matter who writes it.
- `progress` is calculated by **fraction of known work**, not by elapsed time: with 50
  blocks, each block is worth ~1.7 points. Projecting by time lies when one block is slower
  than the others.
- `current_step` is text for humans ("analyzing block 7 of 34"), not a machine state: it is
  the last thing the user wants to read.
- `duration_ms` is calculated by the **server** from `started_at` and `finished_at`. The
  client's clock is not reliable for that.
- The browser reports progress **through the endpoint**, not by writing to the database. The
  database does not accept progress from a client that is not the job's owner.

```python
# application/use_cases/report_progress.py
async def execute(self, cmd: ReportProgress, ctx: AuditContext) -> Job:
    ctx.permissions.require("documents.analyze")

    job = await self.jobs.get_by_id(cmd.job_id)
    if job is None:
        raise NotFoundError("Job not found")
    if job.user_id != ctx.user_id:
        raise ForbiddenError("Cannot report the progress of another job")

    # Monotonicity: progress does not go backwards.
    if cmd.progress <= job.progress:
        return job

    await self.jobs.update_progress(
        job.id, progress=cmd.progress, current_step=cmd.current_step
    )
    if cmd.activity is not None:
        await self.jobs.record_activity(job.id, cmd.activity)
    return job
```

**Asynchronous queue: it lives in the client.** `[DECIDED]` Because the LLM runs in the
browser (ADR-06), **there is no server queue** in v1. Asynchrony is provided by two things:

1. **The Web Worker**, which runs extraction and the LLM without blocking the interface.
   The app keeps responding while a document is analyzed: that is exactly the requirement
   that the application is not affected.
2. **A client-side queue**: if the user selects several documents, they are queued and
   processed one at a time, in order. Each one has its own `Job`.

The server does not run the analysis, but **it is the authority on the state**: it records
the job, receives the progress, and persists it. The client reports; the server decides.

```
Client (browser)                          Server
---------------------                     --------
User selects 5 PDFs
 -> creates 5 Jobs  ------------------->  POST /jobs  (queued)
 -> Web Worker processes the first one
    -> reports progress  --------------->  POST /jobs/{id}/progress
    -> when finished, sends results --->  POST /documents (atomic record)
 -> next document...
```

**The state lives on the server, the execution lives in the client.** That is why the `job`
contract is the same one a worker would use: if tomorrow a hosted mode is added, the worker
consumes the same contract and the UI does not change.

**Abandoned job.** If the user closes the tab halfway through the analysis, the job stays in
`in_progress` forever. It is resolved with two mechanisms:

- The client sends a **heartbeat** with every progress report. A job without a heartbeat for
  more than N minutes is considered abandoned.
- A maintenance task (a Vercel `cron`) marks jobs without a heartbeat as `interrupted`,
  releasing the document so that it can be retried.

Without this, an abandoned analysis leaves the document in a limbo that the user sees as "in
progress" forever.

**Server queue: for the future, not for v1.** `[PROPOSED]` If a hosted mode is added, the
queue enters as `pgmq` inside Postgres: the message carries `job_id` and `document_id`, and
the worker consumes from there. It is documented because the job design already contemplates
it, but **v1 does not need it and must not build it**.

**Refreshing in the UI.** Polling the job endpoint. It is enough for this volume and does not
force keeping connections open, which is a real restriction on function platforms. If later
it is needed, the same endpoint serves SSE.

### 10.5 The JSON artifact and output DTO

The analysis result is **one JSON with the summaries of every block and the executive
summary**. That JSON is what is stored and what is queried.

```json
{
  "document_id": "...",
  "template": { "id": "...", "version": 1 },
  "total_blocks": 50,
  "summaries": [
    { "index": 0, "pages": "1-3", "summary": "...", "structured_data": { } }
  ],
  "executive_summary": "...",
  "risks": [
    {
      "key": "r-3f9a2c",
      "title": "Handling of unencrypted credentials",
      "description": "The credentials appear in plain text in section 4.2.",
      "data": { "category": "Security", "severity": "High" },
      "evidence": { "pages": [12, 13], "quote": "The system stores the keys in plain text." },
      "confidence": "high"
    }
  ]
}
```

**How it is stored.** `document_analyses.summaries` (JSONB) stores the complete array;
`executive_summary` and `risks` are separate because they are queried and filtered
differently. The blocks are also stored in their own table, which is the source for the
detail.

**How it is delivered.** The JSON does **not** leave the API raw. An output DTO maps it:

```python
class BlockSummaryResource(BaseModel):
    index: int
    pages: str
    summary: str

class EvidenceResource(BaseModel):
    """Where the risk is in the document. Without this it is not verifiable."""
    pages: list[int]
    quote: str | None = None

class AnalysisRiskResource(BaseModel):
    """A risk. The envelope is fixed; `data` is defined by the template."""
    key: str
    title: str
    description: str
    data: dict
    evidence: EvidenceResource
    confidence: Literal["high", "medium", "low"]

class AnalysisResource(BaseModel):
    """What the client sees of the analysis. The security boundary."""
    document_id: UUID
    total_chunks: int
    executive_summary: str | None
    risks: list[AnalysisRiskResource]
    summaries: list[BlockSummaryResource]
    template_version: int | None
    template_name: str | None
    analyzed_at: datetime | None
```

**The result contract.** The `risks` `jsonb` has a **fixed** shape: `key`, `title`,
`description`, `evidence`, and `confidence` are **ours**; `data` belongs to the **template**
and that is where the risk fields defined by the customer live.

That division is what allows PP-13 to be closed in any way without breaking what is already
built, and what prepares the management phase: the `key` is stable within an analysis and
the `evidence` makes it possible to verify the risk on the document page.

The complete contract, with the reason for each field and the validation rules, is in
[`docs/ANALYSIS-RESULT-CONTRACT.md`](docs/ANALYSIS-RESULT-CONTRACT.md).

Rules:

- The DTO decides what leaves. Adding a field to the entity does **not** add it to the DTO.
- The DTO contains no business logic and no data access.
- The database `JSONB` is a persistence detail. The DTO is the public contract: if the JSON
  changes shape, the DTO absorbs the change and the frontend does not notice.
- The backend validates the envelope **in addition to** the content: unique `key`,
  `evidence` pages inside the document and covered by some block, `confidence` from an
  allowed value. The client is not a trust boundary.

**The block `index` and the page range are not decoration.** When the system stores records
to answer questions (RAG), the per-block summaries are the fragments that get indexed, and
those two keys are what makes it possible to reconstruct where each answer comes from.
Storing them well today is half the work of tomorrow's RAG.

### 10.6 Retries and timeouts

- The number of retries is bounded (2 by default). An infinite retry in a worker is a work
  bomb.
- Every LLM call has an explicit timeout. Without a timeout, a hung engine leaves the worker
  blocked forever.
- The backoff is exponential with a cap.

---

## 11. Frontend conventions (Vue 3.5)

### 11.1 Structure

```
frontend/src/
  api/         typed HTTP client + interceptors
  stores/      Pinia: session, engine, documents
  views/       pages (routes)
  components/  presentational components
  workers/     Web Worker for ETL/LLM in the browser (browser_local mode)
```

### 11.2 Rules

- **`<script setup>` with the Composition API** in every component. No Options API.
- **Strict TypeScript.** The API types are generated from the backend OpenAPI; they are not
  written by hand.
- **The HTTP client centralizes the token.** A single interceptor adds the bearer and handles
  401 with a redirect to login. The authorization header is never written by hand in a
  fetch.
- **Global state lives in Pinia** (session, engine configuration, document list). A
  component's local state lives in the component.
- **Components do not call the API directly** if there is a store that does. The component
  asks the store; the store calls the API.
- **No `any`.** If the type does not exist, it is defined or generated.
- **Timestamps are parsed at the boundary.** The API delivers ISO-8601; the frontend does not
  guess the format.

### 11.3 Typed HTTP client

```typescript
// api/client.ts
// The installed version of `openapi-fetch` (0.17) uses `baseUrl` (not `baseURL`)
// and does not support middleware in `createClient`: the interceptor is registered with
// `use`. Besides, `fetch` is captured when the client is created, so it is
// resolved on every call so that tests can intercept it.
const client = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_BASE_URL,
  fetch: (request) => globalThis.fetch(request),
})

client.use({
  async onRequest({ request }) {
    const token = await tokenFromSupabase()
    if (token !== null) {
      request.headers.set('Authorization', `Bearer ${token}`)
    }
  },
  async onResponse({ response }) {
    if (response.status === 401) {
      // clear the session and redirect to login, only once
    }
  },
})
```

### 11.4 Browser mode

`[DECIDED]` It is the **only** path in v1. There is no hosted mode (ADR-19).

- The ETL and the LLM run in a **Web Worker**, so as not to block the interface. Several
  documents are queued in the client and processed one at a time.
- The model is stored in Cache API / IndexedDB with `navigator.storage.persist()`, after
  explicit acceptance in a modal. **Cookies are not used**: they support 4 KB.
- The device capacity is detected on entry (`navigator.gpu`, available memory) and shown
  **before** the user chooses a file. If there is no WebGPU, the message is explicit and
  suggests Chrome or Edge: **never** a later failure.
- **The 1.5 to 3 GB download is the real friction point of the product.** The user is
  administrative staff: they have to understand that they are downloading a model, how long
  it takes, and that it stays stored on their device for the next times. The interface shows
  the download progress, explains that it happens only once, and confirms persistence. A
  generic `alert` does not work.
- Progress is shown per block ("block 7 of 34"), because the waiting time is real and long.
  Without visible progress, the user abandons.
- The chunking function is **shared with the backend** (same file, same algorithm): if they
  diverge, the persisted page ranges do not match the calculated ones.
- The backend only receives the already extracted results and persists them by validating the
  schema.
- **The client reports progress, the server decides.** The client never writes directly to
  the database.

### 11.5 Deployment

`[DECIDED]` Tiered deployment. See `docs/ARCHITECTURE.md` section 9 for the detail.

| Tier | Component | v1 platform |
|---|---|---|
| 1 | Static Vue frontend | Vercel (or any CDN) |
| 2 | Stateless FastAPI API | Vercel Functions (Python runtime) |
| 3 | Data and identity | Supabase (Postgres + Auth + RLS + PostgREST) |
| 4 | ETL worker with LLM | Docker on Cloud Run / Fly.io / own server (v2) |

**Rules derived from the platform:**

- **The backend is stateless and HTTP in and HTTP out.** It does not use a TCP connection to
  Postgres in the execution path. That is what makes it portable to Cloudflare Workers.
- **The 4.5 MB request body limit is a design constraint, not an obstacle.** The analysis
  result fits; the PDF does not. If the PDF ever has to be uploaded, it is because the server
  mode was activated, and that endpoint does not go through Vercel Functions.
- **The function has 300 s by default.** The API only receives results: it fits with room to
  spare.
- **Vercel does not run Docker in production.** The `Dockerfile` is for the reproducible
  local environment and for the v2 worker.
- `vercel.json` sets the `maxDuration` per route. It is set explicitly, so that a behavior
  change does not depend on the default.

```json
// vercel.json
{
  "functions": {
    "backend/api/index.py": {
      "maxDuration": 60,
      "excludeFiles": "{tests/**,**/*.test.py,fixtures/**}"
    }
  },
  "rewrites": [
    { "source": "/api/v1/(.*)", "destination": "/backend/api/index.py" }
  ]
}
```

**The Python version is NOT declared in `vercel.json`.** Vercel reads it from the
`requires-python` of `pyproject.toml` or from a `.python-version` at the root. The `runtime`
property of `functions` is for runtimes that are **not natively supported** (such as
`vercel-php`); using it for Python is ignored or breaks the deployment. The same applies to
`builds`/`routes`: `rewrites` is the current form.

> `excludeFiles` is not cosmetic. Python functions are not tree-shaken: Vercel packages
> **everything** it can reach at build time. Without this, the tests travel to the production
> bundle.

---

## 12. Common hard-won lessons

Each of these broke, was invisible, and cost debugging time. They are here because they come
back.

### 12.1 Never auto-baseline migrations in development

Migration tools such as Flyway have a "baseline" option to adopt an existing production
database. In development **the first migration is silently skipped**.

Observed: the tool wrote a baseline mark at version 1 and never ran migration 1. The
database kept a 4-column table while the code selected 13. Every security test passed,
against a schema that did not match the code.

- Development: migrations must apply cleanly to an empty database, always.
- Never enable auto-baseline outside production adoption.
- **Rule:** if your tests pass but you never ran the migration against an empty database,
  your tests prove nothing.

### 12.2 Never edit an applied migration

Migration tools compute a checksum of their files. Editing an applied migration makes
validation fail at startup, with an error that points at the tool, not at your change.

- Schema or data fixes go in a **new migration**.
- Exception: a disposable development database. Delete it and run again from scratch: it is
  faster and cleaner than an incremental fix that nobody will read.

### 12.3 Trailing commas before a closing parenthesis are syntax errors

A column definition with a comma before the `)` —left over from adding fields— fails to
parse. It looks fine while reading it.

- **Rule:** run every migration against an empty database before trusting it.

### 12.4 `now()` cannot appear in a partial-index predicate

Index predicates must be **IMMUTABLE**. Time-dependent functions are STABLE, so they are
rejected — and even if they were accepted, an index whose predicate changes with the clock
is semantically broken.

```sql
-- REJECTED: the functions in the predicate must be IMMUTABLE
CREATE INDEX idx_locked ON users (email)
    WHERE locked_until IS NOT NULL AND locked_until > NOW();

-- CORRECT: index the rows; filter by time in the query
CREATE INDEX idx_locked ON users (locked_until)
    WHERE locked_until IS NOT NULL;
```

### 12.5 SQLState classes are not error types

An integrity constraint violation is a **class**, not a code. `23502` is not-null, `23503` is
foreign key, `23505` is unique, `23514` is check. Mapping the whole class to a single message
turns every integrity failure into the same lie.

Observed: a NOT NULL violation was reported as "the email already exists", hiding the real
error behind a plausible message, and sending debugging in the opposite direction.

- **Rule:** dispatch by the **exact** code, and let anything unknown fall into a generic
  database error that preserves the original.

### 12.6 Rewrapping domain errors breaks HTTP mapping

Catching a domain error and re-raising it as a generic error destroys its type. Most
frameworks resolve handlers by the class of the error **actually raised** — a 409 degrades
to 500.

- The use-case layer must not wrap errors: domain errors are already unchecked.

### 12.7 Concatenating text chunks does not insert spaces

In several languages, a multiline string used inside a concatenation starts immediately at
its first character. A statement that ends in `RETURNING` concatenated with a constant that
starts at `id` produces `RETURNINGid`.

- **Rule:** never rely on implicit spaces when composing SQL from fragments. Be explicit,
  and verify the composed statement.

### 12.8 A passing test suite may not have compiled

Some build commands compile only the production sources. Test sources that fail to compile
simply do not get built — and the result of the previous run is reported as if it were
current.

Observed: a duplicated test method. Every "compile" passed, because none of them compiled
the tests.

- **Rule:** before trusting a green suite, confirm that it actually rebuilt. Clean and run.
  If you saw "nothing to compile", you did not run the tests.

### 12.9 Row mapping must match column by column

When a model gains a field, every projection, every `RETURNING`, and every row mapper must
change. The mismatch appears as a runtime failure far from the edit.

- **Rule:** keep column lists in a shared constant.

### 12.10 Timestamp serialization requires explicit configuration

Most libraries serialize instants as a decimal epoch number if they are not told otherwise.
`1791569826.341885000` is technically valid and practically incorrect for an API.

- **Rule:** configure ISO-8601 explicitly and assert it in a test against the **actual
  body** of the response.

### 12.11 Do not claim a safeguard the code does not enforce

Documenting security mitigations that are not implemented is worse than not documenting
them: it creates false confidence. Be honest in the code and in the documentation about
which mitigations are actually active.

---

## 13. Testing strategy

Tests are not the last step. They are the contract that says the backend can be connected
to a frontend without surprises.

**Rule: an endpoint is not done until it has a test that fails when the endpoint is wrong.**
A test that cannot fail proves nothing.

They are organized by attack surface and life-cycle stage, not by class. Whoever integrates
the frontend asks in this order: does it start?, does it authenticate?, does it do CRUD?, does
it hold under load?, does it break if someone writes it wrong?

**Where each test lives.** The backend and the frontend do not use the same convention, and
that is not an oversight: what is tested and the way it is tested are different things.

| Layer | Convention | Example |
|---|---|---|
| Backend | Folder per test type: `tests/unit/`, `tests/integration/`, `tests/contract/` | `backend/tests/unit/test_config.py` |
| Frontend | File `*.spec.ts` **next to the component** it tests | `frontend/src/views/DocumentsView.spec.ts` |

In the frontend, the test lives with the component because the component is the unit that
moves: when it changes, the test moves with it. The backend folder convention answers a
different question —does this test need a real database?— and in the frontend almost none
of them do.

The practical consequence: `npm run test` runs **all** frontend tests, without filters by
type. A folder filter only makes sense when there are tests of a type that cannot run on
any machine.

### 13.1 Layer 1 — Bootstrap

| Case | Asserts |
|---|---|
| Health endpoint | 200 |
| Database reachable | Health reports "connected" |
| Migrations applied | The history lists every version, successfully |
| Startup with an empty database | No errors: it detects the migration defects that never run |

### 13.2 Layer 2 — Core resource lifecycle

Complete cycle against a real server. No mocks.

| Case | Asserts |
|---|---|
| Create valid | 202, the body reflects the input, persisted |
| Create with a duplicate hash | 409 — not 500 |
| Create without a mandatory field | 422 / 400 |
| Create with an invalid format | 400 |
| Read existing | 200, exact data |
| Read non-existing | 404 |
| List | 200, paginated with correct metadata |
| List empty | 200, empty array — not null |
| Update existing | 200, changed fields |
| Update non-existing | 404 |
| Delete existing | 200, then reading returns 404 |
| Delete non-existing | 404 |
| Delete twice | The second returns 404, not an error |
| Complete cycle in sequence | Create -> read -> update -> delete, correct state at every step |

**Assert the response body, not only the status.** A 201 with the wrong payload passes a
status-only test and breaks the frontend.

### 13.3 Layer 3 — Authentication

| Case | Asserts |
|---|---|
| Valid credentials | 200, token returned |
| Unknown email | 401 |
| Incorrect password | 401 |
| Inactive account | 401 |
| Locked account | 401 |
| Unverified email | 401 if verification is required |
| Login without a body | 400 |
| Login with empty fields | 400 |
| Response to invalid credentials | **Identical** message for unknown user and incorrect password |

### 13.4 Layer 4 — Session lifecycle

The cases that actually break frontend integrations.

| Case | Asserts |
|---|---|
| Authenticated request with a valid token | 200 |
| Request without a token | 401 on protected routes |
| Request with a malformed token | 401 — not 500 |
| Request with a tampered signature | 401 |
| **Two logins, both tokens used** | **Both work: several devices is normal** |
| Logout, reuse of the same token | **401 immediately, without waiting for expiration** |
| Revoke all sessions | Every previous token returns 401 |
| List own sessions | Returns only that user's sessions |
| Revoke another user's session | 403 / 404 — **never** succeeds |
| Token after deleting the account | 401 |

Two deserve emphasis:

- **Logout must invalidate immediately.** If the token keeps working after logout,
  revocation is not implemented and the whole stateful session design is decoration.
- **Cross-access to another user's sessions must be rejected.** Returning another user's
  sessions is an authorization error, not an aesthetic detail.

### 13.5 Layer 5 — Injection

Against a real server with a real database. Mocked repositories do not detect this: **the
vulnerability is in the query**.

| Attack | Input | Asserts |
|---|---|---|
| SQLi in a text field | `' OR '1'='1' --` | It is treated as literal data; no 500; it is stored as the literal string |
| SQLi in an email | `' UNION SELECT ... --` | 400 or stored literally, never executed |
| SQLi for mass deletion | `'; DROP TABLE users; --` | The table still exists afterwards |
| Concurrent SQL injection burst | Same payload × 20 concurrent requests | No 500 responses |
| Stored XSS | `<script>alert(1)</script>` in a name | It is stored and returned as is; **the API does not execute it** |
| Unicode / emoji | Emails and names with them | Accepted or a clean 400 — never 500 |
| Oversized input | 10 MB string | 400 / 413 — not a memory error |
| Null / wrong type | `"name": null`, `"name": 123` | 400 |
| Unknown fields in the body | Extra JSON keys | The behavior is deliberate and documented |

**The cleanup assertion is mandatory for destructive payloads.** "No 500" is not enough: it
has to assert that the table survived.

### 13.6 Layer 6 — Abuse and concurrency

| Case | Asserts |
|---|---|
| N users created simultaneously | All succeed; no 500; no lost writes |
| Concurrent registrations with the same email | Exactly one 201; the rest 409 |
| 100 sequential registrations | No connection exhaustion, no 500 |
| 100 updates on one row | Consistent final state |
| 100 deletes on one row | The first succeeds; the rest 404 |
| Mixed CRUD, many threads | No 500 anywhere |

### 13.7 Layer 7 — Serialization contract

The frontend integrator is tied to this, so it is tested explicitly.

| Field | Asserts |
|---|---|
| Timestamps | ISO-8601 string that complies with RFC 3339 — **not** a decimal number |
| Timestamps parse in JS | `new Date(value)` returns the correct year |
| Booleans | JSON `true` / `false`, not `0`/`1` nor `"true"` |
| Nulls | Explicit `null` where missing — neither absent keys nor `"null"` |
| IDs | Numbers stay numbers; large IDs do not lose precision |
| Envelope | The same shape on success and on error |
| Error envelope | Contains a machine-readable identifier, not only prose |

> A decimal epoch for `Instant` is the classic example of a field that passes every status
> test and still breaks the frontend: JavaScript expects milliseconds, the API sends seconds,
> and the client renders 1970 without an error anywhere.
> **Assert the format in the response body.**

### 13.8 Layer 8 — Domain and pipeline (unit tests)

No database, no network, no real LLM.

| Case | Asserts |
|---|---|
| Chunking with overlap | The blocks cover every page; the overlap is the configured one |
| Chunking with invalid parameters | `page_size < 1` and `overlap >= size` raise an error |
| Validation of the LLM output | JSON that does not meet the schema produces a retry and, once exhausted, a domain error |
| Idempotency | Reprocessing a completed document does not duplicate rows |
| Document without a text layer | It is marked as an explicit error, not as an empty analysis |
| Hash calculation | The same content produces the same hash; different content, another hash |

### 13.9 How many tests

**One per acceptance criterion, and one per error path. Not one more.**

Every criterion of the user story (CA) has its test, and every error path (SP) has its own.
That is what makes it possible to mark the criterion as PASS, and with that it is met: a
criterion without a test is an unfinished user story.

What is **not** added:

- Batteries of edge cases that no criterion names.
- Tests that repeat what another one already covers.
- One test per combination of inputs of the same layer.

A user story with fourteen criteria and ten error paths has, with this rule, around
twenty-five tests. **The number matters**: the suite runs on every change, and a suite of two
hundred tests is a suite nobody waits for. The cost of that suite is not writing it: it is
maintaining it and waiting for it.

An edge case enters when a criterion or an error path names it. If while designing it a case
appears that nobody named, that case is not a test: it is a question for the user story.

---

## 14. Verification checklist

The complete version, with the privacy and delivery gates, is in
[`CHECKLIST.md`](CHECKLIST.md). Summary:

**Schema**
- [ ] The migrations apply cleanly against an **empty** database
- [ ] There is no auto-baseline outside production adoption
- [ ] No applied migration was edited
- [ ] RLS active and verified with a real user

**Security**
- [ ] Passwords with argon2id/bcrypt (if the backend issues credentials)
- [ ] Every seed hash **verified** with the real verification function
- [ ] No response body contains a password hash or a token hash
- [ ] `service_role` does not serve end-user requests
- [ ] The file's real type is validated, not only its extension

**Architecture**
- [ ] No router calls a repository directly
- [ ] No use case builds HTTP schemas
- [ ] `domain/` imports nothing from `adapters/` or from frameworks
- [ ] Every entity passed the decision gate: no empty DTOs, no pass-through use cases
- [ ] Column lists are a shared constant

**Errors**
- [ ] Every domain error maps to its expected status
- [ ] No domain error is caught and rewrapped in a generic one
- [ ] Integrity violations are dispatched by the exact SQLState code

**Correctness**
- [ ] Timestamps are serialized as ISO-8601, asserted against the **actual body**
- [ ] A clean build compiles **the tests**, not only the production sources
- [ ] The suite was rerun from clean and really rebuilt

**Privacy**
- [ ] The PDF is archived in private storage and is **only** deleted when deleting the
      document. It is not deleted when the pipeline finishes (ADR-20)
- [ ] No extracted text appears in logs, traces, or metrics

---

## 15. How we work: stories guide, the checklist verifies

> This section is read **before** writing code. It is the one that avoids the two most common
> mistakes: implementing "the gate" without knowing which user story it is, and closing a
> user story without activating the checklist items that belong to it.

### 15.1 The rule

**User stories guide.** They are the unit of work. Each one describes a user behavior, with
its happy path, its error paths, and its acceptance criteria. **One user story** is
implemented, not "one gate".

**The checklist verifies.** A gate **is not implemented**: it is a condition that the code
either has or does not have. It is marked `[x]` when the code that supports it exists and is
verified, **with the evidence next to it**.

> A gate is not a task. It is a property that the code either has or does not have.

### 15.2 The four-step cycle

```
1. Choose the next user story (by the dependency graph in docs/HU/INDEX.md)
2. Implement its behavior, with its tests
3. Verify the checklist items that this user story touches  ->  mark [x] with the evidence
4. The user story is ready when its acceptance criteria PASS
```

Step 3 is the one that connects the two things: **closing a user story activates its items**.
Not the other way around.

**The "PR" criterion of an item is concrete:** either there is a test that proves it, or one
can point to the line of code or command that proves it, or it is **not complete**.
A `[x]` without evidence is a promise, and a promise does not close a gate.

### 15.3 Which user story affects which gate

The map is in [`CHECKLIST.md`](CHECKLIST.md), section **"Gates by user story"**. It is the
only place where, for every user story, the items activated when closing each one are shown.

Before starting a user story, look at that row. When finished, mark those items.

### 15.4 Branch naming

The branch is the unit of delivery, and the **user story** is what gets delivered. That is
why it carries the user-story number:

```
feat/hu-01-session
feat/hu-06-document-upload
fix/hu-09-paginated-query
```

| What the branch does | Name | Example |
|---|---|---|
| Closes a user story | `feat/hu-<NN>-<what it does>` | `feat/hu-06-document-upload` |
| Closes a user story and fixes something | `fix/hu-<NN>-<what it does>` | `fix/hu-09-paginated-query` |
| It is a block that is **not** a user story | `feat/<block>-<what it does>` | `feat/schema-rls-migration` |
| Documentation only | `docs/<what it documents>` | `docs/result-contract` |

The third case exists because there is work that closes no user story: the migration, the
skeleton, and the contracts are **blocks**, and they are named after what they do.

> The user-story number is what makes the convention useful: without it, a branch says which
> *area* it touches, but not what it **closes**.

### 15.5 One branch per user story, not per layer

The backend and the frontend of one user story go **on the same branch**, in the same pull
request.

The reason is the cycle: a user story is closed when its acceptance criteria PASS and its
checklist items are marked with the evidence. With separate branches, the user story stays
open across two pull requests and there is an intermediate state in which "the user story is
half done".

### 15.6 Before opening a pull request

- [ ] The branch is up to date with `main`
- [ ] The branch says which user story it closes, and the PR repeats it in the title
- [ ] The **acceptance criteria** of the user story have a test
- [ ] The **checklist items** that this user story touches are marked, with evidence
- [ ] The PR explains the **why**, not only the **what**
- [ ] There are no secrets, no `.env`, and no real customer data

The complete guide to commits and pull requests is in
[`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## 16. Readiness gate: is the backend ready for a frontend?

Run before declaring the API consumable. Every item must be verified against a **running
server**, not a mock.

**Endpoints**
- [ ] The health endpoint responds
- [ ] Every route is documented with method, path, request shape, and response shape
- [ ] The statuses match the table in section 1.10

**Contract**
- [ ] Timestamps are ISO-8601 and verified in a JavaScript `Date`
- [ ] Error responses share a single envelope shape
- [ ] Pagination returns metadata, not a bare array
- [ ] Output DTOs expose no sensitive field (inspection of the actual body)

**Auth**
- [ ] Login returns a token that is usable immediately
- [ ] Protected routes reject absent, malformed, and tampered tokens
- [ ] Logout invalidates the token immediately
- [ ] Two simultaneous logins both work

**Data**
- [ ] The CRUD life cycle passes end to end
- [ ] Soft-deleted rows are excluded from reads
- [ ] Duplicate unique values return 409

**Resilience**
- [ ] The injection suite passes without 500 and without destroying data
- [ ] The concurrency suite passes
- [ ] Locked, inactive, and deleted accounts cannot sign in

**Reproducibility**
- [ ] The migrations apply cleanly to an empty database
- [ ] The seed-data logins are verified against the real verifier

**Pipeline**
- [ ] The upload returns 202 and the document is queued
- [ ] The document status is queryable until the pipeline finishes
- [ ] An invalid document produces an explicit error, not an empty analysis

**Gate rule:** if one item fails, the backend is not ready. A frontend built on a half-done
API absorbs every gap as if it were its own error.

---

## 17. Adding a new entity

1. **Write the migration.** Include the security fields from day one
   (`created_at`, `updated_at`, `deleted_at`, `organization_id`).
2. **Run it against an empty database.** Confirm.
3. **Domain entity.** Immutable, without serialization concerns, in `domain/entities/`.
4. **Ports.** In `domain/ports/`, only the methods that the use case uses.
5. **Decision gate.** Create only what the answers require.
6. **Port implementation.** In `adapters/supabase/`, with the shared column constant.
7. **Use case.** In `application/use_cases/`. The transaction lives here.
8. **Input adapter.** In `adapters/http/routers/`. Orchestration only.
9. **Input and output schemas.** In `adapters/http/schemas/`. The Resource decides what
   leaves.
10. **Register the router** in `main.py`, only once.
11. **Wire the dependencies** in `adapters/http/deps.py`.
12. **Write the tests** of the use case: the CRUD life cycle at minimum.
13. **If the entity requires a controlled action**, add the permission to the matrix in data
    (`permissions` + `role_permissions`) and check the permission in the use case. Do not
    check it only in the router, and do not hard-code it as an `if role == "admin"`.
14. **Pass the checklist and the readiness gate.**

---

## 18. References

| Document | What it contains |
|---|---|
| [`docs/PRODUCT-CONTEXT.md`](docs/PRODUCT-CONTEXT.md) | Product: what it does, for whom, under which constraints |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Stack, structure, data model, ADRs |
| [`docs/PENDING-DECISIONS.md`](docs/PENDING-DECISIONS.md) | Open questions with assumptions |
| [`CHECKLIST.md`](CHECKLIST.md) | Complete verification gates |
| [`AGENTS.md`](AGENTS.md) | Repository rules |
