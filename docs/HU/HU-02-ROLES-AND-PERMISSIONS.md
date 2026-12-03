# HU-02 — Roles and Permissions

## Header

- **HU ID:** `HU-02`
- **Date:** 2026-11-27
- **Status:** Complete; acceptance criteria verified against local Supabase on 2026-12-02
- **Covers:** RF-15 (role and permission system that determines what information each user can see), RF-10 (apply the agreed visibility policies)
- **Related ADRs:** ADR-12 (matrix in data), ADR-17 (visibility is determined by permission), ADR-67 (analysts and auditors see and download the whole portfolio of their organization)
- **Blocks:** HU-09 (viewing results), and part of HU-03
- **Blocked by:** HU-01 (session), because permission is checked in the use case

---

## 1. Title and description

**Title:** HU-02 — Roles and Permissions

**Description:** Allow the system to determine **what each user can see and do**, so that two authenticated people in the same application do not see the same things.

The target user is **administrative staff** who will not install anything or configure roles manually. The organization administrator assigns each person a role once, and from then on that person sees exactly what their role grants, without anyone needing to remember rules.

There is only one general rule: **users see what the permission authorizes**. There is no fixed rule such as “only their own” or “the team sees everything”: the deciding factor is the row in the permission matrix, which lives in the database, not in code.

This story builds the **mechanism** (matrix, resolution, checking). The specific permissions for each resource type (documents, templates, users) are filled in as each module is implemented, in the same table and using the same procedure.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Role and permission catalog, with the matrix in the database |
| 2 | Resolution of a user's effective permissions in an organization |
| 3 | Permission check in the use case, not only in the router |
| 4 | Deny by default: a missing permission is denied |
| 5 | 403 response when the resource exists but the user lacks permission |
| 6 | Querying the role and permission catalog for display in the interface |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | Creating, deactivating, or changing a user's role | HU-03 |
| 2 | Permissions on specific documents | HU-06, HU-09 |
| 3 | Permissions on extraction templates | HU-09 (system) |
| 4 | Custom roles created by the end user | `[PENDING]` If the customer requests it |
| 5 | Individual permissions per user, beyond the role | `[PENDING]` If the customer requests it |
| 6 | Field-level permissions (view the price but not edit it) | `[PENDING]` |
| 7 | Approvals or workflows | Out of scope |
| 8 | Multiple organizations for the same user | `[PENDING]` See EC-06 in HU-01 |

### Scope note

The table above does not mention **writing** to the role catalog, but CA-09 and paths SP-05, SP-06, and SP-07 require it: creating, modifying, and deleting roles, with `is_system` roles protected from changes. This is part of this HU.

What this story delivers (the backend; the matrix screen belongs to another HU):

| Endpoint | Function | Permission |
|---|---|---|
| `GET /api/v1/roles` | Role and permission catalog, with the user's effective permissions | `organization.manage` |
| `POST /api/v1/roles` | Creates a role and adds it to the matrix | `users.manage` |
| `PATCH /api/v1/roles/{role_key}` | Changes a role's name or matrix | `users.manage` |
| `DELETE /api/v1/roles/{role_key}` | Deletes a role and its matrix | `users.manage` |
| `GET /api/v1/permissions` | Authenticated user's effective permissions | none: they are the user's own |
| `GET /api/v1/users/{user_id}` | A member's profile in the organization | `users.manage` |

**Explicit assumption.** The permissions for these operations are an assumption, not customer-provided information: write permission is `users.manage` (the administration permission already in the matrix), and catalog read permission is `organization.manage`. If the customer disagrees, record it in `docs/PENDING-DECISIONS.md` (PP-16).

**Catalog management is written to the database, not through three requests.** `public.create_role`, `public.update_role`, and `public.delete_role` (migration 015) are `security definer` functions that write the role and its matrix **together or not at all**, and check permission and `is_system` in their own bodies: they are the only write path for the catalog, because `roles` and `role_permissions` have no write policy.

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-01** (session). Without knowing who the user is, there is no permission to resolve.

### This HU BLOCKS

- **HU-03**: the administrator assigns a role, and the role determines matrix permissions.
- **HU-09**: the document list is filtered by permission.
- **HU-06**: check that the document belongs to the user before archiving it.

### Infrastructure requirements

| Requirement | Details |
|---|---|
| `roles` table | Role catalog |
| `permissions` table | Permission catalog |
| `role_permissions` table | Role -> permission matrix |
| `organization_members` table | Membership with a role per organization |
| RLS policy for `profiles` | The backend reads the profile using the user's JWT |

---

## 4. Variables and configuration

| Parameter | Value | Note |
|---|---|---|
| Default role for a new user | `analyst` | The one with the least visibility |
| Role for a user without `organization_id` | No effective role | Without an organization, there are no organization permissions |
| Behavior when permission is missing | **Deny** | Deny by default. No “allowed by default” exception |
| HTTP code for insufficient permission | `403` | Different from `404` |
| Permission cache | None in v1 | With ~200 users, resolving by query is sufficient. Add a cache only if need is measured |
| Permission separator in the catalog | `dot` | `documents.view`, `users.manage` |

**Initial matrix** (proposal, adjustable with the customer):

| Permission | admin | analyst | auditor |
|---|:---:|:---:|:---:|
| `documents.view` | yes | yes (whole organization) | yes (read-only) |
| `documents.analyze` | yes | yes | no |
| `documents.delete` | yes | owned | no |
| `documents.share` | yes | yes | no |
| `files.download` | yes | whole organization | yes (read-only) |
| `files.delete` | yes | own | no |
| `analyses.view_all` | yes | yes | yes (read-only) |
| `templates.view` | yes | yes | yes (read-only) |
| `templates.edit` | yes | no | no |
| `model_configuration.view` | yes | yes | yes (read-only) |
| `model_configuration.edit` | yes | yes (own) | no |
| `users.manage` | yes | no | no |
| `organization.manage` | yes | no | no |
| `audit_log.view` | yes | no | yes (read-only) |

---

## 5. Assumptions

1. A user's role is resolved **per organization**: `organization_members` holds the role, and `profiles.role` is the default role when the user belongs to one organization.
2. Permissions are **additive**: having one permission through one role and another through a different role accumulates them. There are no permissions that subtract.
3. An `is_system = true` role **cannot be deleted** or have its permissions modified from the application. It is changed through a migration, not with a click. `[PENDING]` Confirm whether the customer wants roles managed at runtime.
4. A deactivated user **cannot do anything**, regardless of their permissions. Deactivation takes precedence over permission.
5. Permission is checked **in the use case**. The router may also check it, but it is not the only place where it is checked: a check only in the router leaves a gap as soon as someone calls the use case through another path.
6. A resource that **exists** but for which the user lacks permission returns `403`, not `404`. Returning `404` hides the difference between “does not exist” and “is not yours.”
7. The `analyst` role receives `analyses.view_all` and `files.download`: it can view and download the documents and results of its organization. RLS keeps the isolation between organizations, and these permissions do not allow editing other people's documents. The grant comes from upstream commit `25e02a9` and migration `039_analyst_organization_read_permission.sql`.
8. The auditor is **read-only**. They cannot analyze, delete, or create users.
9. The `admin` is organization-scoped. There is no global administrator above organizations. `[PENDING]` If the customer needs someone with cross-organization access, that is another role and another row in the matrix.

---

## 6. Data model

### New tables

#### `roles`

```
key         TEXT PRIMARY KEY   -- admin | analyst | auditor
name        TEXT NOT NULL
description TEXT
is_system   BOOLEAN NOT NULL DEFAULT false   -- true = cannot be deleted or edited
created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
```

#### `permissions`

```
key         TEXT PRIMARY KEY   -- documents.view | users.manage | ...
name        TEXT NOT NULL
description TEXT NOT NULL
created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
```

#### `role_permissions`

```
role       TEXT NOT NULL REFERENCES roles(key) ON DELETE CASCADE
permission TEXT NOT NULL REFERENCES permissions(key) ON DELETE CASCADE
PRIMARY KEY (role, permission)
```

#### `organization_members`

```
organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE
user_id         UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE
role            TEXT NOT NULL
created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
PRIMARY KEY (organization_id, user_id)
INDEX: (user_id)
```

**Note on `profiles.role`:** it exists as the default role for the single-organization case. When the user belongs to multiple organizations, the source of truth is `organization_members`.

### Initial seed

The base roles and permissions are created through a **migration** (not an editable seeder): the matrix is part of the schema, and versioning it is what makes who can see what auditable.

---

## 7. Main happy path

### 7.1 Resolve effective permissions

1. The user makes an authenticated request. The middleware validates the token and builds the `AuditContext` with `user_id` and `organization_id`.
2. The use case resolves permissions for the request.
3. The resolver queries `organization_members` for the user's role in that organization.
4. It queries `role_permissions` for that role and returns the set of permissions.
5. If the user is deactivated, the set is empty, regardless of the role.
6. The use case checks `documents.view` against the resolved permission set.
7. If the permission is present, the operation continues. Otherwise, the use case raises `ForbiddenError`.
8. The global handler translates it to `403`.

### 7.2 Check a permission in a use case

```python
# backend/app/application/use_cases/documents.py
async def execute(self, command, context: AuditContext) -> list[DocumentDTO]:
    context.permissions.require("documents.view")  # <- here, not in the router

    organization_id = context.organization_id
    if organization_id is None:
        raise ForbiddenError("The user does not belong to any organization")

    documents, total = await self.documents.list(
        user_id=context.user_id,
        organization_id=organization_id,
        only_mine=not context.permissions.allows("analyses.view_all"),
        status=command.status,
        page=command.page,
        page_size=command.page_size,
    )
    return documents
```

### 7.3 Query the catalog

1. The user opens the administration screen.
2. The frontend calls `GET /api/v1/roles`.
3. The backend checks the `organization.manage` permission **in the use case**.
4. It responds with `200` and the list of roles, each with its permissions.

```json
{
  "success": true,
  "message": "OK",
  "data": [
    {
      "key": "analyst",
      "name": "Risk Analyst",
      "is_system": true,
      "permissions": ["documents.view", "documents.analyze", "model_configuration.edit"]
    }
  ],
  "errors": null,
  "timestamp": "2026-11-27T12:00:00Z"
}
```

---

## 8. Error paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | User lacks the required permission | `ForbiddenError` | 403 |
| SP-02 | User has no `organization_id` | `ForbiddenError` with explicit message | 403 |
| SP-03 | Deactivated user | Permission set resolves to empty. **403 for everything**, even if they are `admin` | 403 |
| SP-04 | Unknown role in `organization_members` | Resolver finds no permissions. Respond with 403, **never 500** | 403 |
| SP-05 | Attempt to modify an `is_system` role | Rejected with explicit message | 422 |
| SP-06 | Attempt to delete an `is_system` role | Rejected with explicit message | 422 |
| SP-07 | Attempt to create a role with an existing key | Conflict | 409 |
| SP-08 | Attempt to assign a role to a user in another organization | `ForbiddenError` | 403 |
| SP-09 | Requested permission does not exist in the catalog | Resolver ignores it. Operation is denied. **Never “allow by absence”** | 403 |
| SP-10 | User with `organization.manage` tries to remove their own role | Rejected: an administrator cannot leave the organization without an administrator | 422 |

### Note on the paths

- **SP-08** (assigning a role to a user in another organization) and **SP-10** (an administrator cannot remove their own role) belong to **HU-03**: they are user management, which section 2 puts out of scope. The mechanism that would enable them already exists: the role comes from `organization_members` and permission is checked in the use case.
- **SP-04** (unknown role in `organization_members`): the foreign key `organization_members.role -> roles.key` means that role **cannot be saved**. The closest reachable case is a role that exists but has no permissions in the matrix, and for the resolver it is **the same**: the join with `role_permissions` finds no rows, the set is empty, and the operation is denied with 403. **Never** a 500.
- **SP-05, SP-06, and SP-07** are handled by the use case (422 and 409), and the database repeats those checks: the catalog functions check `is_system` and duplicate keys within the same operation.
- **SP-01, SP-02, and SP-09** are handled by the permission check: 403 with code `forbidden`, and with the reason when the user has no organization.

---

## 9. Edge cases and “stupid” cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | User has the `analyst` role and the `analyses.view_all` permission granted in their organization's matrix | Sees others' analyses. The matrix takes precedence over the default role |
| EC-02 | User belongs to two organizations with different roles | Each request resolves permissions **for the resource's organization**, not the user's. `[PENDING]` How the active organization is selected for the request remains undefined |
| EC-03 | A permission is added to a role with active users | Applies immediately. There is no cache to invalidate in v1 |
| EC-04 | User owns a document they can no longer see after a role change | The document remains theirs. Permission changes **what they can do with it**, not ownership |
| EC-05 | The `analyst` role has no permissions | User authenticates but cannot do anything. UI shows an empty state, not an error |
| EC-06 | The matrix is empty in a new organization | Its users cannot operate. This is reported as pending configuration, not a bug |

### “Stupid” cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | Client sends `{"role": "superadmin"}` in a request body | Ignored. The role is **never** taken from the request body: it comes from the database |
| CE-02 | Client attempts privilege escalation by changing a JWT field | Signature does not verify. 401 |
| CE-03 | Request with `X-Role: admin` | Header is ignored completely |
| CE-04 | Role with spaces or unusual characters (`"admin "` with a trailing space) | Does not match any matrix key. Treated as an unknown role: 403, not 500 |
| CE-05 | Permission name with uppercase letters (`"documents.view"`) | Keys are lowercase. No match: denied |
| CE-06 | Permission requested in the request body to “activate” something | Ignored. Permissions are checked, not granted by request |

---

## 10. Acceptance criteria

### Note on the resource used by these criteria

CA-04, CA-04b, CA-10, and CA-11 refer to **documents**, which are implemented in HU-06 and HU-09. This HU's **mechanism** is validated against **`profiles`**, the resource with organization-level RLS that already exists:

- A user's profile in **another** organization returns **404**: the row does not appear (RLS filters it) and the use case responds with `not_found`.
- A member's profile in the **same** organization, without permission for the action, returns **403** and the row is not queried.
- The user continues to see **their own** profile even when they lack a permission: permission determines the **action**, not **ownership**.

The concrete resource for each module arrives with its HU. This HU delivers the mechanism, not the document.

### CA-01: The matrix lives in data
**Given** the database schema
**When** it is inspected
**Then** roles and permissions are in tables, and the matrix is in `role_permissions`
**And** adding a permission does not require changing code
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `supabase/migrations/003_roles_and_permissions.sql` and `backend/tests/integration/test_permissions.py` verify the matrix is data-driven and a new role resolves at runtime (local Supabase, 4 permission integration tests passed on 2026-12-02).

### CA-02: Deny by default
**Given** a permission that is not in the user's role matrix
**When** the user attempts the operation
**Then** it is denied
**And** there is **no** code branch that grants access by absence
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_permissions.py` verifies missing permissions are denied.

### CA-03: Permission is checked in the use case
**Given** the use case code
**When** a permission check is searched for
**Then** it is **inside the use case**, not only in the router
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_manage_roles.py` verifies the use case checks permission before querying the catalog.

### CA-04: 403 when permission is missing, 404 when the row does not exist
**Given** a document in the user's organization for which they lack permission for the action
**When** they request its details
**Then** it responds with 403 and code `forbidden`
**And** the response does **not** reveal the resource's content or name
**And** permission is checked **before** querying the row
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_isolation.py` verifies 403 before row access; `backend/tests/unit/test_manage_roles.py` verifies a permitted query for a missing role returns 404. Local Supabase verification passed on 2026-12-02.

### CA-04b: 404 for a resource in another organization
**Given** a document belonging to another organization
**When** its details are requested with a valid JWT
**Then** it responds with 404 and code `not_found`
**And** the response does not confirm that the identifier exists
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_isolation.py` verifies a profile in another organization returns 404 under RLS (local Supabase, 3 isolation tests passed on 2026-12-02).

### CA-05: A deactivated user can do nothing
**Given** a deactivated `admin` user
**When** they attempt any operation
**Then** all respond with 403, without exception
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_permissions.py` verifies a deactivated user has no effective permissions and receives 403 (local Supabase, 4 permission integration tests passed on 2026-12-02).

### CA-06: The role does not come from the request
**Given** a request that includes `role` in its body or a header
**When** it is processed
**Then** that value cannot alter permissions. The role comes from `organization_members`
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_permissions.py` verifies permissions come from the stored membership, not request parameters or headers. Strict request schemas reject unknown fields, so a body cannot grant permissions (local Supabase, 4 permission integration tests passed on 2026-12-02).

### CA-07: The JWT cannot be escalated
**Given** a token with a modified payload
**When** it is sent
**Then** the signature does not verify and it responds with 401
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/unit/test_token_validation.py` (HU-01); migration 014 prevents users from changing their own role, status, or organization.

### CA-08: Role with no grants
**Given** a catalog role with no entries in the permission matrix
**When** the context is resolved
**Then** it resolves to an empty permission set and responds with 403
**And** **never** 500
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_permissions.py` verifies a catalog role with no grants returns 403, never 500. An unknown role cannot be persisted because of the foreign key (local Supabase, 4 permission integration tests passed on 2026-12-02).

### CA-09: System roles cannot be changed from the application
**Given** a role with `is_system = true`
**When** an attempt is made to modify its permissions or delete it
**Then** the operation is rejected with 422
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_role_catalog.py` verifies 422 `system_role` when modifying or deleting built-in roles. `public.update_role` and `public.delete_role` repeat the check in the database (local Supabase, 4 catalog integration tests passed on 2026-12-02).

### CA-10: Permission does not determine ownership
**Given** a user's own document when that user loses the `documents.delete` permission
**When** the user lists their documents
**Then** the document still appears in their list
**And** permission governs what they can **do** with it, not whether it belongs to them
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_isolation.py` verifies a user can read their own profile without `users.manage` (local Supabase, 3 isolation tests passed on 2026-12-02).

### CA-11: Isolation between organizations
**Given** a user in organization A
**When** they attempt to view a resource in organization B
**Then** they do not obtain it: 403 or 404 according to policy
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_isolation.py` verifies cross-organization profile isolation (local Supabase, 3 isolation tests passed on 2026-12-02).

### CA-12: The initial matrix is seeded
**Given** a freshly migrated database
**When** `role_permissions` is queried
**Then** the three base roles (`admin`, `analyst`, `auditor`) have their permissions
**And** the migration created them in a versioned manner
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `supabase/migrations/003_roles_and_permissions.sql` seeds 14 permissions and three system roles. Local database verification on 2026-12-02: `admin` has 14 grants, `analyst` 9, and `auditor` 6. Migration `039_analyst_organization_read_permission.sql` then grants `analyses.view_all` and `files.download` to the `analyst` role, so its default count is 11.

### CA-13: A new role does not break anything
**Given** a role added to the matrix
**When** a user with that role signs in
**Then** their permissions resolve without needing to deploy code
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** -- `backend/tests/integration/test_permissions.py` verifies a new role resolves without deployment (local Supabase, 4 permission integration tests passed on 2026-12-02).

### Verification summary

- `uv run pytest tests/unit/test_permissions.py tests/unit/test_manage_roles.py tests/integration/test_permissions.py tests/integration/test_role_catalog.py tests/integration/test_isolation.py -q` — 21 passed against local Supabase on 2026-12-02.
