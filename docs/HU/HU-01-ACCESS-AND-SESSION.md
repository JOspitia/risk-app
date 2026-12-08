# HU-01 — Access and session

## Header

- **HU ID:** `HU-01`
- **Date:** 2026-11-27
- **Status:** Complete; all acceptance criteria verified on 2026-12-02
- **Covers:** RF-01 (authenticate the user and resolve their organization, role, and scope)
- **Related ADRs:** ADR-05 (Supabase Auth issues, the backend validates), ADR-02 (hexagonal)
- **Blocks:** all other stories
- **Blocked by:** nothing. This is the first one.

---

## 1. Title and description

**Title:** HU-01 — Access and session

**Description:** Allow a person to identify themselves in the application and let the system
know, on every request, **who they are, what role they have, and which organization they belong to**. The
user signs in with their email and password, the application saves their session, and from
that point onward all their requests are identified.

This story is **read-only with respect to identity**: it does not create users or change roles.
User creation is HU-03, and the permissions granted by the role are HU-02.

The identity provider is **Supabase Auth**, which issues the token. The backend does not issue
tokens: it validates the one it receives and resolves the profile. The frontend uses the Supabase SDK for
login.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Sign in with email and password |
| 2 | Persist the session across reloads |
| 3 | Retrieve the authenticated user's profile (name, role, organization) |
| 4 | Sign out |
| 5 | Validate the token on every request, with actual expiration |
| 6 | Behavior when the token is missing, invalid, expired, or tampered with |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | Create, edit, or deactivate users | HU-03 |
| 2 | Change roles or assign permissions | HU-02, HU-03 |
| 3 | Check permissions on documents | HU-02 |
| 4 | Password hashing: handled by Supabase Auth | Outside the project |
| 5 | Custom sessions table: managed by Supabase Auth | Outside the project |
| 6 | Password recovery ("I forgot my password") | Supabase Auth flow |
| 7 | Email verification or second factor | Supabase Auth flow |
| 8 | Corporate SSO (SAML, OIDC) | `[PENDING]` If the customer requests it |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

Nothing. This is the first one to build.

### This HU BLOCKS

- HU-02 (roles and permissions), because permission is checked in the use case and it needs to
  know who the user is.
- HU-03 (user administration).
- HU-04 through HU-10, as a group: all authenticated requests depend on this.

### Infrastructure requirements

| Requirement | Details |
|---|---|
| Supabase project | With Auth enabled |
| RLS policy on `profiles` | The backend reads the profile with the user's JWT |
| `profiles` table | Must exist and have at least one row per user |
| `SUPABASE_JWT_SECRET` | To verify the token signature. **Only for projects with symmetric keys** |
| `revoked_sessions` table | So sign-out invalidates the token immediately (ADR-31) |

---

## 4. Variables and configuration

| Variable | dev | staging | prod | Default |
|---|---|---|---|---|
| `SUPABASE_URL` | local | to be defined | to be defined | — (required) |
| `SUPABASE_ANON_KEY` | local | to be defined | to be defined | — (required) |
| `SUPABASE_JWT_SECRET` | local | to be defined | to be defined | — (required, 32+ chars. Only with symmetric keys) |
| `SUPABASE_JWKS_URL` | `{SUPABASE_URL}/auth/v1/.well-known/jwks.json` | to be defined | to be defined | — (required with asymmetric keys) |
| `SUPABASE_SERVICE_ROLE_KEY` | local | to be defined | to be defined | — (required, backend only) |
| `CORS_ORIGINS` | `http://localhost:5173` | to be defined | to be defined | — (required) |
| `JWT_ISSUER` | `{SUPABASE_URL}/auth/v1` | `{SUPABASE_URL}/auth/v1` | `{SUPABASE_URL}/auth/v1` | `{SUPABASE_URL}/auth/v1` |
| `JWT_AUDIENCE` | `authenticated` | `authenticated` | `authenticated` | `authenticated` |

> **`JWT_ISSUER` is not an application string.** The actual issuer of a token issued
> by Supabase Auth is `{SUPABASE_URL}/auth/v1`. If the middleware requires `"risk-app"`,
> it rejects **all** real tokens with 401. The value is derived from `SUPABASE_URL`, not
> entered manually.
>
> **The signature is verified with the project's public keys.** New Supabase projects
> use **asymmetric** keys (JWKS at `{SUPABASE_URL}/auth/v1/.well-known/jwks.json`,
> RS256 or ES256). `SUPABASE_JWT_SECRET` (HS256) is for older projects. The backend
> supports both: the environment variable determines which applies.

**There is no custom session TTL.** The duration is defined by Supabase Auth. The backend does not
manage it; it only verifies it.

**No feature toggles in this HU.**

---

## 5. Assumptions

1. Supabase Auth is enabled and issues JWTs signed with the project key.
2. Every application user has a row in `profiles` with `role` and `organization_id`.
   That row is created by the administrator (HU-03) or by an initial seed.
3. `service_role` is **not** used to handle end-user requests: the backend
   forwards the user's JWT and lets RLS filter.
4. A user without an assigned `organization_id` **can** sign in, but cannot operate
   on organization data: it is treated as a permissions error, not an authentication
   failure. `[PENDING]` Confirm with the customer whether it would be better to block them beforehand.
    The **effective** organization comes from `organization_members`, with
    `profiles.organization_id` as fallback (ADR-33): isolation is resolved from the
   membership, not from the profile column.
5. The session persists in the browser through the Supabase SDK, which stores the refresh
   token in `localStorage`. `[PENDING]` Evaluate an `httpOnly` cookie if the customer has
   a strict security policy.
6. Signing out invalidates the refresh token in Supabase, not only on the client.
7. The server clock is the reference for expiration. If the client clock is
   out of sync, token validation is unaffected: the backend decides.
8. The error message for "email does not exist" and "incorrect password" is the same, and the
   response time is also the same. `[PROPOSED]` Supabase Auth applies this; the backend does not
   reimplement login.

---

## 6. Data model

This HU **does not create tables**. It queries existing ones:

| Table | Columns used | Purpose |
|---|---|---|
| `auth.users` | `id`, `email` | Identity, managed by Supabase Auth |
| `profiles` | `id`, `organization_id`, `role`, `first_name`, `last_name`, `second_last_name`, `display_name`, `must_change_password` | User business data |

**Note:** `profiles.id` is the FK to `auth.users.id`. The backend does **not** query `auth.users`
directly: business information is in `profiles`, and `auth.users` is only used in
user administration (HU-03).

---

## 7. Main happy path

### 7.1 Sign in

1. The user opens the application and is redirected to the sign-in screen.
2. They enter their email and password.
3. The frontend calls the Supabase SDK (`signInWithPassword`) with the URL and `anon_key`.
4. Supabase Auth validates the credentials and returns an access token (JWT) and a refresh token.
5. The frontend saves the session in the SDK's storage and subscribes to it in the Pinia store.
6. The frontend calls `GET /api/v1/auth/me` with the token in the `Authorization` header.
7. The backend extracts the token, verifies its signature, `exp`, `aud`, and `iss`, and queries `profiles`
   using the same token (so RLS filters).
8. The backend builds an `AuditContext` with the user, role, and organization identity.
9. The backend responds `200` with the envelope and the profile resource.
10. The frontend saves the profile in the store and redirects to the main screen.

### 7.2 Navigate with an active session

1. The user navigates to a protected screen.
2. The HTTP client automatically attaches the token to the request.
3. The middleware validates the token and builds the context.
4. The use case checks the relevant permission (HU-02).
5. The response arrives with the expected envelope.

### 7.3 Retrieve the profile

1. The frontend calls `GET /api/v1/auth/me`.
2. The backend responds `200`:

```json
{
  "success": true,
  "message": "OK",
  "data": {
    "id": "8f3c...",
    "first_name": "Ana",
    "last_name": "Restrepo",
    "second_last_name": "Duque",
    "display_name": "Ana Restrepo Duque",
    "role": "analyst",
    "organization_id": "c41a...",
    "organization_name": "Synthetic team",
    "must_change_password": false
  },
  "errors": null,
  "timestamp": "2026-11-27T12:00:00Z"
}
```

3. `organization_name` is the effective organization's display name, or `null`
   when there is no visible organization. The lookup uses the actor's JWT and
   does not change the effective organization or role (ADR-96).
4. **The resource does not expose** `auth.users`, the password hash, or the refresh token.

### 7.4 Sign out

1. The user clicks "Sign out".
2. The frontend calls the SDK's `signOut()`, which invalidates the refresh token in Supabase.
3. The frontend calls `POST /api/v1/auth/logout`.
4. The backend records the event in the audit log and responds `200`.
5. The frontend clears the store and redirects to the sign-in screen.

---

## 8. Error paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | Invalid credentials | The SDK returns an error. The UI displays "Incorrect email or password". **The same message** for a nonexistent email and an incorrect password | 400 from the SDK |
| SP-02 | Token missing on a protected route | The context is anonymous. The guard raises `UnauthenticatedError` | 401 |
| SP-03 | Malformed token (not a JWT) | Same as SP-02. **Never 500** | 401 |
| SP-04 | Token with a tampered signature | Same as SP-02 | 401 |
| SP-05 | Expired token | The SDK transparently refreshes it if it has a valid refresh token. Otherwise, the UI signs out | 401 |
| SP-06 | User deactivated in Supabase Auth | Login is rejected | 401 |
| SP-07 | Authenticated user **without a row in `profiles`** | Respond with `403` and code `profile_not_found`. Not 500, not 404. This is also the case for a **deleted account**: the backend does not query `auth.users` (section 6), so it cannot distinguish it from one that never had a profile | 403 |
| SP-08 | Authenticated user **without `organization_id`** | Session starts. Operations that require an organization return `403` | 403 |
| SP-09 | Token from a different Supabase project | Signature does not verify | 401 |
| SP-10 | User has `must_change_password = true` | The UI displays the new password form **before** any protected screen | 200 (valid session) |

---

## 9. Edge cases and "stupid" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | Two sessions open for the same user in different tabs | Both work. The session is saved per tab, not per browser |
| EC-02 | User signs in on another device | Independent session. `profiles.must_change_password` is per user, not per device |
| EC-03 | Refresh token expired but access token still valid | The access token remains usable until it expires. Then the UI signs out |
| EC-04 | Browser clock is ahead | No effect: the backend validates against its own clock |
| EC-05 | User closes the tab midway through a request | The request is canceled. The backend does not leave partial records: each request is independent |
| EC-06 | A user belongs to two organizations | `[PENDING]` The `organization_members` model allows this, but the `profile` has a single `organization_id`. It must be decided whether the context carries one or several organizations. **Assumption applied:** the effective organization is the first membership by creation order (PP-01) |
| EC-07 | `profiles.role` has a value that does not exist in the matrix | The backend rejects it when resolving permissions and responds `403`, not 500 |

### "Stupid" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | `Authorization: Bearer` header without a token | 401. Not 500 |
| CE-02 | `Authorization: <token>` header without the word `Bearer` | The backend rejects it with 401 rather than guessing |
| CE-03 | Token with leading or trailing spaces | Trimmed; if still invalid, 401 |
| CE-04 | Token in another format (opaque, not JWT) | 401 |
| CE-05 | Sending a token in the body or query params | The backend reads **only** the `Authorization` header. A token in the body is ignored |
| CE-06 | Empty JSON body in `POST /auth/logout` | 200. Signing out does not need a body |
| CE-07 | Repeated `Authorization` header | The first is used. It is recorded as an anomaly in the audit log |
| CE-08 | Token with `exp` in the past and `iat` in the future | 401. Temporal consistency is verified |

---

## 10. Acceptance criteria

### CA-01: Successful login
**Given** an existing user with valid credentials
**When** they submit their email and password
**Then** the system starts a session and navigates to the main screen
**And** the profile with name, role, and organization is available in the store
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `frontend/src/views/LoginView.spec.ts`; manual Edge walkthrough against the local frontend/API on 2026-12-02 verified successful sign-in, navigation to the authenticated home screen, and profile loading.

### CA-02: Invalid credentials
**Given** a user who enters an incorrect password
**When** they try to sign in
**Then** the message is "Incorrect email or password"
**And** it is **exactly the same** as the one shown when the email does not exist
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `frontend/src/stores/session.spec.ts`

### CA-03: The backend does not issue tokens
**Given** the API code
**When** authentication endpoints are reviewed
**Then** **no** endpoint exists that issues its own session token
**And** the only authentication endpoint that writes is sign-out
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- backend/tests/unit/test_auth_http.py (TestNoLoginEndpoint)

### CA-04: Valid token
**Given** a valid token
**When** `GET /api/v1/auth/me` is called
**Then** it responds 200 with the profile in the envelope
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_session.py::TestAuthenticatedRequest` (local Supabase; 24 integration tests passed).

### CA-05: Missing token
**Given** a request to a protected route without an `Authorization` header
**When** the request is sent
**Then** it responds 401 with the error envelope
**And** the machine-readable error code is `unauthenticated`
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- backend/tests/unit/test_auth_http.py

### CA-06: Malformed or tampered-signature token
**Given** a token invalid in any way
**When** the request is sent
**Then** it responds 401, **never 500**
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- backend/tests/unit/test_token_validation.py

### CA-07: The resource does not leak sensitive data
**Given** the response from `GET /api/v1/auth/me`
**When** the actual body is inspected
**Then** it does not contain `auth.users`, a password hash, a refresh token, or
`service_role`
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- backend/tests/unit/test_auth_http.py

### CA-08: service_role does not handle user requests
**Given** the backend code
**When** `service_role` usage is searched
**Then** it appears only in the user-administration adapter
**And** no end-user request router can reach it
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_user_administration.py::TestServiceRole` verifies the key is confined to configuration, the health probe, and the user-administration adapter; `test_auth_http.py` verifies it is not forwarded for authenticated profile requests.

### CA-09: The profile is not exposed through RLS
**Given** a user from organization A
**When** they request the profile of a user from organization B
**Then** they do not get it: 404 or 403, depending on the policy
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_isolation.py::TestOrganizationIsolation::test_profile_from_another_organization_returns_404` verifies a profile in another organization is hidden by RLS and returns 404 without exposing data (3 isolation tests passed against local Supabase).

### CA-10: ISO-8601 timestamps
**Given** the response from `GET /api/v1/auth/me`
**When** `timestamp` is read in JavaScript
**Then** `new Date(value)` returns the correct date, and the value is an RFC 3339 string,
not a number
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `frontend/src/api/envelope.spec.ts` and `backend/tests/unit/test_envelope.py` (both passed in this verification).

### CA-11: Sign out
**Given** an authenticated user
**When** they sign out
**Then** the backend responds 200 and records the event in the audit log
**And** the token's `session_id` is recorded in `revoked_sessions`
**And** the previous token **no longer works** on the next request, without waiting for natural
expiration
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_session.py` (local Supabase; verifies audit/revocation behavior; all 24 session integration tests passed).

### CA-12: Mandatory password change
**Given** a user with `must_change_password = true`
**When** they sign in
**Then** the UI asks them for a new password before displaying any protected screen
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `frontend/src/stores/session.spec.ts`, `frontend/src/router/index.spec.ts`, and `frontend/src/views/ChangePasswordView.spec.ts`

### CA-13: Signing key is not required
**Given** an environment without `SUPABASE_JWT_SECRET`
**When** the application validates a token
**Then** it validates it with the **project JWKS** (`ES256`). `SUPABASE_JWT_SECRET` is
**optional**: it is used only if the token declares the symmetric algorithm `HS256`
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- backend/tests/unit/test_token_validation.py and backend/tests/unit/test_config.py

### CA-14: Two simultaneous sessions
**Given** the same user in two browsers
**When** both are authenticated
**Then** both sessions work independently
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_session.py` (local Supabase; 24 session integration tests passed, including independent simultaneous sessions).

### Verification summary

- `npm run typecheck` — passed.
- `npm run test -- --run` — 58 test files, 345 tests passed.
- `npm run build` — passed; the build reports the existing large PDF.js/WebLLM chunk advisory.
- `uv run pytest tests/integration/test_session.py -q` against local Supabase — 24 passed.
- `uv run pytest tests/integration/test_isolation.py -q` against local Supabase — 3 passed, including cross-organization profile isolation.
- Manual Edge browser walkthrough against the local frontend and API — successful sign-in, home navigation, and authenticated profile display verified on 2026-12-02.
