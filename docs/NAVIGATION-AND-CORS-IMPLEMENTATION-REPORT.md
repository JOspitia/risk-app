# Implementation Report: Global Navigation Shell and Local CORS Support

- **Branch:** `feat/layout-navegacion-y-cors`
- **Base branch:** `main` (commit `56f948c`)
- **Date:** 2026-11-28
- **Status:** Implemented, verified, and tested

---

## 1. Problem Diagnosis

### 1.1 CORS Error in the `/api/v1/auth/me` Request
After signing in with valid credentials at `http://127.0.0.1:5173/login`, Supabase Auth authenticated the user successfully (`token?grant_type=password` returned 200 OK). However, after redirecting to the home page, the request to `GET http://localhost:8000/api/v1/auth/me` failed during the preflight check:

```http
OPTIONS http://localhost:8000/api/v1/auth/me
Status: 400 Bad Request
Content-Length: 22
Body: Disallowed CORS origin
```

**Cause:**
The browser accessed the application through `http://127.0.0.1:5173`. Under the browser's CORS specification and Starlette/FastAPI's `CORSMiddleware`, `127.0.0.1` and `localhost` are different origins. The `backend/.env` configuration allowed only `http://localhost:5173`, rejecting requests originating from the numeric IP address `127.0.0.1`. When this request failed, `session.profile` remained `null`, preventing the screen from displaying the user's profile and role.

### 1.2 Missing Global Navigation Shell
The frontend did not have the application shell component (`AppShell`) specified in section 9 of `docs/FRONTEND-ARCHITECTURE.md`. The root component `App.vue` rendered `<RouterView />` directly, without a top bar or sidebar. As a result, after signing in, the user saw only the static heading and sign-out button in `HomeView.vue`, with no links or menus to access the implemented modules (`/documents`, `/model`, `/organization`, `/users`).

---

## 2. Implemented Changes

### 2.1 Backend: Support for Local Origins in CORS
- Updated `backend/.env.example` and the local `backend/.env` configuration to include both `http://localhost:5173` and `http://127.0.0.1:5173` in `CORS_ORIGINS` by default.
- Added a unit test in `backend/tests/unit/test_config.py` verifying that `Config` correctly parses multiple comma-separated origins.

### 2.2 Frontend: `AppShell.vue` Component
Implemented `frontend/src/components/AppShell.vue` according to section 9 of `docs/FRONTEND-ARCHITECTURE.md`:
1. **Top bar (48 px / `h-12`):**
   - `--color-surface-2` background with a 1 px `--color-borde` bottom border.
   - Left: "Risk-app" brand text linked to the home page and an active-organization indicator.
   - Right: light/dark mode control (`ThemeToggle`), authenticated user's name, role in `--color-text-3`, and sign-out button (`#shell-sign-out`).
2. **Sidebar (232 px / `w-[232px]`):**
   - `--color-surface` background with a 1 px `--color-borde` right border.
   - **Main** section: links to "Home" (`/`) and "Documents" (`/documents`).
   - **Administration** section: links to "Engine configuration" (`/model`), "Organization" (`/organization`), and "Users" (`/users`).
   - Strict permission-based hiding: administrative modules appear only when the session has the corresponding permissions (`model_configuration.view`, `organization.manage`, `users.manage`), as required by rule 9.2 (*"An item without permission is not shown. Hidden, period."*).
   - Active route indicator: 2 px left border in `--color-primario` and `--color-surface-3` background.
   - Icons: 16 px monochrome inline SVGs, 1.5 px strokes, square corners (`currentColor`), no external dependencies or emoji.
3. **Content area:**
   - Flexible container with `overflow-auto`, 20 px padding (`p-5`), and no artificial maximum-width constraint.

### 2.3 Frontend: Integration in `App.vue`
- Updated `frontend/src/App.vue` to conditionally wrap `<RouterView />` with `<AppShell>` for all authenticated routes.
- Public routes (`meta.public === true`, such as login) and the mandatory password-change route (`/change-password`) render without the shell, as specified in `docs/FRONTEND-ARCHITECTURE.md`.

### 2.4 Frontend: `HomeView.vue` Redesign
- Added a card showing the active user's profile (name, role, and session status).
- Added a **System modules** panel with cards/direct links to modules available to the user.
- Retained the session's effective-permissions panel and sign-out button.

### 2.5 Unit Tests
- Created `frontend/src/components/AppShell.spec.ts`, covering:
  - Rendering the top bar with user and role data.
  - Rendering sidebar links.
  - Hiding administrative links without permissions.
  - Showing administrative links when permissions are granted.
  - Sign-out button behavior.

---

## 3. Verification Evidence

| Verification | Command | Result |
|---|---|---|
| Backend unit tests | `uv run pytest -m unit` | **189 passed** |
| Backend linting | `uv run ruff check .` | **All checks passed** |
| Backend strict typing | `uv run mypy app` | **Success: no issues found in 93 source files** |
| Hexagonal contracts | `uv run lint-imports` | **4 kept, 0 broken** |
| Frontend design system | `npm run build` | **61 files checked, 0 violations** |
| Frontend vue-tsc type checking | `npm run typecheck` | **vue-tsc --build --force with no errors** |
| Linting frontend | `npm run lint` | **0 errors, 0 warnings** |
| Frontend unit tests | `npm run test -- --run` | **25 test files passed, 107 tests passed** |
| Production build | `npm run build` | **Build succeeded in 303ms** |

---

## 4. Suggested Pull Request Structure

```markdown
## What
Implements the global navigation shell (AppShell) and fixes local CORS support for the 127.0.0.1 origin.

## Why
When accessing the application at http://127.0.0.1:5173, the backend API rejected OPTIONS preflight requests because the numeric IP was missing from CORS_ORIGINS. In addition, the frontend lacked the top bar and sidebar specified in section 9 of docs/FRONTEND-ARCHITECTURE.md, leaving authenticated views without navigation between modules.

## Validation
- Backend: pytest unit suite (189 tests PASS), strict mypy, ruff, and lint-imports.
- Frontend: Vitest suite (107 tests PASS, including AppShell.spec.ts), design-rule checker (61 files with no violations), vue-tsc, and production build.

## Traceability
- User stories: HU-01, HU-02
- Architecture: docs/FRONTEND-ARCHITECTURE.md section 9

## Checklist
- [x] CORS_ORIGINS includes localhost and 127.0.0.1 in the local environment
- [x] AppShell implements a 48 px top bar and 232 px sidebar
- [x] Navigation items without permission are hidden (rule 9.2)
- [x] No violations in the design-system checker
- [x] Frontend and backend unit tests pass
```
