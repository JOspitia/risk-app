# Risk-app

> A private document analysis platform for structured extraction and risk management. It
> analyzes documents in the user's browser and stores validated results in Supabase.

This README is the project entry brief. It helps new contributors understand the product
and gives reviewers the repository context they need.

- **Status:** Active implementation; see the current user stories and checklist.
- **Last updated:** 2026-12-02
- **Project language:** English (ADR-74).

---

## 1. Product

Users upload private PDFs. The browser extracts and analyzes their text with a local LLM,
then the API validates and persists the results so authorized users can review and manage
risks.

### Privacy

- PDFs are archived in private, project-controlled Supabase Storage.
- ETL and LLM analysis run in the user's browser; document text is not sent to a third-party
  API or processed by the server.
- Logs, traces, and metrics must never contain document text.

---

## 2. Current project map

| Area | Source of truth |
|---|---|
| Product behavior and constraints | [`docs/PRODUCT-CONTEXT.md`](docs/PRODUCT-CONTEXT.md) |
| Architecture, data model, and ADRs | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Open and pending decisions | [`docs/PENDING-DECISIONS.md`](docs/PENDING-DECISIONS.md) |
| User stories and dependencies | [`docs/HU/INDEX.md`](docs/HU/INDEX.md) |
| Result shape | [`docs/ANALYSIS-RESULT-CONTRACT.md`](docs/ANALYSIS-RESULT-CONTRACT.md) |
| Frontend design rules | [`docs/FRONTEND-ARCHITECTURE.md`](docs/FRONTEND-ARCHITECTURE.md) |
| Local setup | [`docs/STARTUP.md`](docs/STARTUP.md) |
| Code contracts | [`SKILL.md`](SKILL.md) |
| Verification gates | [`CHECKLIST.md`](CHECKLIST.md) |

Read the product context, architecture, pending decisions, applicable user story, and code
contracts before changing behavior. Follow the repository `AGENTS.md` for the required
reading order and workflow.

---

## 3. Architecture at a glance

The backend uses hexagonal architecture: HTTP routers call use cases, use cases depend on
domain ports, and adapters implement those ports. The domain does not depend on frameworks
or infrastructure.

```text
Browser: PDF -> ETL -> chunk analysis -> consolidated result
                              |
                              v
                 API validates and persists results
                              |
                              v
                   Supabase (Postgres + RLS)
```

The Web Worker runs the browser pipeline off the main thread. The PDF is uploaded directly
to private storage; it does not pass through the API.

---

## 4. Technology

The pinned versions and verification dates are maintained in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#1-stack-and-versions).

| Component | Technology |
|---|---|
| Backend | Python, FastAPI, Supabase HTTP API |
| Frontend | Vue, TypeScript, Vite |
| Data and identity | Supabase, PostgreSQL, Auth, RLS, Storage |
| Browser analysis | WebLLM, WebGPU, PDF.js, Web Worker |

---

## 5. Security and data rules

- Enable RLS on every table containing user data.
- End-user requests use the user's JWT; do not use `service_role` outside the documented
  user-administration adapter.
- Check organization membership and permissions in the use case, not only in the router or
  policy.
- Never log document contents or send them to public third-party services.
- Database and API identifier translations require a coordinated migration under ADR-74.

---

## 6. Repository layout

```text
backend/app/     domain, application, adapters, and worker
backend/tests/   unit, integration, and contract tests
frontend/src/    Vue application, API client, stores, views, and workers
supabase/        configuration, SQL migrations, and seed data
shared/          fixtures shared by Python and TypeScript
docs/            product, architecture, user stories, and operating guides
```

`referencias/` contains temporary third-party material. It is excluded from project
translation and must not be edited.

---

## 7. Working agreements

- Do not invent customer data or policy. Record unresolved requirements as pending.
- Record architectural, data-model, and API-contract decisions as ADRs.
- Keep domain code independent of adapters and frameworks.
- Check permissions in the use case and deny missing permissions.
- Use parameterized queries and environment variables for secrets.
- Follow Conventional Commits and the repository's contribution guidance.

For implementation work, select a user story from the dependency graph, implement its
behavior and tests, then verify the checklist items that the story activates.

---

## 8. External references

- [FastAPI](https://fastapi.tiangolo.com/)
- [Vue](https://vuejs.org/)
- [Supabase Storage](https://supabase.com/docs/guides/storage)
- [WebLLM](https://github.com/mlc-ai/web-llm)
- [Vercel Functions](https://vercel.com/docs/functions)
- [PostgREST](https://postgrest.org/)
