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
2. [Per-entity decision gate](#2-per-entity-decision-gate)
3. [Quick start: starting a new project](#3-quick-start-starting-a-new-project)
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

class CrearAnalisisRequest(BaseModel):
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
async def crear_documento(
    cmd: CrearAnalisisRequest,
    ctx: AuditContext = Depends(contexto_auditoria),
    caso: CrearDocumento = Depends(caso_crear_documento),
):
    """Registers a document and queues analysis. Returns 202; analysis is not completed here."""
    documento = await caso.ejecutar(cmd, ctx)
    return Respuesta.ok(
        data=DocumentoResource.from_model(documento),
        mensaje="Document processing",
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
class CrearDocumento:
    documentos: DocumentoRepository      # puerto
    documentos_por_hash: DocumentoPorHash  # puerto
    storage: Almacenamiento              # puerto
    cola: ColaDeTrabajos                # puerto
    reloj: Reloj                       # puerto
    uow: UnitOfWork                    # puerto

    async def ejecutar(self, cmd, ctx: AuditContext) -> Documento:
        # 1. Business policy: do not process the same file twice.
        previo = await self.documentos_por_hash.buscar(cmd.hash_sha256, ctx.usuario_id)
        if previo is not None:
            raise DocumentoDuplicadoError(previo.id)

        # 2. Business rule: the initial state is in_progress.
        documento = Documento(
            usuario_id=ctx.usuario_id,
            organizacion_id=ctx.organizacion_id,
            nombre_archivo=cmd.nombre_archivo,
            hash_sha256=cmd.hash_sha256,
            modo_procesamiento=cmd.modo,
            estado=EstadoDocumento.EN_PROCESO,
            creado_en=self.reloj.ahora(),
        )

        # 3. The use case, not the repository, opens the transaction.
        async with self.uow.transaccion() as u:
            documento_id = await u.documentos.crear(documento)

        # 4. Queue the job. The pipeline does NOT run inside the request.
        await self.cola.encolar(documento_id=documento_id)

        await ctx.auditoria.registrar("documento.creado", documento_id)
        return documento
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
# domain/ports/documentos.py
from typing import Protocol, Sequence
from uuid import UUID

class DocumentoRepository(Protocol):
    """Output port. Defined by the domain and implemented by the infrastructure."""

    async def listar(
        self,
        usuario_id: UUID,
        organizacion_id: UUID | None,
        estado: str | None,
        pagina: int,
        tamano: int,
    ) -> tuple[Sequence[Documento], int]: ...

    async def obtener_por_id(self, documento_id: UUID) -> Documento | None: ...

    async def obtener_por_hash(
        self, hash_sha256: str, usuario_id: UUID
    ) -> Documento | None: ...

    async def crear(self, documento: Documento) -> UUID: ...

    async def marcar_completado(
        self, documento_id: UUID, total_paginas: int
    ) -> None: ...

    async def marcar_error(self, documento_id: UUID, mensaje: str) -> None: ...
```

```python
# adapters/supabase/documentos.py
from supabase import AsyncClient

class DocumentoRepositorySupabase:
    """Implements the port with the Supabase HTTP client (PostgREST).

    The request carries the user's JWT: PostgREST uses it to evaluate RLS policies.
    The repository therefore does not decide visibility.
    """

    def __init__(self, cliente: AsyncClient) -> None:
        self._cliente = cliente

    async def obtener_por_id(self, documento_id: UUID) -> Documento | None:
        respuesta = await self._cliente.table("documentos").select(
            "*",
        ).eq("id", str(documento_id)).is_("eliminado_en", "null").limit(1).execute()
        filas = respuesta.data
        return mapear_a_entidad(filas[0]) if filas else None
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
# domain/entities/documento.py
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID

class EstadoDocumento(StrEnum):
    EN_PROCESO = "en_proceso"
    COMPLETADO = "completado"
    ERROR = "error"

@dataclass(frozen=True)
class Documento:
    id: UUID
    usuario_id: UUID
    organizacion_id: UUID | None
    nombre_archivo: str
    hash_sha256: str
    total_paginas: int | None
    modo_procesamiento: str
    estado: EstadoDocumento
    error_mensaje: str | None
    creado_en: datetime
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
# adapters/http/schemas/documento.py
class DocumentoResource(BaseModel):
    """What the client sees. The API security boundary."""

    id: UUID
    nombre_archivo: str
    total_paginas: int | None
    modo_procesamiento: str
    estado: str
    error_mensaje: str | None
    creado_en: datetime          # serializado en ISO-8601 por configuracion global

    @classmethod
    def from_model(cls, documento: Documento) -> "DocumentoResource":
        # user_id, hash_sha256, internal organization_id: never exposed
        return cls(
            id=documento.id,
            nombre_archivo=documento.nombre_archivo,
            total_paginas=documento.total_paginas,
            modo_procesamiento=documento.modo_procesamiento,
            estado=documento.estado.value,
            error_mensaje=documento.error_mensaje,
            creado_en=documento.creado_en,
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

class Respuesta(BaseModel, Generic[T]):
    success: bool
    message: str
    data: T | None = None
    errors: list["DetalleError"] | None = None
    timestamp: datetime

    @classmethod
    def ok(cls, data: T, mensaje: str = "OK") -> "Respuesta[T]":
        return cls(
            success=True,
            message=mensaje,
            data=data,
            errors=None,
            timestamp=datetime.now(timezone.utc),
        )
```

### 1.10 Exception / errors

**Does:** each domain error carries its own HTTP semantics; a global handler maps it.
**Does not:** rely on generic runtime errors.

| Error de dominio | Status |
|---|---|
| `ValidacionError` | 400 |
| `NoAutenticadoError` | 401 |
| `ProhibidoError` | 403 |
| `NoEncontradoError` | 404 |
| `ConflictoError` / `DocumentoDuplicadoError` | 409 |
| `PayloadDemasiadoError` | 413 |
| `ErrorInesperado` | 500 |

```python
# domain/errors.py
class ErrorDominio(Exception):
    """Base. Los errores de dominio son unchecked y no se reenvuelven."""
    codigo: str = "error_dominio"
    status_http: int = 500
    mensaje: str = "Error inesperado"

class DocumentoDuplicadoError(ErrorDominio):
    codigo = "documento_duplicado"
    status_http = 409
    def __init__(self, documento_id: UUID) -> None:
        super().__init__(f"El documento {documento_id} ya fue procesado")
        self.documento_id = documento_id
```

```python
# adapters/http/error_handlers.py
@app.exception_handler(ErrorDominio)
async def manejar_error_dominio(request: Request, exc: ErrorDominio) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_http,
        content={
            "success": False,
            "message": str(exc),
            "data": None,
            "errors": [{"codigo": exc.codigo, "detalle": str(exc)}],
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
| Supabase Auth | Valida el JWT de Supabase (firma, `exp`, `aud`, `role`) y resuelve `sub` | Sin hashing de contrasenas, sin tabla de sesiones propias |
| JWT propio | Emite, firma, guarda `sha256(token)` en tabla de sesiones, revoca | Todo el baseline de la seccion de seguridad |

In both cases, the backend **never** uses `service_role` for end-user requests: that disables
RLS and leaves isolation solely to application code.

```python
# adapters/http/middleware.py
class ContextoAuditoriaMiddleware(BaseHTTPMiddleware):
    """Construye el contexto antes del handler. Credenciales invalidas -> contexto
    anonimo, no 401 inmediato. Los endpoints protegidos llaman a un guard."""

    async def dispatch(self, request, call_next):
        request.state.auditoria = await self._construir_contexto(request)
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

class Configuracion(BaseSettings):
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
supabase start                 # stack local: Postgres + Auth + PostgREST + Storage
supabase db reset              # destruye y recrea la base desde las migraciones
                               #   <- fastest way to test
supabase migration new         # crea una migracion nueva (SQL puro)
supabase db push               # aplica las migraciones al proyecto de Supabase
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
supabase start          # levanta el stack local completo
supabase status         # URL y llaves del stack local
supabase db reset       # destruye y recrea la base  <- la forma mas rapida de probar
                        #   que las migraciones aplican limpio
supabase migration new  # crea una migracion nueva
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
    """Una transaccion. Un caso de uso, un commit."""

    documentos: DocumentoRepository
    bloques: BloqueRepository
    analisis: AnalisisRepository

    async def __aenter__(self) -> "UnitOfWork": ...
    async def __aexit__(self, exc_type, exc, tb) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...
```

The use-case pattern:

```python
async with self.uow as u:
    try:
        documento_id = await u.analisis.registrar(documento, bloques, analisis)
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
async def registrar(self, documento: Documento, bloques: list[Bloque], analisis: Analisis) -> UUID:
    respuesta = await self._cliente.rpc(
        "save_analysis",
        {
            "p_documento_id": str(documento.id),
            "p_bloques": [b.to_dict() for b in bloques],
            "p_resumen_ejecutivo": analisis.resumen_ejecutivo,
            "p_riesgos": analisis.riesgos,
            "p_plantilla_id": str(analisis.plantilla_id),
            "p_plantilla_version": analisis.plantilla_version,
            "p_modelo": analisis.modelo,
            "p_total_bloques": len(bloques),
        },
    ).execute()
    return UUID(respuesta.data)
```

### 6.1 Transactions without a TCP connection (PostgREST)

`[DECIDIDO]` El backend habla con Supabase **por HTTP**, no por una conexion TCP a Postgres.
Eso lo deja stateless y portable entre plataformas de funciones. Ver ADR-04.

El precio es que **PostgREST no tiene transacciones de varias sentencias**. La operacion
atomica "guardar documento + N bloques + analisis" se resuelve con una **funcion de Postgres**
llamada por RPC:

```sql
-- supabase/migrations/005_rpc_functions.sql
create or replace function public.save_analysis(
  p_documento_id       uuid,
  p_bloques            jsonb,
  p_resumen_ejecutivo  text,
  p_riesgos            jsonb,
  p_plantilla_id       uuid,
  p_plantilla_version  int,
  p_modelo             text,
  p_total_bloques      int
) returns uuid
language plpgsql
security definer
set search_path = public
as $$
declare
  v_bloque jsonb;
  v_indice int := 0;
  v_documento uuid;
  v_analisis_id uuid;
  v_plantilla_anterior uuid;
  v_version_anterior int;
  v_modelo_anterior text;
  v_resumen_anterior text;
  v_riesgos_anterior jsonb;
  v_resumenes_anterior jsonb;
  v_hay_anterior boolean := false;
begin
  -- 1. El aislamiento NO se da por sentado: se comprueba aqui, dentro de la transaccion.
  select d.id into v_documento
  from public.documentos d
  where d.id = p_documento_id
    and d.usuario_id = auth.uid()
    and d.eliminado_en is null;

  if v_documento is null then
    raise exception 'not_found' using errcode = 'P0002';
  end if;

  -- 2. Se captura el analisis vigente ANTES de sobrescribirlo: despues ya no existira.
  select a.id, a.plantilla_id, a.plantilla_version, a.modelo,
         a.resumen_ejecutivo, a.riesgos, a.resumenes
  into v_analisis_id, v_plantilla_anterior, v_version_anterior, v_modelo_anterior,
       v_resumen_anterior, v_riesgos_anterior, v_resumenes_anterior
  from public.analisis_documentos a
  where a.documento_id = v_documento;

  v_hay_anterior := v_analisis_id is not null;

  delete from public.bloques where documento_id = v_documento;

  for v_bloque in select * from jsonb_array_elements(p_bloques) loop
    insert into public.bloques (
      documento_id, usuario_id, indice, pagina_inicio, pagina_fin,
      resumen, datos_estructurados
    )
    values (
      v_documento, auth.uid(), v_indice,
      (v_bloque->>'pagina_inicio')::int, (v_bloque->>'pagina_fin')::int,
      v_bloque->>'resumen', v_bloque->'datos_estructurados'
    );
    v_indice := v_indice + 1;
  end loop;

  -- 3. El analisis vigente. Uno por documento.
  insert into public.analisis_documentos (
    documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
    total_bloques, resumen_ejecutivo, riesgos, resumenes
  )
  values (
    v_documento, auth.uid(), p_plantilla_id, p_plantilla_version, p_modelo,
    p_total_bloques, p_resumen_ejecutivo, p_riesgos,
    (select coalesce(jsonb_agg(jsonb_build_object(
        'indice', b.indice,
        'paginas', b.pagina_inicio || '-' || b.pagina_fin,
        'resumen', b.resumen
     ) order by b.indice), '[]'::jsonb)
     from public.bloques b where b.documento_id = v_documento)
  )
  on conflict (documento_id) do update set
    plantilla_id = excluded.plantilla_id,
    plantilla_version = excluded.plantilla_version,
    modelo = excluded.modelo,
    total_bloques = excluded.total_bloques,
    resumen_ejecutivo = excluded.resumen_ejecutivo,
    riesgos = excluded.riesgos,
    resumenes = excluded.resumenes
  returning id into v_analisis_id;

  -- 4. El analisis anterior pasa al historial (ADR-25).
  if v_hay_anterior then
    insert into public.analisis_historial (
      documento_id, usuario_id, plantilla_id, plantilla_version, modelo,
      resumen_ejecutivo, riesgos, resumenes, reemplazado_por, creado_en
    )
    values (
      v_documento, auth.uid(), v_plantilla_anterior, v_version_anterior,
      v_modelo_anterior, v_resumen_anterior, v_riesgos_anterior,
      v_resumenes_anterior, v_analisis_id, now()
    );
  end if;

  -- 5. El documento y el trabajo quedan cerrados en la MISMA transaccion.
  update public.documentos
  set estado = 'completado', error_mensaje = null, actualizado_en = now()
  where id = v_documento;

  update public.trabajos
  set estado = 'completado', finalizado_en = now(),
      duracion_ms = extract(epoch from (now() - iniciado_en)) * 1000
  where documento_id = v_documento and estado in ('en_cola', 'en_proceso');

  return v_documento;
end;
$$;
```

> **`resumenes` se construye dentro de la base.** El cliente envia los bloques, no el
> arreglo de resumenes duplicado. Si el payload trajera los dos, un documento de 250
> paginas (125 bloques) mandaria el doble de lo necesario y se acercaria al limite de
> 4.5 MB de Vercel Functions. Ver I-10 del informe de validacion.

Reglas para las funciones de Postgres:

- `security definer` cambia el contexto de ejecucion: **la funcion tiene que comprobar el
  permiso a mano**, porque RLS no aplica dentro de un `definer` con el rol del propietario.
  La comprobacion va dentro de la funcion, en la misma transaccion.
- `set search_path = public` es obligatorio: sin eso, la funcion es vulnerable a secuestro
  de objetos.
- El JSONB entra por el cuerpo de la funcion y se valida en Python **antes** de llamar.
  La funcion no es la frontera de confianza.
- `raise exception ... using errcode` permite mapear el error a un codigo HTTP concreto en
  el manejador global.

**Consequence for ports:** the persistence port declares atomic persistence as **one call**
(`save_analysis`), not three separate calls. The use case does not need to know that a
PostgreSQL function implements it.

**`save_analysis` also handles reanalysis.** The same function handles initial analysis and
reanalyzing a document (HU-10): if a current analysis exists, it moves to history and the
new analysis replaces it. Everything occurs in one transaction: either both changes commit,
or neither does.

---

## 7. Dependency injection

El `new` manual deja de escalar a partir de unos pocos componentes. En FastAPI, la
dependencia se declara con `Depends` y la composicion vive en un unico lugar.

```python
# adapters/http/deps.py
def caso_crear_documento(
    uow: UnitOfWork = Depends(unit_of_work),
    documentos: DocumentoRepository = Depends(documento_repository),
    storage: Almacenamiento = Depends(almacenamiento),
    cola: ColaDeTrabajos = Depends(cola),
    reloj: Reloj = Depends(reloj_sistema),
) -> CrearDocumento:
    return CrearDocumento(
        documentos=documentos,
        documentos_por_hash=documentos,
        storage=storage,
        cola=cola,
        reloj=reloj,
        uow=uow,
    )
```

Reglas:

- **Inyeccion por constructor** en todo el codigo de dominio y aplicacion. Hace las
  dependencias explicitas y mantiene la clase testeable sin framework.
- El **router** es el unico lugar donde se conocen FastAPI y las dependencias.
- Los puertos se resuelven en un unico modulo de composicion, no dispersos por los routers.
- El filtro de autenticacion se registra **exactamente una vez**. Registrarlo dos veces
  produce el doble de trabajo por peticion y dos contextos de auditoria.

---

## 8. Pagination

**Peticion:** `(page, size)` con valores por defecto — pagina 1, tamano 20, maximo 100. Se
**recorta** (clamp), no se rechaza.

**Respuesta:** la pagina de datos mas los metadatos que la UI necesita para pintar los
controles.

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

Devuelve los metadatos. Un cliente que recibe solo un array desnudo no puede construir los
controles de paginacion sin una segunda peticion.

---

## 9. Audit context

Un objeto que lleva **quien** esta haciendo la peticion, construido por el middleware antes
del handler y pasado a los casos de uso.

**Campos:** id de usuario (nulo si anonimo), nombre de usuario, id de sesion o token (la
llave de revocacion), rol, id de organizacion, accion, IP del cliente.

**Reglas:**

- Los casos de uso reciben este objeto y **nunca ven el token**.
- Credenciales invalidas, expiradas o revocadas producen un contexto **anonimo**, no un 401
  inmediato. Los endpoints que requieren autenticacion llaman a un guard.
- Para pruebas, se reemplaza el middleware por uno que fije el contexto directamente.

La bitacora de auditoria escribe a un **canal separado** de los logs de negocio, con
retencion independiente. Los datos de auditoria y los de depuracion tienen ciclos de vida
y audiencias distintos; rutearlos juntos significa que no puedes conservar los registros
de auditoria sin conservar el ruido de depuracion, ni soltar el ruido sin soltar la
auditoria.

> **El contenido del documento nunca se registra.** Ni en auditoria, ni en logs, ni en
> trazas, ni en metricas.

### 9.1 Roles and permissions

**Hace:** determinar que puede hacer cada usuario, con una matriz que vive en datos.
**No hace:** reemplazar RLS. Son capas complementarias: **RLS filtra filas**, el **permiso
filtra acciones**.

**Reglas:**

- El permiso se comprueba **en el caso de uso**. Un router que consulta el permiso y un
  caso de uso que lo vuelve a comprobar es redundante; un router que lo consulta y un caso
  de uso que no, es un agujero.
- Un permiso **ausente se deniega**. Nunca "permitido por defecto".
- **La respuesta depende del orden de las comprobaciones, y el orden es fijo** (ADR-30):

  | Situacion | Respuesta |
  |---|---|
  | El usuario **no tiene el permiso** que la accion exige | **403** |
  | El usuario **si tiene el permiso**, pero la fila no aparece (no existe, o es de otra organizacion y RLS la filtro) | **404** |

  El caso de uso comprueba **el permiso primero** y la fila despues. Por eso no necesita
  `service_role` para distinguir "no existe" de "no lo puedes ver": si el permiso falta, la
  respuesta es 403 sin haber consultado nada; si el permiso esta, la consulta con el JWT
  del usuario ya aplico RLS, y lo que no aparece se responde 404.

- Por que no se responde siempre 404: un 403 es honesto cuando el usuario **ya sabe** que
  el recurso existe, porque esta en su propia organizacion. Ocultarlo no aporta seguridad:
  el permiso ya no deja pasar la accion.
- Por que no se responde siempre 403: un 403 sobre un recurso de **otra organizacion**
  confirmaria que ese identificador existe. Ahi si es 404.
- La comprobacion produce `ProhibidoError`, un error de dominio con status 403.

```python
# domain/services/permisos.py
@dataclass(frozen=True)
class Permisos:
    """Permisos efectivos de un usuario, resueltos una vez por peticion."""

    _concedidos: frozenset[str]

    def exige(self, permiso: str) -> None:
        if permiso not in self._concedidos:
            raise ProhibidoError(f"Falta el permiso '{permiso}'")

    def permite(self, permiso: str) -> bool:
        return permiso in self._concedidos
```

```python
# application/use_cases/eliminar_documento.py
async def ejecutar(self, cmd, ctx: AuditContext) -> None:
    ctx.permisos.exige("documentos.borrar")          # <- aqui, no en el router

    documento = await self.documentos.obtener_por_id(cmd.documento_id)
    if documento is None:
        raise NoEncontradoError("Documento no encontrado")
    if documento.usuario_id != ctx.usuario_id and not ctx.permisos.permite(
        "analisis.ver_todos"
    ):
        raise ProhibidoError("No puede eliminar un documento de otro usuario")

    await self.documentos.marcar_eliminado(cmd.documento_id)
```

**La matriz vive en datos.** Un permiso es una fila en `permisos` y su asignacion, una fila
en `rol_permisos`. Agregar `plantillas.editar` es un `insert`, no un despliegue.

```sql
insert into permisos (clave, descripcion) values ('plantillas.editar', 'Modificar plantillas');
insert into rol_permisos (rol, permiso) values ('admin', 'plantillas.editar');
```

### 9.2 User administration

Crear usuarios en Supabase requiere la `service_role`, que por regla general no debe tocar
el backend. La excepcion es **estrecha, delimitada y documentada**:

- La `service_role` vive **solo** en `adapters/supabase/admin.py`.
- Ese adaptador expone **unicamente** operaciones de aprovisionamiento: crear usuario,
  asignar rol y organizacion, desactivar, restablecer contrasena.
- Ningun router de peticiones de usuario final llega a el. El unico endpoint que lo invoca
  exige `usuarios.gestionar`.
- Toda operacion se registra en la bitacora de auditoria con el actor.
- La `service_role` **nunca** lee ni escribe datos de negocio: para eso se reenvia el JWT
  del usuario y deja que RLS filtre.

> Documentar la excepcion es obligatorio. Una regla "no uses service_role" sin nombrar la
> excepcion produce dos ejemplos: el que la evade sin decirlo y el que la necesita y no la
> documenta.

### 9.3 The email port
`[DECIDIDO]` Enviar correo es una capacidad de **salida**, como el LLM o la base de datos:
se define un puerto y la infraestructura lo implementa. Nunca se llama a un proveedor de
correo desde un caso de uso.

```python
# domain/ports/notificador.py
class NotificadorCorreo(Protocol):
    """Puerto de salida. Enviar correo, no decidir que se escribe."""

    async def enviar_credencial_temporal(
        self, correo: str, contrasena_temporal: str, enlace_confirmacion: str
    ) -> None: ...
```

Implementaciones:

- **Real:** un proveedor (Resend, Amazon SES o SMTP). Requiere una variable de entorno
  mas y, en el caso de SMTP, configuracion de remitente y TLS.
- **Desarrollo:** una que solo escribe el correo en el log. Sin ella, el flujo de alta de
  usuarios no se puede probar sin contratar un servicio de correo.

**El cuerpo del correo es del caso de uso, el envio es del adaptador.** Si manana se cambia
a un enlace de un solo uso en vez de una contrasena autogenerada, el unico archivo que
cambia es el que compone el mensaje.

**Reglas de seguridad del correo con credenciales:**

- La contrasena temporal se genera con un generador criptografico, no con `random`.
- El perfil se marca con `debe_cambiar_contrasena = true`, y el frontend fuerza el cambio
  en el primer inicio de sesion. La contrasena temporal deja de servir para siempre.
- El correo **nunca** se registra en logs de negocio. Se registra que se envio, no su
  contenido.

```python
# domain/services/credenciales.py
import secrets

def generar_contrasena_temporal(longitud: int = 20) -> str:
    """Credencial de un solo uso para el alta de usuarios.

    Se genera con secrets, no con random: una contrasena predecible para un usuario
    recien creado es una puerta abierta, no una comodidad.
    """
    alfabeto = string.ascii_letters + string.digits
    return "".join(secrets.choice(alfabeto) for _ in range(longitud))
```

### 9.4 The storage port

`[DECIDIDO]` Guardar y leer archivos es una capacidad de **salida**, como el LLM, el correo o
la base de datos. Se define un puerto y la infraestructura lo implementa.

```python
# domain/ports/almacenamiento.py
from typing import Protocol

class Archivo(Protocol):
    nombre: str
    tipo_mime: str
    tamano: int
    contenido: bytes

class Almacenamiento(Protocol):
    """Puerto de salida. Guardar, descargar y eliminar archivos.

    No decide quien puede ver que: eso lo resuelve el caso de uso, con el permiso.
    """

    async def guardar(self, bucket: str, ruta: str, archivo: Archivo) -> str: ...

    # `como_descarga=True` pide la URL como adjunto (Content-Disposition: attachment),
    # no para ver en linea. Un PDF con JavaScript embebido servido en linea se ejecuta
    # en el origen del navegador: por eso la descarga de un documento es siempre
    # una descarga, nunca una vista.
    async def url_firmada(
        self, bucket: str, ruta: str, duracion_s: int, *, como_descarga: bool = True
    ) -> str: ...

    async def eliminar(self, bucket: str, ruta: str) -> None: ...
```

Implementaciones:

- **Supabase Storage** (v1): bucket privado, RLS sobre `storage.objects`, clave del objeto
  `{organizacion_id}/{usuario_id}/{documento_id}.pdf`. La URL firmada de descarga se pide
  **con la opcion de descarga** (`download=True`): sin ella, Supabase sirve el objeto en
  linea.
- **S3** o **SFTP** (futuro, si el cliente tiene los suyos): otro adaptador. Los casos de uso
  no cambian.

**El archivo no pasa por el backend.** `[DECIDIDO]` La subida va **directo del navegador al
almacenamiento**. Motivo: el cuerpo de una funcion de Vercel esta limitado a 4.5 MB y un PDF
de 100 paginas pesa entre 5 y 30 MB. Ademas, el archivo nunca queda en memoria de la
funcion.

```
POST /documentos
  -> valida tamano y tipo MIME, crea el documento y el trabajo
  -> devuelve { documento_id, trabajo_id, url_subida_firmada }

Navegador
  -> PUT del PDF a esa URL, directo al almacenamiento
  -> POST /documentos/{id}/archivo  -> el backend guarda la ruta
```

**Reglas de seguridad del almacenamiento:**

- El bucket es **privado**. Nunca publico. Sin URL publica.
- **La URL firmada se emite en el backend**, no en el cliente, y solo si el permiso existe.
  Duracion maxima de **1 hora**.
- **El bucket impone los limites**: `file_size_limit` y `allowed_mime_types`. Las URLs
  firmadas de Supabase **no pueden llevar tamano ni tipo**, asi que el limite del bucket es
  la segunda linea de defensa. La primera es la validacion del backend antes de firmar.
- **La clave del objeto codifica el ambito** (`organizacion_id/usuario_id/documento_id.pdf`),
  para que la politica de RLS se resuelva por prefijo.
- **Borrar el documento borra el archivo.** Un soft delete en la base sin borrar el objeto
  deja un PDF vivo que la interfaz ya no muestra. Eso es una fuga, no un detalle.
- **Nunca se guarda un archivo en base64 dentro de la base de datos.** El binario vive en el
  almacenamiento; en la base solo la ruta, el hash, el tamano y el tipo.

> Una URL firmada funciona para cualquiera que la tenga, hasta que expira. De ahi la vida
> corta, y de ahi que se emita desde el unico lugar que sabe si el permiso existe.

---

## 10. ETL and LLM pipeline

### 10.1 Pipeline rules

1. **En la v1 el pipeline corre en el navegador del usuario.** El documento no sale de su
   equipo. La API solo recibe resultados ya calculados y validados.
2. **La cola de analisis es del lado del cliente.** El servidor lleva el estado
   (`trabajos`), no la ejecucion. No hay cola en el servidor en la v1.
3. **El pipeline es idempotente.** Reprocesar un documento ya completado no duplica filas.
4. **El texto se valida antes de persistir.** La salida del LLM se valida contra el esquema
   de la plantilla; un JSON invalido nunca llega a la base.
5. **El documento sin capa de texto se marca como error explicito**, no como analisis vacio
   con estado `completado`.
6. **La fase Reduce recibe los resumenes parciales**, nunca el documento completo, y es
   **jerarquica** cuando los resumenes no caben en la ventana de contexto.
7. **El hash identifica el contenido.** La misma carga no se procesa dos veces.
8. **El tamano de bloque se deriva de la ventana de contexto del modelo**, no se fija a
   mano. Ver seccion 10.2.
9. **Un trabajo abandonado se detecta y se libera.** Latido por reporte de progreso y tarea
   de mantenimiento que marca los trabajos sin latido como `interrumpido`.

### 10.2 Chunking (pure domain rule)

El chunking no depende de nada externo: es una funcion pura del texto y de la
configuracion. Vive en el dominio, **se comparte con el frontend**, y se prueba sin base de
datos ni red.

```python
# domain/services/chunking.py
def dividir_en_bloques(
    paginas: Sequence[str],
    tamano_paginas: int,
    overlap_paginas: int,
) -> list[Bloque]:
    """Divide el texto por paginas en bloques de N paginas con solapamiento.

    Invariante: los bloques cubren todas las paginas; el unico solapamiento es el
    configurado.
    """
    if tamano_paginas < 1:
        raise ValueError("tamano_paginas debe ser >= 1")
    if overlap_paginas >= tamano_paginas:
        raise ValueError("overlap_paginas debe ser menor que tamano_paginas")

    bloques: list[Bloque] = []
    paso = tamano_paginas - overlap_paginas
    indice = 0
    inicio = 0
    while inicio < len(paginas):
        fin = min(inicio + tamano_paginas, len(paginas))
        bloques.append(
            Bloque(
                indice=indice,
                pagina_inicio=inicio + 1,
                pagina_fin=fin,
                texto="\n\n".join(paginas[inicio:fin]),
            )
        )
        indice += 1
        inicio += paso
    return bloques
```

**The number of chunks depends on overlap, not just chunk size.** With
`tamano_paginas = 3` and `overlap_paginas = 1`, the step is 2, and a 100-page document
produces `ceil((100 - 1) / 2) = 50` chunks. Not 34: that number comes from dividing 100 by
3 and ignoring overlapping windows.

```python
def contar_bloques(total_paginas: int, tamano_paginas: int, overlap_paginas: int) -> int:
    paso = tamano_paginas - overlap_paginas
    return max(1, ceil((total_paginas - overlap_paginas) / paso))
```

**Overlap is not free.** With 50 chunks, the system processes `50 * 3 = 150` pages for a
100-page document: 50% more work. That is the cost of preventing data at a chunk boundary
from being lost. The default overlap is one page, the minimum that still serves this purpose.

#### 10.2.2 A token limit, not only a page limit

`[DECIDED]` **Page count is an estimate; the actual limit is tokens.**

Page counts are unreliable for real documents: a page with a dense table or financial
appendix may contain 2,000 to 3,000 tokens, while a page of running text may contain 400.
With `tokens_por_pagina = 700` and three pages per chunk, a chunk may contain 9,000 tokens
in a 4,096-token context window. The symptom is not "the chunk is large"; the model
**returns garbage** or silently truncates its response.

Therefore, after splitting by page, **each chunk is further split by length**:

```python
# domain/services/chunking.py
CARACTERES_POR_TOKEN = 3.5   # Spanish: approximately 3.5 characters per token

def tokens_estimados(texto: str) -> int:
    return int(len(texto) / CARACTERES_POR_TOKEN)

def subdividir_por_tokens(
    bloque: Bloque,
    maximo_tokens: int,
) -> list[Bloque]:
    """Split an oversized chunk without splitting a page in half."""
    if tokens_estimados(bloque.texto) <= maximo_tokens:
        return [bloque]
    partes: list[Bloque] = []
    for pagina in bloque.paginas:          # the chunk retains its individual pages
        partes.append(Bloque(indice=0, pagina_inicio=..., pagina_fin=..., texto=pagina))
    return partes
```

Subdivision **never splits a page in half**: a split table is unreadable. If a single page
exceeds the maximum, process it on its own and flag it for review: the document has an
oversized page; the chunker is not at fault.

The configured `tokens_por_pagina` is **an estimate for initial chunking**, not a guarantee.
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
def calcular_paginas_por_bloque(
    ventana_contexto: int,
    tokens_reservados: int,
    tokens_por_pagina: int,
) -> int:
    """Derive chunk size from the model's context window.

    With a 4,096-token window, 1,200 reserved tokens, and 700 tokens per page: 4 pages.
    With 900 tokens per page: 3 pages.

    The result is an initial estimate. Check the actual limit per chunk using estimated
    tokens (section 10.2.2).

    **This function does not receive `overlap_paginas`, intentionally.** Overlap does not
    change how many pages fit in the context window; it changes **how far to advance** between
    chunks. Size comes from tokens (`utiles // tokens_por_pagina`), the step comes from
    overlap (`tamano - overlap`), and the chunk count comes from both (`contar_bloques`).
    These are three separate questions, so they use three separate functions.
    """
    utiles = ventana_contexto - tokens_reservados
    if utiles <= 0:
        raise VentanaDeContextoInsuficienteError(
            f"The {ventana_contexto}-token context window cannot fit the prompt and output"
        )
    return max(1, utiles // tokens_por_pagina)
```

Estimate `tokens_por_pagina` (approximately 600 to 900) and **calibrate it with real
documents**. It is not a library constant; it is an engine-configuration parameter, so it
belongs in the database, not in code.

**The value changes with the engine.** The value 3 is not hard-coded; it is derived from the
active model's context window.

| Motor | Ventana | Paginas por bloque | Reduce jerarquico |
|---|---|---|---|
| Modelos de navegador (WebLLM) | 4.096 | 3 | Necesario (~50 resumenes en 100 paginas) |
| Modelo pequeno en servidor | 8.192 | 8 | Necesario |
| Proveedor hospedado de ventana grande | 200.000 | ~200 | Innecesario: cabe en una pasada |

Cuando el motor cambia, el valor derivado cambia solo. Por eso el motor es configurable por
usuario y por organizacion, y por eso un bloque de 3 paginas no es un supuesto codificado:
es el resultado de una formula con la ventana del modelo que se este usando.

**El Reduce jerarquico.** Con 3 paginas por bloque, 100 paginas producen ~50 resumenes
parciales. A ~200 tokens cada uno son ~10.000 tokens: no caben en 4K. El Reduce agrupa los
resumenes en lotes que quepan, reduce cada lote, y reduce los resultados intermedios.

```python
# domain/services/reduccion.py
def reducir_jerarquico(
    resumenes: Sequence[str],
    ventana_contexto: int,
    tokens_por_resumen: int,
    maximo_por_lote: int,
) -> list[str]:
    """Agrupa los resumenes en lotes que quepan y devuelve resumenes por lote."""
    return [
        resumenes[i : i + maximo_por_lote]
        for i in range(0, len(resumenes), maximo_por_lote)
    ]
```

Para documentos de hasta ~200 paginas cabe en dos niveles de reduccion.

### 10.3 Structured LLM output

#### The port, and why there is more than one implementation

El motor LLM es un **puerto**. Hoy tiene una implementacion local (WebLLM en el navegador).
In the future, the port could have an adapter for a hosted provider if the customer has a
contract with one.

Reglas para anadir una implementacion hospedada:

1. **Requiere un ADR propio** que registre: que proveedor, que datos salen, que regiones,
   que contrato lo respalda y quien lo aprobo.
2. **No es un default.** El sistema arranca con la implementacion local.
3. **No se mezcla**: una peticion no va a un proveedor hospedado y otra a uno local sin que
   el usuario lo sepa. El modo se elige y se muestra.
4. El **texto que sale** sigue siendo el del documento. Por eso la decision exige que el
   contrato del cliente lo cubra de forma explicita, no que "este disponible".

La razon por la que esto es barato: el motor LLM es un puerto, no una llamada embebida. Se
escribe un adaptador mas y los casos de uso, el dominio y la interfaz no cambian.

> **La regla de privacidad y la regla de intercambiabilidad no se contradicen.** Una dice
> que el default es local. La otra dice que el default se puede cambiar, con registro. Lo
> que no se permite es cambiarlo sin que quede escrito.

#### Browser adapter (primary path, v1)

El motor corre en el Web Worker del navegador. El adaptador de navegador no es un
adaptador de salida del backend: vive en el frontend. El backend **no** implementa el port
de LLM en la v1; solo lo recibe y lo valida.

```typescript
// frontend/src/workers/llm.worker.ts
import { WebWorkerMLCEngine, type MLCEngineConfig } from '@mlc-ai/web-llm'

export async function analizarBloque(
  engine: WebWorkerMLCEngine,
  prompt: string,
  esquema: object,
  temperatura: number,
  intentos = 2,
): Promise<object> {
  let ultimoError: Error | null = null

  for (let intento = 0; intento <= intentos; intento++) {
    const respuesta = await engine.chat.completions.create({
      messages: [{ role: 'user', content: prompt }],
      temperature: temperatura,
      // Generacion restringida por gramatica: reduce mucho los JSON invalidos,
      // pero NO sustituye la validacion del backend.
      // OJO: `schema` es un STRING JSON, no un objeto. WebLLM lo serializa.
      response_format: {
        type: 'json_object',
        schema: JSON.stringify(esquema),
      },
    })

    try {
      const contenido = respuesta.choices[0]?.message?.content ?? '{}'
      return JSON.parse(contenido)
    } catch (error) {
      ultimoError = error as Error
      prompt = prompt + '\n\nLa respuesta anterior no era JSON valido: ' + String(error)
    }
  }

  throw new Error('La salida del modelo no cumple el esquema: ' + String(ultimoError))
}
```

La validacion definitiva ocurre en el backend, contra el esquema de la plantilla. El
cliente **no es una frontera de confianza**.

**Que construcciones de JSON Schema admite el motor.** La generacion restringida usa
XGrammar, que soporta un **subconjunto acotado** de JSON Schema. La plantilla de
extraccion tiene que declarar solo lo que el motor entiende:

| Se admite | Se evita |
|---|---|
| `type`, `properties`, `required`, `items`, `enum` | `oneOf`, `anyOf`, `allOf`, `not` |
| `additionalProperties: false` | `patternProperties`, `dependentSchemas` |
| `type: ["string", "null"]` para opcionales | `if` / `then` / `else` |

La plantilla **valida en el servidor** que su esquema cae dentro del subconjunto antes de
aceptarla. Una plantilla con `oneOf` no es un error de ejecucion: es una plantilla que no
se puede usar con generacion restringida, y el backend lo dice al guardarla, no cuando el
modelo ya fallo.

**El `schema` se serializa, no se pasa como objeto.** WebLLM espera `schema` como un
**string** JSON (`JSON.stringify(esquema)`). Pasarlo como objeto no falla con un error
claro: produce una generacion sin restringir, y el sintoma es un JSON invalido en la
salida, muy lejos de la causa.

#### Server adapter (v2)

```python
# adapters/llm/ollama.py
class MotorLLMOllama:
    """Adaptador de salida. Su unico trabajo: hablar con el motor local y devolver JSON.

    La regla de privacidad vive aqui: este adaptador no tiene ningun destino por defecto
    que sea una API de terceros.
    """

    def __init__(self, base_url: str, modelo: str, cliente: httpx.AsyncClient) -> None:
        self._base_url = base_url
        self._modelo = modelo
        self._cliente = cliente

    async def extraer(
        self, prompt: str, esquema: type[BaseModel], temperatura: float
    ) -> BaseModel:
        ultimo_error: Exception | None = None
        for intento in range(3):
            respuesta = await self._cliente.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._modelo,
                    "messages": [{"role": "user", "content": prompt}],
                    "format": esquema.model_json_schema(),  # structured output
                    "options": {"temperature": temperatura},
                },
                timeout=300,
            )
            respuesta.raise_for_status()
            try:
                return esquema.model_validate_json(respuesta.json()["message"]["content"])
            except ValidationError as exc:
                # Reintento con el error de validacion en el prompt.
                ultimo_error = exc
                prompt = prompt + "\n\nLa respuesta anterior no cumple el esquema: " + str(exc)
        raise RespuestaInvalidaError(str(ultimo_error))
```

El **caso de uso** no sabe a donde va la llamada. La politica de privacidad se verifica en el
adaptador.

### 10.4 Job tracking: progress, duration, and activity

Un analisis es largo. El usuario tiene que saber **cuanto falta, cuanto lleva y que ha
pasado**, sin recargar la pagina y sin bloquear la aplicacion.

**Un modelo unico para los dos modos.** El seguimiento no vive "en el navegador" o "en el
servidor": vive en la tabla `trabajos`, y los dos modos escriben en ella con el mismo
contrato. La UI consume un solo endpoint y el modelo de datos no cambia cuando cambia el
modo.

**Reglas:**

- `progreso` es un entero de 0 a 100 y **nunca disminuye**. Escriba quien lo escriba.
- `progreso` se calcula por **fraccion de trabajo conocido**, no por tiempo transcurrido:
  con 50 bloques, cada bloque vale ~1.7 puntos. Proyectar por tiempo miente cuando un
  bloque es mas lento que los demas.
- `paso_actual` es texto para humanos ("analizando bloque 7 de 34"), no un estado de
  maquina: es lo ultimo que el usuario quiere leer.
- `duracion_ms` lo calcula el **servidor** a partir de `iniciado_en` y `finalizado_en`. El
  reloj del cliente no es confiable para eso.
- El navegador reporta el progreso **por el endpoint**, no escribiendo en la base. La base
  no acepta progreso de un cliente que no sea el dueno del trabajo.

```python
# application/use_cases/reportar_progreso.py
async def ejecutar(self, cmd: ReportarProgreso, ctx: AuditContext) -> Trabajo:
    ctx.permisos.exige("documentos.analizar")

    trabajo = await self.trabajos.obtener_por_id(cmd.trabajo_id)
    if trabajo is None:
        raise NoEncontradoError("Trabajo no encontrado")
    if trabajo.usuario_id != ctx.usuario_id:
        raise ProhibidoError("No puede reportar el progreso de otro trabajo")

    # Monotonia: el progreso no retrocede.
    if cmd.progreso <= trabajo.progreso:
        return trabajo

    await self.trabajos.actualizar_progreso(
        trabajo.id, progreso=cmd.progreso, paso_actual=cmd.paso_actual
    )
    if cmd.actividad is not None:
        await self.trabajos.registrar_actividad(trabajo.id, cmd.actividad)
    return trabajo
```

**Cola asincrona: vive en el cliente.** `[DECIDIDO]` Como el LLM se ejecuta en el navegador
(ADR-06), **no hay cola en el servidor** en la v1. La asincronia la aportan dos cosas:

1. **El Web Worker**, que ejecuta la extraccion y el LLM sin bloquear la interfaz. La app
   sigue respondiendo mientras se analiza un documento: es exactamente el requisito de que
   la aplicacion no se afecte.
2. **Una cola del lado del cliente**: si el usuario selecciona varios documentos, se
   encolan y se procesan uno a uno, en orden. Cada uno tiene su `Trabajo`.

El servidor no ejecuta el analisis, pero **si es la autoridad sobre el estado**: registra el
trabajo, recibe el progreso y lo persiste. El cliente reporta; el servidor decide.

```
Cliente (navegador)                      Servidor
---------------------                     --------
Usuario selecciona 5 PDFs
 -> crea 5 Trabajos  ------------------>  POST /trabajos  (en_cola)
 -> Web Worker procesa el primero
    -> reporta progreso  --------------->  POST /trabajos/{id}/progreso
    -> al terminar, envia resultados -->  POST /documentos (registro atomico)
 -> siguiente documento...
```

**El estado vive en el servidor, la ejecucion vive en el cliente.** Por eso el contrato de
`trabajo` es el mismo que usaria un worker: si manana se decide anadir un modo hospedado,
el worker consume el mismo contrato y la UI no cambia.

**Trabajo abandonado.** Si el usuario cierra la pestana a mitad del analisis, el trabajo se
queda en `en_proceso` para siempre. Se resuelve con dos mecanismos:

- El cliente envia un **latido** con cada reporte de progreso. Un trabajo sin latido por mas
  de N minutos se considera abandonado.
- Una tarea de mantenimiento (un `cron` de Vercel) marca los trabajos sin latido como
  `interrumpido`, liberando el documento para poder reintentarse.

Sin esto, un analisis abandonado deja el documento en un limbo que el usuario ve como "en
proceso" para siempre.

**Cola en el servidor: para el futuro, no para la v1.** `[PROPUESTO]` Si se anade un modo
hospedado, la cola entra como `pgmq` dentro de Postgres: el mensaje lleva `trabajo_id` y
`documento_id`, y el worker consume desde alli. Se deja documentada porque el diseno del
trabajo ya la contempla, pero **la v1 no la necesita y no debe construirla**.

**Actualizacion en la UI.** Polling al endpoint de trabajo. Es suficiente para este volumen
y no obliga a mantener conexiones abiertas, lo que es una restriccion real en plataformas de
funciones. Si mas adelante hace falta, el mismo endpoint sirve para SSE.

### 10.5 The JSON artifact and output DTO

El resultado del analisis es **un JSON con los resumenes de todos los bloques y el resumen
ejecutivo**. Ese JSON es lo que se guarda y lo que se consulta.

```json
{
  "documento_id": "...",
  "plantilla": { "id": "...", "version": 1 },
  "total_bloques": 50,
  "resumenes": [
    { "indice": 0, "paginas": "1-3", "resumen": "...", "datos": { } }
  ],
  "resumen_ejecutivo": "...",
  "riesgos": [
    {
      "clave": "r-3f9a2c",
      "titulo": "Manejo de credenciales sin cifrar",
      "descripcion": "Las credenciales aparecen en texto plano en la seccion 4.2.",
      "datos": { "categoria": "Seguridad", "severidad": "Alta" },
      "evidencia": { "paginas": [12, 13], "cita": "El sistema almacena las claves en texto plano." },
      "confianza": "alta"
    }
  ]
}
```

**Como se guarda.** `analisis_documentos.resumenes` (JSONB) guarda el arreglo completo;
`resumen_ejecutivo` y `riesgos` se separan porque se consultan y filtran distinto. Los
bloques tambien se guardan en su propia tabla, que es la fuente para el detalle.

**Como se entrega.** El JSON **no** sale crudo de la API. Un DTO de salida lo mapea:

```python
class ResumenBloqueResource(BaseModel):
    indice: int
    paginas: str
    resumen: str

class EvidenciaResource(BaseModel):
    """Donde esta el riesgo en el documento. Sin esto no es verificable."""
    paginas: list[int]
    cita: str | None = None

class RiesgoResource(BaseModel):
    """Un riesgo. El envoltorio es fijo; `datos` lo define la plantilla."""
    clave: str
    titulo: str
    descripcion: str
    datos: dict
    evidencia: EvidenciaResource
    confianza: Literal["alta", "media", "baja"]

class AnalisisResource(BaseModel):
    """Lo que el cliente ve del analisis. La frontera de seguridad."""
    documento_id: UUID
    total_bloques: int
    resumen_ejecutivo: str | None
    riesgos: list[RiesgoResource]
    resumenes: list[ResumenBloqueResource]
    plantilla_version: int | None
```

**El contrato del resultado.** El `jsonb` de `riesgos` tiene una forma **fija**:
`clave`, `titulo`, `descripcion`, `evidencia` y `confianza` son **nuestros**;
`datos` es **de la plantilla** y ahi viven los campos de riesgo que defina el cliente.

Esa division es lo que permite que PP-13 se cierre de cualquier forma sin romper lo ya
construido, y lo que deja preparada la fase de gestion: la `clave` es estable dentro de
un analisis y la `evidencia` permite verificar el riesgo en la pagina del documento.

El contrato completo, con el porque de cada campo y las reglas de validacion, esta en
[`docs/ANALYSIS-RESULT-CONTRACT.md`](docs/ANALYSIS-RESULT-CONTRACT.md).

Reglas:

- El DTO decide que sale. Agregar un campo a la entidad **no** lo agrega al DTO.
- El DTO no contiene logica de negocio ni acceso a datos.
- El `JSONB` de la base es un detalle de persistencia. El DTO es el contrato publico: si el
  JSON cambia de forma, el DTO absorbe el cambio y el frontend no se entera.
- El backend valida el envoltorio **ademas** del contenido: `clave` unica, paginas de
  `evidencia` dentro del documento y cubiertas por algun bloque, `confianza` de un valor
  permitido. El cliente no es una frontera de confianza.

**El `indice` de bloque y el rango de paginas no son decoracion.** Cuando el sistema guarde
registros para responder preguntas (RAG), los resumenes por bloque son los fragmentos que
se indexan, y esas dos claves son lo que permite reconstruir de donde sale cada respuesta.
Guardarlos bien hoy es la mitad del trabajo del RAG de manana.

### 10.6 Retries and timeouts

- El numero de reintentos esta acotado (por defecto 2). Un reintento infinito en un worker
  es una bomba de trabajo.
- Cada llamada al LLM tiene timeout explicito. Sin timeout, un motor colgado deja el
  worker bloqueado para siempre.
- El backoff es exponencial con un tope.

---

## 11. Frontend conventions (Vue 3.5)

### 11.1 Structure

```
frontend/src/
  api/         cliente HTTP tipado + interceptores
  stores/      Pinia: sesion, motor, documentos
  views/       paginas (rutas)
  components/  componentes presentacionales
  workers/     Web Worker para ETL/LLM en navegador (modo navegador_local)
```

### 11.2 Rules

- **`<script setup>` con Composition API** en todos los componentes. Sin Options API.
- **TypeScript estricto.** Los tipos de la API se generan desde el OpenAPI del backend; no
  se escriben a mano.
- **El cliente HTTP centraliza el token.** Un solo interceptor anade el bearer y maneja 401
  con redireccion a login. Nunca se escribe el header de autorizacion a mano en un fetch.
- **El estado global vive en Pinia** (sesion, configuracion del motor, listado de
  documentos). El estado local de un componente vive en el componente.
- **Los componentes no llaman a la API directamente** si hay una tienda que lo hace. El
  componente pide a la tienda; la tienda llama a la API.
- **Nada de `any`.** Si el tipo no existe, se define o se genera.
- **Las marcas de tiempo se parsean en el limite.** La API entrega ISO-8601; el frontend no
  adivina el formato.

### 11.3 Typed HTTP client

```typescript
// api/cliente.ts
// La version instalada de `openapi-fetch` (0.17) usa `baseUrl` (no `baseURL`)
// y no admite middleware en `createClient`: el interceptor se registra con
// `use`. Ademas, el `fetch` se captura al crear el cliente, asi que se
// resuelve en cada llamada para que las pruebas lo puedan interceptar.
const cliente = createClient<paths>({
  baseUrl: import.meta.env.VITE_API_BASE_URL,
  fetch: (peticion) => globalThis.fetch(peticion),
})

cliente.use({
  async onRequest({ request }) {
    const token = await tokenDeSupabase()
    if (token !== null) {
      request.headers.set('Authorization', `Bearer ${token}`)
    }
  },
  async onResponse({ response }) {
    if (response.status === 401) {
      // limpiar sesion y redirigir a login, una sola vez
    }
  },
})
```

### 11.4 Browser mode

`[DECIDIDO]` Es el **unico** camino de la v1. No hay modo hospedado (ADR-19).

- El ETL y el LLM corren en un **Web Worker**, para no bloquear la interfaz. Varios
  documentos se encolan en el cliente y se procesan uno a uno.
- El modelo se guarda en Cache API / IndexedDB con `navigator.storage.persist()`, previa
  aceptacion explicita en un modal. **No se usan cookies**: soportan 4 KB.
- La capacidad del equipo se detecta al entrar (`navigator.gpu`, memoria disponible) y se
  muestra **antes** de que el usuario elija un archivo. Si no hay WebGPU, el mensaje es
  explicito y sugiere Chrome o Edge: **nunca** un fallo posterior.
- **La descarga de 1.5 a 3 GB es el punto de friccion real del producto.** El usuario es
  personal administrativo: tiene que entender que esta descargando un modelo, cuanto
  lleva, y que se queda guardado en su equipo para las siguientes veces. La interfaz
  muestra el progreso de la descarga, explica que es una sola vez, y confirma la
  persistencia. Un `alert` generico no sirve.
- El progreso se muestra por bloque ("bloque 7 de 34"), porque el tiempo de espera es real
  y largo. Sin progreso visible, el usuario abandona.
- La funcion de chunking se **comparte con el backend** (mismo archivo, mismo algoritmo): si
  divergen, los rangos de pagina persistidos no coinciden con los calculados.
- El backend solo recibe los resultados ya extraidos y los persiste validando el esquema.
- **El cliente reporta el progreso, el servidor decide.** El cliente nunca escribe
  directamente en la base.

### 11.5 Deployment

`[DECIDIDO]` Despliegue en niveles. Ver `docs/ARCHITECTURE.md` seccion 9 para el detalle.

| Nivel | Componente | Plataforma v1 |
|---|---|---|
| 1 | Frontend Vue estatico | Vercel (o cualquier CDN) |
| 2 | API FastAPI stateless | Vercel Functions (runtime de Python) |
| 3 | Datos e identidad | Supabase (Postgres + Auth + RLS + PostgREST) |
| 4 | Worker ETL con LLM | Docker en Cloud Run / Fly.io / servidor propio (v2) |

**Reglas que se derivan de la plataforma:**

- **El backend es stateless y HTTP adentro y HTTP afuera.** No usa conexion TCP a Postgres
  en el camino de ejecucion. Eso es lo que lo hace portable a Cloudflare Workers.
- **El limite de 4.5 MB del cuerpo de peticion es una restriccion de diseno, no un
  escollo.** El resultado del analisis cabe; el PDF no. Si alguna vez hay que subir el
  PDF, es porque se activo el modo servidor, y ese endpoint no va por Vercel Functions.
- **La funcion tiene 300 s por defecto.** La API solo recibe resultados: cabe de sobra.
- **Vercel no ejecuta Docker en produccion.** El `Dockerfile` es para el entorno local
  reproducible y para el worker de la v2.
- El `vercel.json` fija el `maxDuration` por ruta. Se fija explicitamente, para que un
  cambio de comportamiento no dependa del default.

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

**La version de Python NO se declara en el `vercel.json`.** Vercel la lee del
`requires-python` del `pyproject.toml` o de un `.python-version` en la raiz. La propiedad
`runtime` de `functions` es para runtimes **no soportados** de forma nativa (como
`vercel-php`); usarla para Python se ignora o rompe el despliegue. Lo mismo aplica a
`builds`/`routes`: `rewrites` es la forma actual.

> `excludeFiles` no es cosmetico. Las funciones de Python no se tree-shakean: Vercel
> empaqueta **todo** lo que alcanza en tiempo de build. Sin esto, los tests viajan al
> bundle de produccion.

---

## 12. Common hard-won lessons

Cada uno de estos se rompio, fue invisible, y costo tiempo de depuracion. estan aqui porque
vuelven.

### 12.1 Never auto-baseline migrations in development

Las herramientas de migracion tipo Flyway tienen una opcion de "baseline" para adoptar una
base de datos de produccion existente. En desarrollo **se salta silenciosamente la primera
migracion**.

Observado: la herramienta escribio una marca de baseline en la version 1 y nunca ejecuto la
migracion 1. La base conservo una tabla de 4 columnas mientras el codigo seleccionaba 13.
Todas las pruebas de seguridad pasaron, contra un esquema que no coincidia con el codigo.

- Desarrollo: las migraciones deben aplicar limpiamente a una base vacia, siempre.
- Nunca actives auto-baseline fuera de la adopcion en produccion.
- **Regla:** si tus pruebas pasan pero nunca ejecutaste la migracion contra una base vacia,
  tus pruebas no prueban nada.

### 12.2 Never edit an applied migration

Las herramientas de migracion calculan un checksum de sus archivos. Editar una migracion
aplicada hace fallar la validacion al arrancar, con un error que senala a la herramienta, no
a tu cambio.

- Las correcciones de esquema o datos van en una **migracion nueva**.
- Excepcion: una base de desarrollo desechable. Borrala y vuelve a ejecutar desde cero: es
  mas rapido y mas limpio que una correccion incremental que nadie va a leer.

### 12.3 Trailing commas before a closing parenthesis are syntax errors

Una definicion de columna con coma antes del `)` —sobrante de agregar campos— falla al
parsear. Se ve bien mientras se lee.

- **Regla:** ejecuta cada migracion contra una base vacia antes de confiar en ella.

### 12.4 `now()` cannot appear in a partial-index predicate

Los predicados de indice deben ser **IMMUTABLES**. Las funciones dependientes del tiempo
son STABLE, asi que se rechazan — y aunque se aceptaran, un indice cuyo predicado cambia con
el reloj esta semanticamente roto.

```sql
-- RECHAZADO: las funciones en el predicado deben ser IMMUTABLE
CREATE INDEX idx_locked ON usuarios (email)
    WHERE locked_until IS NOT NULL AND locked_until > NOW();

-- CORRECTO: indexa las filas; filtra por tiempo en la consulta
CREATE INDEX idx_locked ON usuarios (locked_until)
    WHERE locked_until IS NOT NULL;
```

### 12.5 SQLState classes are not error types

Una violacion de restriccion de integridad es una **clase**, no un codigo. `23502` es
not-null, `23503` es llave foranea, `23505` es unico, `23514` es check. Mapear toda la
clase a un solo mensaje convierte cada fallo de integridad en la misma mentira.

Observado: una violacion NOT NULL se reporto como "el correo ya existe", escondiendo el
error real detras de un mensaje plausible, y mandando la depuracion en direccion contraria.

- **Regla:** despacha por el codigo **exacto**, y deja que cualquier cosa desconocida caiga
  en un error de base de datos generico que preserve el original.

### 12.6 Rewrapping domain errors breaks HTTP mapping

Capturar un error de dominio y relanzarlo como error generico destruye su tipo. La mayoria
de los frameworks resuelven los manejadores por la clase del error **realmente lanzado** —
un 409 se degrada a 500.

- La capa de caso de uso no debe envolver errores: los errores de dominio ya son unchecked.

### 12.7 Concatenating text chunks does not insert spaces

En varios lenguajes, una cadena multilinea usada dentro de una concatenacion empieza
inmediatamente en su primer caracter. Una sentencia que termina en `RETURNING`
concatenada con una constante que empieza en `id` produce `RETURNINGid`.

- **Regla:** nunca dependas de espacios implicitos al componer SQL de fragmentos. Se
  explicito, y verifica la sentencia compuesta.

### 12.8 A passing test suite may not have compiled

Algunos comandos de build compilan solo las fuentes de produccion. Los fuentes de prueba
que fallan al compilar simplemente no se construyen — y el resultado de la corrida anterior
se reporta como si fuera actual.

Observado: un metodo de prueba duplicado. Todos los "compile" pasaron, porque ninguno
compilo las pruebas.

- **Regla:** antes de confiar en una suite en verde, confirma que realmente reconstruyo.
  Limpia y ejecuta. Si viste "nothing to compile", no ejecutaste las pruebas.

### 12.9 Row mapping must match column by column

Cuando un modelo gana un campo, todas las proyecciones, todos los `RETURNING` y todos los
mapeadores de fila deben cambiar. El desajuste aparece como un fallo en runtime lejos de la
edicion.

- **Rule:** keep column lists in a shared constant.

### 12.10 Timestamp serialization requires explicit configuration

La mayoria de las librerias serializan instantes como un numero decimal de epoca si no se
les dice otra cosa. `1791569826.341885000` es tecnicamente valido y practicamente incorrecto
para una API.

- **Regla:** configura ISO-8601 explicitamente y afirmalo en una prueba sobre el **cuerpo
  real** de la respuesta.

### 12.11 Do not claim a safeguard the code does not enforce

Documentar mitigaciones de seguridad que no estan implementadas es peor que no
documentarlas: genera confianza falsa. Se honesto en el codigo y en la documentacion sobre
que mitigaciones estan realmente activas.

---

## 13. Testing strategy

Las pruebas no son el ultimo paso. Son el contrato que dice que el backend se puede
conectar a un frontend sin sorpresas.

**Regla: un endpoint no esta terminado hasta que tiene una prueba que falla cuando el
endpoint esta mal.** Una prueba que no puede fallar no prueba nada.

Se organizan por superficie de ataque y etapa del ciclo de vida, no por clase. Quien integra
el frontend pregunta en este orden: ¿arranca?, ¿autentica?, ¿hace CRUD?, ¿aguanta carga?,
¿se rompe si alguien escribe mal?

**Donde vive cada prueba.** El backend y el frontend no usan la misma convencion, y no es
un descuido: lo que se prueba y la forma de probarlo son cosas distintas.

| Capa | Convencion | Ejemplo |
|---|---|---|
| Backend | Carpeta por tipo de prueba: `tests/unit/`, `tests/integration/`, `tests/contract/` | `backend/tests/unit/test_config.py` |
| Frontend | Archivo `*.spec.ts` **junto al componente** que prueba | `frontend/src/views/DocumentosView.spec.ts` |

En el frontend, la prueba vive con el componente porque el componente es la unidad que se
mueve: cuando cambia, la prueba se mueve con el. La convencion de carpeta del backend
responde a otra pregunta —¿esta prueba necesita una base de datos real?— y en el
frontend casi ninguna la necesita.

La consequencea practica: `npm run test` corre **todas** las pruebas del frontend, sin
filtros por tipo. Un filtro por carpeta solo tiene sentido cuando hay pruebas de un tipo
que no se pueden correr en cualquier maquina.

### 13.1 Layer 1 — Bootstrap

| Caso | Afirma |
|---|---|
| Endpoint de salud | 200 |
| Base de datos alcanzable | La salud informa "conectado" |
| Migraciones aplicadas | El historial lista todas las versiones, con exito |
| Arranque con base de datos vacia | Sin errores: detecta los defectos de migracion que nunca se ejecutan |

### 13.2 Layer 2 — Core resource lifecycle

Ciclo completo contra un servidor real. No mocks.

| Caso | Afirma |
|---|---|
| Crear valido | 202, el cuerpo refleja la entrada, persistido |
| Crear con hash duplicado | 409 — no 500 |
| Crear sin campo obligatorio | 422 / 400 |
| Crear con formato invalido | 400 |
| Leer existente | 200, datos exactos |
| Leer inexistente | 404 |
| Listar | 200, paginado con metadatos correctos |
| Listar vacio | 200, array vacio — no null |
| Actualizar existente | 200, campos cambiados |
| Actualizar inexistente | 404 |
| Borrar existente | 200, luego leer devuelve 404 |
| Borrar inexistente | 404 |
| Borrar dos veces | La segunda devuelve 404, no un error |
| Ciclo completo en secuencia | Crear -> leer -> actualizar -> borrar, estado correcto en cada paso |

**Afirma el cuerpo de la respuesta, no solo el status.** Un 201 con el payload equivocado
pasa una prueba de solo-status y rompe el frontend.

### 13.3 Layer 3 — Authentication

| Caso | Afirma |
|---|---|
| Credenciales validas | 200, token devuelto |
| Correo desconocido | 401 |
| Contrasena incorrecta | 401 |
| Cuenta inactiva | 401 |
| Cuenta bloqueada | 401 |
| Correo sin verificar | 401 si se exige verificacion |
| Login sin cuerpo | 400 |
| Login con campos vacios | 400 |
| Respuesta a credenciales invalidas | Mensaje **identico** para usuario desconocido y contrasena incorrecta |

### 13.4 Layer 4 — Session lifecycle

Los casos que de verdad rompen las integraciones de frontend.

| Caso | Afirma |
|---|---|
| Peticion autenticada con token valido | 200 |
| Peticion sin token | 401 en rutas protegidas |
| Peticion con token malformado | 401 — no 500 |
| Peticion con firma adulterada | 401 |
| **Dos logins, ambos tokens usados** | **Ambos funcionan: varios dispositivos es normal** |
| Logout, reuso del mismo token | **401 de inmediato, sin esperar la expiracion** |
| Revocar todas las sesiones | Todos los tokens previos dan 401 |
| Listar propias sesiones | Devuelve solo las de ese usuario |
| Revocar la sesion de otro usuario | 403 / 404 — **nunca** tiene exito |
| Token tras eliminar la cuenta | 401 |

Dos merecen enfasis:

- **El logout debe invalidar de inmediato.** Si el token sigue funcionando tras el logout,
  la revocacion no esta implementada y todo el diseno de sesion con estado es decoracion.
- **El acceso cruzado a sesiones de otro usuario debe rechazarse.** Devolver las sesiones
  de otro usuario es un error de autorizacion, no un detalle estetico.

### 13.5 Layer 5 — Injection

Contra un servidor real con base de datos real. Los repositorios mockeados no detectan
esto: **la vulnerabilidad esta en la consulta**.

| Ataque | Entrada | Afirma |
|---|---|---|
| SQLi en un campo de texto | `' OR '1'='1' --` | Se trata como dato literal; sin 500; se guarda como la cadena literal |
| SQLi en un correo | `' UNION SELECT ... --` | 400 o se guarda literal, nunca se ejecuta |
| SQLi para borrado masivo | `'; DROP TABLE usuarios; --` | La tabla sigue existiendo despues |
| Concurrent SQL injection burst | Same payload × 20 concurrent requests | No 500 responses |
| XSS almacenado | `<script>alert(1)</script>` en un nombre | Se guarda y se devuelve tal cual; **la API no lo ejecuta** |
| Unicode / emoji | Correos y nombres con ellos | Aceptados o 400 limpio — nunca 500 |
| Entrada sobredimensionada | Cadena de 10 MB | 400 / 413 — no un error de memoria |
| Null / tipo equivocado | `"nombre": null`, `"nombre": 123` | 400 |
| Campos desconocidos en el cuerpo | Claves JSON extra | El comportamiento es deliberado y esta documentado |

**La asercion de limpieza es obligatoria para los payloads destructivos.** "No 500" no
basta: hay que afirmar que la tabla sobrevivio.

### 13.6 Layer 6 — Abuse and concurrency

| Caso | Afirma |
|---|---|
| N usuarios creados simultaneamente | Todos tienen exito; sin 500; sin escrituras perdidas |
| Altas concurrentes con el mismo correo | Exactamente un 201; el resto 409 |
| 100 altas secuenciales | Sin agotamiento de conexiones, sin 500 |
| 100 actualizaciones sobre una fila | Estado final consistente |
| 100 borrados sobre una fila | El primero tiene exito; el resto 404 |
| CRUD mixto, muchos hilos | Sin 500 en ninguna parte |

### 13.7 Layer 7 — Serialization contract

El integrador de frontend se amarra a esto, asi que se prueba explicitamente.

| Campo | Afirma |
|---|---|
| Marcas de tiempo | Cadena ISO-8601 que cumple RFC 3339 — **no** un numero decimal |
| Las marcas de tiempo parsean en JS | `new Date(valor)` devuelve el anio correcto |
| Booleanos | `true` / `false` de JSON, no `0`/`1` ni `"true"` |
| Nulos | `null` explicito donde falta — ni claves ausentes ni `"null"` |
| IDs | Los numeros siguen siendo numeros; los IDs grandes no pierden precision |
| Envelope | La misma forma en exito y en error |
| Envelope de error | Contiene un identificador legible por maquina, no solo prosa |

> Un epoch decimal para `Instant` es el ejemplo clasico de un campo que pasa todas las
> pruebas de status y aun asi rompe el frontend: JavaScript espera milisegundos, la API
> envia segundos, y el cliente renderiza 1970 sin error en ninguna parte.
> **Afirma el formato en el cuerpo de la respuesta.**

### 13.8 Layer 8 — Domain and pipeline (unit tests)

Sin base de datos, sin red, sin LLM real.

| Caso | Afirma |
|---|---|
| Chunking con solapamiento | Los bloques cubren todas las paginas; el solapamiento es el configurado |
| Chunking con parametros invalidos | `tamano_paginas < 1` y `overlap >= tamano` lanzan error |
| Validacion de la salida del LLM | Un JSON que no cumple el esquema produce reintento y, agotado, error de dominio |
| Idempotencia | Reprocesar un documento completado no duplica filas |
| Documento sin capa de texto | Se marca como error explicito, no como analisis vacio |
| Calculo del hash | El mismo contenido produce el mismo hash; contenido distinto, otro hash |

### 13.9 How many tests

**Una por criterio de aceptacion, y una por camino de error. Ni una mas.**

Cada criterio de la HU (CA) tiene su prueba, y cada camino de error (SP) tiene la
suya. Eso es lo que permite marcar el criterio en PASS, y con eso se cumple: un
criterio sin prueba es una HU sin terminar.

Lo que **no** se agrega:

- Baterias de casos borde que ningun criterio nombra.
- Pruebas que repiten lo que otra ya cubre.
- Una prueba por cada combinacion de entradas de la misma capa.

Una HU con catorce criterios y diez caminos de error tiene, con esta regla, del
orden de veinticinco pruebas. **El numero importa**: la suite corre en cada cambio,
y una suite de doscientas pruebas es una suite que nadie espera. El costo de esa
suite no es el de escribirla: es el de mantenerla y el de esperarla.

Un caso borde entra cuando un criterio o un camino de error lo nombra. Si al
disenarlo aparece un caso que nadie nombro, ese caso no es una prueba: es una
pregunta para la HU.

---

## 14. Verification checklist

La version completa, con los gates de privacidad y de entrega, esta en
[`CHECKLIST.md`](CHECKLIST.md). Resumen:

**Esquema**
- [ ] Las migraciones aplican limpio contra una base **vacia**
- [ ] No hay auto-baseline fuera de adopcion en produccion
- [ ] Ninguna migracion aplicada fue editada
- [ ] RLS activo y verificado con un usuario real

**Seguridad**
- [ ] Contrasenas con argon2id/bcrypt (si el backend emite credenciales)
- [ ] Cada hash semilla **verificado** con la funcion de verificacion real
- [ ] Ningun cuerpo de respuesta contiene un hash de contrasena ni de token
- [ ] `service_role` no atiende peticiones de usuario final
- [ ] El tipo real del archivo se valida, no solo la extension

**Arquitectura**
- [ ] Ningun router llama a un repositorio directamente
- [ ] Ningun caso de uso construye schemas de HTTP
- [ ] `domain/` no importa nada de `adapters/` ni de frameworks
- [ ] Cada entidad paso el gate de decision: sin DTOs vacios, sin casos de uso passthrough
- [ ] Las listas de columnas son una constante compartida

**Errores**
- [ ] Cada error de dominio mapea a su status previsto
- [ ] Ningun error de dominio se captura y reenvuelve en un generico
- [ ] Las violaciones de integridad se despachan por el codigo SQLState exacto

**Correccion**
- [ ] Las marcas de tiempo se serializan en ISO-8601, afirmadas sobre el **cuerpo real**
- [ ] Un build limpio compila **las pruebas**, no solo las fuentes de produccion
- [ ] La suite se reejecuto desde limpio y se reconstruyo de verdad

**Privacidad**
- [ ] El PDF se archiva en almacenamiento privado y **solo** se elimina al borrar el
      documento. No se borra al terminar el pipeline (ADR-20)
- [ ] Ningun texto extraido aparece en logs, trazas ni metricas

---

## 15. How we work: stories guide, the checklist verifies

> Esta seccion se lee **antes** de escribir codigo. Es la que evita las dos equivocaciones
> mas comunes: implementar "el gate" sin saber que HU es, y cerrar una HU sin activar los
> items del checklist que le tocan.

### 15.1 The rule

**Las HU guian.** Son la unidad de trabajo. Cada una describe un comportamiento del
usuario, con su camino feliz, sus caminos de error y sus criterios de aceptacion. Se
implementa **una HU**, no "un gate".

**El checklist verifica.** Un gate **no se implementa**: es una condicion que el codigo
tiene o no tiene. Se marca `[x]` cuando el codigo que lo sustenta existe y esta
verificado, **con la evidencia al lado**.

> Un gate no es una tarea. Es una propiedad que el codigo tiene o no tiene.

### 15.2 The four-step cycle

```
1. Elegir la HU siguiente (por el grafo de dependencias de docs/HU/INDEX.md)
2. Implementar su comportamiento, con sus pruebas
3. Verificar los items del checklist que esa HU toca  ->  marcar [x] con la evidencia
4. La HU esta lista cuando sus criterios de aceptacion dan PASS
```

El paso 3 es el que conecta las dos cosas: **al cerrar una HU se activan sus items**. No
al reves.

**El criterio de "PR" de un item es concreto:** o hay una prueba que lo demuestra, o se
can point to the line of code or command that proves it, or it is **not complete**.
Un `[x]` sin evidencia es una promesa, y una promesa no cierra un gate.

### 15.3 Which user story affects which gate

El mapa esta en [`CHECKLIST.md`](CHECKLIST.md), seccion **"Gates por HU"**. Es el unico
lugar donde se ve, para todas las HU, que items se activan al cerrar cada una.

Antes de empezar una HU, mirar esa fila. Al terminar, marcar esos items.

### 15.4 Branch naming

La rama es la unidad de entrega, y la **HU** es lo que se entrega. Por eso lleva el
numero de la HU:

```
feat/hu-01-sesion
feat/hu-06-carga-documento
fix/hu-09-consulta-paginacion
```

| Que hace la rama | Nombre | Ejemplo |
|---|---|---|
| Cierra una HU | `feat/hu-<NN>-<que hace>` | `feat/hu-06-carga-documento` |
| Cierra una HU y arregla algo | `fix/hu-<NN>-<que hace>` | `fix/hu-09-consulta-paginacion` |
| Es un bloque que **no** es una HU | `feat/<bloque>-<que hace>` | `feat/migracion-esquema-rls` |
| Solo documentacion | `docs/<que documenta>` | `docs/contrato-resultado` |

El tercer caso existe porque hay trabajo que no cierra ninguna HU: la migracion, el
esqueleto y los contratos son **bloques**, y se nombran por lo que hacen.

> El numero de HU es lo que hace util la convencion: sin el, una rama dice que *area*
> toca, pero no que **cierra**.

### 15.5 One branch per user story, not per layer

El backend y el frontend de una HU van **en la misma rama**, en el mismo pull request.

La razon es el ciclo: una HU se cierra cuando sus criterios de aceptacion dan PASS y sus
items del checklist quedan marcados con la evidencia. Con ramas separadas, la HU queda
abierta dos pull requests y hay un estado intermedio en el que "la HU esta a medio hacer".

### 15.6 Before opening a pull request

- [ ] La rama esta actualizada con `main`
- [ ] La rama dice que HU cierra, y el PR lo repite en el titulo
- [ ] Los **criterios de aceptacion** de la HU tienen prueba
- [ ] Los **items del checklist** que esa HU toca estan marcados, con evidencia
- [ ] El PR explica el **por que**, no solo el **que**
- [ ] No hay secretos, ni `.env`, ni datos reales de cliente

La guia completa de commits y pull requests esta en
[`CONTRIBUTING.md`](CONTRIBUTING.md).

---

## 16. Readiness gate: is the backend ready for a frontend?

Ejecutar antes de declarar la API consumible. Cada item debe verificarse contra un
**servidor corriendo**, no un mock.

**Endpoints**
- [ ] El endpoint de salud responde
- [ ] Toda ruta esta documentada con metodo, ruta, forma de peticion y de respuesta
- [ ] Los status coinciden con la tabla de la seccion 1.10

**Contrato**
- [ ] Las marcas de tiempo son ISO-8601 y verificadas en un `Date` de JavaScript
- [ ] Las respuestas de error comparten una sola forma de envelope
- [ ] La paginacion devuelve metadatos, no un array desnudo
- [ ] Los DTO de salida no exponen ningun campo sensible (inspeccion del cuerpo real)

**Auth**
- [ ] El login devuelve un token usable de inmediato
- [ ] Las rutas protegidas rechazan tokens ausentes, malformados y adulterados
- [ ] El logout invalida el token de inmediato
- [ ] Dos logins simultaneos funcionan ambos

**Datos**
- [ ] El ciclo de vida CRUD pasa de punta a punta
- [ ] Las filas con soft delete quedan excluidas de las lecturas
- [ ] Los valores unicos duplicados devuelven 409

**Resiliencia**
- [ ] La suite de inyeccion pasa sin 500 y sin destruir datos
- [ ] La suite de concurrencia pasa
- [ ] Las cuentas bloqueadas, inactivas y eliminadas no pueden iniciar sesion

**Reproducibilidad**
- [ ] Las migraciones aplican limpio a una base vacia
- [ ] Los logins de los datos semilla estan verificados contra el verificador real

**Pipeline**
- [ ] La subida devuelve 202 y el documento queda encolado
- [ ] El estado del documento es consultable hasta que el pipeline termina
- [ ] Un documento invalido produce un error explicito, no un analisis vacio

**Regla de la puerta:** si un item falla, el backend no esta listo. Un frontend construido
sobre una API a medias absorbe cada hueco como si fuera su propio error.

---

## 17. Adding a new entity

1. **Escribe la migracion.** Incluye los campos de seguridad desde el dia uno
   (`creado_en`, `actualizado_en`, `eliminado_en`, `organizacion_id`).
2. **Ejecutala contra una base vacia.** Confirma.
3. **Entidad de dominio.** Inmutable, sin concerns de serializacion, en `domain/entities/`.
4. **Puertos.** En `domain/ports/`, solo los metodos que el caso de uso usa.
5. **Gate de decision.** Crea solo lo que las respuestas exigen.
6. **Implementacion del puerto.** En `adapters/supabase/`, con la constante de columnas
   compartida.
7. **Caso de uso.** En `application/use_cases/`. La transaccion vive aqui.
8. **Adaptador de entrada.** En `adapters/http/routers/`. Solo orquestacion.
9. **Schemas de entrada y salida.** En `adapters/http/schemas/`. La Resource decide que
   sale.
10. **Registra el router** en `main.py`, una sola vez.
11. **Conecta las dependencias** en `adapters/http/deps.py`.
12. **Escribe las pruebas** del caso de uso: ciclo de vida CRUD como minimo.
13. **Si la entidad exige una accion controlada**, agrega el permiso a la matriz en datos
    (`permisos` + `rol_permisos`) y comprueba el permiso en el caso de uso. No lo
    compruebes solo en el router, y no lo codifiques como un `if rol == "admin"`.
14. **Pasa el checklist y el gate de readiness.**

---

## 18. References

| Documento | Que contiene |
|---|---|
| [`docs/PRODUCT-CONTEXT.md`](docs/PRODUCT-CONTEXT.md) | Producto: que hace, para quien, con que restricciones |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Stack, estructura, modelo de datos, ADR |
| [`docs/PENDING-DECISIONS.md`](docs/PENDING-DECISIONS.md) | Preguntas abiertas con supuestos |
| [`CHECKLIST.md`](CHECKLIST.md) | Gates de verificacion completos |
| [`AGENTS.md`](AGENTS.md) | Reglas del repositorio |
| `docs/legacy/SKILL.ORIGINAL.md` | Version original de este skill (en capas, multi-lenguaje) |
