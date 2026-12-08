# PP-28 — Active organization name
Base: `a6d62a3`. Scope: extend HU-01 without deciding PP-01.

## Specs
- S1 — PP-28: “The name of the active organization in the profile contract”. Expose the effective organization's display name through `GET /api/v1/auth/me` using the actor's JWT; return null when no name is visible. Preserve the existing organization ID, role, and membership selection.
- S2 — HU-01: “Retrieve the authenticated user's profile (name, role, organization)”. Render the supplied name in the shell; omit the label when the name is unavailable. No separate browser query.

## Tasks
- T1 — S1, S2 — Inline: RED, implement, verify API contract and shell behavior — implementation and author checks passed; candidate awaits independent verification.
- T2 — S1, S2 — Verify isolation and running browser behavior, then deliver one PR and merge — pending.

## Log
- L1 — PP-28 requested by reference to the authorized technical backlog. Confirmed missing field on refreshed `main` and no current top-bar rendering.
- L2 — RED: missing response field (three HTTP failures after configuring mocked startup) and missing shell label (one failure, 14 passing). GREEN: 52 focused backend checks, four import contracts, Ruff and mypy; 26 frontend checks and production build after supplying explicit local mock URLs. Verified that the generated OpenAPI diff changes only the session endpoint and its new schemas.
