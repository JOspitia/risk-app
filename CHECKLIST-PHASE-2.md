# Verification Checklist — Phase 2: Enterprise Readiness

> **Phase 1 is [`CHECKLIST.md`](CHECKLIST.md).** That file proves the platform works and is
> safe for its first release. This file adds the conditions a deployment must meet **before
> it can be called enterprise-grade**: a production service with several organizations, a
> support team, an auditor, and a customer who asks what happens when the provider has an
> incident.
>
> - **Phase 2 does not replace Phase 1.** Every gate in `CHECKLIST.md` remains mandatory.
> - **A gate is a condition, not a task.** Implementing a feature is not the same as proving
>   the condition, and a checked box without evidence is a promise, not verification.
> - **Nothing is invented here.** Where a value can only come from the customer (an
>   availability target, a retention period, a compliance scope), the item is marked
>   `[PENDING]` and the decision is listed in Annex B. Do not fill it with a plausible number.
> - **State of the repository when this file was written: 2026-12-06.** The "current state"
>   notes are observations made that day, not assumptions.

---

## How to read the checkboxes

| Mark | Meaning |
|---|---|
| `[x]` | **Verified with evidence.** The evidence is on the same line or in a comment |
| `[ ]` | Pending |
| `[~]` | **Partial.** Some requirements are met and others are not; the gap is stated |
| `[-]` | **Deferred.** Not applicable in this phase; the reason is documented |

The mark carries the evidence, exactly as in Phase 1. A gate without evidence is a promise.

---

## Where Phase 1 stops and Phase 2 begins

| Area | What Phase 1 proves | What Phase 2 adds |
|---|---|---|
| Security | Tokens, permissions, isolation, no secret in the bundle, private buckets | Response headers, rate limiting, correlation, MFA, secret rotation, input strictness |
| Delivery | The code builds and the suites pass on a machine | A pipeline that proves it on every push, a protected branch, a rehearsed rollback |
| Dependencies | The versions are pinned | A recurring vulnerability scan, an SBOM, a licence inventory |
| Operations | Liveness and readiness probes exist | Structured logs, metrics, alerts, an SLO, an incident process |
| Performance | The analysis does not block the request thread | A load objective, a size budget, a capacity plan |
| Resilience | The deletion path is safe | Backups, a rehearsed restore, RPO and RTO, degradation instead of failure |
| Data governance | Isolation and deletion of the document | Retention, portability, the compliance scope, the subprocessor list |
| Accessibility | The contrast of both modes is verified | An automated audit, keyboard flow, screen reader support |
| Quality | Unit and integration tests exist | Coverage floors, mutation testing, an end-to-end browser test |
| Configuration | The startup fails without the variables | Three environments, no secret outside the provider, documented limits |
| Multi-tenancy | Isolation by organization is proven for the documents | Isolation proven for every route, offboarding with a bounded window, quota per organization |
| The local engine | The analysis runs in the browser | The model download is a supply chain: licence, integrity, and the option of serving the weights internally |
| Language and time | The envelope carries a code and the instants are in UTC | The locale of the reader, the time zone of the organization, and the same format in the interface, the exports and the email |
| Session and navigation | The guard restores the session and sends an anonymous visitor to the sign-in | A public route with a session open sends the user to the home, the intended route survives, and the session is consistent across tabs |
| Error experience | The views show their own errors with the notice component | A global handler, a message per error code, and an explicit inventory of the states of the interface |

---

## Gate 16 — Continuous integration and delivery

> **Covered already in Phase 1:** Gate 8 (the suites exist and pass), Gate 9 (the OpenAPI
> snapshot fails the build when the contract changes), Gate 11 (the deployment is built from
> source and the container image runs as a non-root user).

- [ ] Every push to a branch runs the backend suite, the frontend suite, the linter, the type
      check and the design verifier on a runner with the pinned versions — **current state:
      there is no CI.** The repository has no `.github/workflows` directory, so nothing runs
      automatically on a push, and a green result exists only on the machine that ran it
- [ ] The migration history is verified in the pipeline: the migrations apply to an empty
      database and the resulting catalog is compared with the production catalog
- [ ] `npm run verify:design` runs in the pipeline, not only inside the local build
- [ ] The integration suite runs in the pipeline against a real Supabase service container,
      with Auth, PostgREST and Storage available
- [ ] `uv run lint-imports` runs in the pipeline and a violation of the hexagonal contract
      blocks the merge
- [ ] The frontend types are regenerated in the pipeline from the OpenAPI snapshot, and a
      difference between the committed types and the generated ones fails the job
- [ ] The branch `main` is **protected**: it requires the status of the pipeline, it forbids
      a direct push, and it requires a merge commit — **current state: the branch is not
      protected.** `gh api repos/JOspitia/risk-app/branches/main/protection` returns
      "Branch not protected" (404)
- [ ] A `CODEOWNERS` file names the role that must review `backend/`, `frontend/`,
      `supabase/migrations/` and `docs/`
- [ ] No commit is rewritten after the review: the history keeps the merge commits required
      by `CONTRIBUTING.md` section 6.4
- [ ] The deployment is automatic from `main`, and the deployed commit is identifiable in the
      provider by its URL and its SHA
- [ ] The rollback procedure is documented and rehearsed: the previous deployment is promoted
      without a new build
- [ ] The release notes of each deployment are written in `docs/` with the migrations it
      includes
- [ ] The container image is rebuilt in the pipeline instead of only on a workstation, and it
      is scanned before it is published
- [ ] An automated dependency updater is enabled for both ecosystems, and its pull requests
      are reviewed within a stated window
- [ ] The pipeline declares a concurrency group per workflow and reference, and it cancels a
      run that is still in flight when a new push arrives
- [ ] Every job declares a timeout, so a hung step cannot hold a runner until the limit of
      the account
- [ ] The pipeline waits for the database with a bounded loop before it runs the tests, and it
      fails with a clear message when the wait expires
- [ ] The pipeline copies the example configuration instead of carrying a real one, and it
      declares the variables of the test step inside the step, so the configuration of the
      pipeline is visible without opening another file
- [ ] The pipeline has a diagnostic step that runs when a job fails, and every command of that
      step has its own timeout: a diagnostic that hangs hides the original error
- [ ] The container build only runs when a file that affects the image changes, and the
      orchestration file is validated before the build
- [ ] The image build uses the cache of the runner, so a change that does not touch the
      dependencies does not rebuild every layer
- [ ] The release declares the minimum permissions it needs, and it publishes only from a tag
- [ ] A deployment is followed by smoke tests against the deployed environment: the liveness
      probe, the readiness probe and a sign-in
- [ ] The production deployment requires an approval in its environment, and it shows the
      version and the changes since the last production deployment before it runs

### 16.1 Reference implementation: the `pharmacy` project

> The workflows of another project of the same owner already implement several of these items
> and can be adapted instead of being written from scratch: `ci.yml`, `docker.yml`,
> `release.yml` and `deploy.yml` in the repository `JOspitia/pharmacy`. The mapping below is
> the source to copy from, and the items it does not cover are the ones this project still
> has to build.
>
> The step-by-step recipe that adapts this reference to this stack, with the shape of the four
> workflows, the bounded wait, the handling of the keys and the order of work, is in
> [`docs/CI-CD-IMPLEMENTATION.md`](docs/CI-CD-IMPLEMENTATION.md).

| Practice in the reference | Equivalent for this platform |
|---|---|
| The `backend` job starts SQL Server as a service container and waits for it with a bounded loop before the tests | The `backend` job starts Supabase as a service container and waits for it the same way, before the integration suite |
| The health check of the service container is a TCP port check and not a call to `sqlcmd` | The same: the check does not depend on a path that changes between versions |
| The configuration comes from `.env.example` and the variables of the test step are declared inside the step | The same, with `backend/.env.example` |
| A diagnostic step with `if: failure()` and a timeout on every command | The same, and it prints the logs of the API and of the containers |
| The `frontend` job runs the type check, the analysis and the build, with the npm cache of the runner | The same, and it also runs `npm run verify:design` and `npm run test` |
| The Docker job filters by paths, so a change in a test does not rebuild the image | The same, with `backend/Dockerfile`, `backend/pyproject.toml` and `backend/uv.lock` |
| The build uses the cache of GitHub Actions and does not publish | The same; the publication belongs to the release |
| The release runs from a tag, raises the stack, checks liveness, readiness and sign-in, and shuts the stack down in every case | The same, with the smoke tests against the deployed alias of this platform |
| The deployment declares an environment per target, so production requires an approval | The same, with the preview and the production of the hosting provider |
| The deploy step shows the version and the changes since the last production deployment | The same |

**What does not transfer.** The reference deploys to a server with Docker Compose; this platform
deploys to a serverless platform and to a managed database. Its `deploy.yml` is therefore a
template and not a direct port: the smoke tests, the approval pattern and the bounded waits are
the parts that travel.

> The reference writes its workflow comments in its own language. Anything that is ported to
> this repository is written in English (AGENTS.md 2.4).

---

## Gate 17 — Dependency and supply-chain security

> **Covered already in Phase 1:** Gate 11 (the dependencies are exactly pinned and match the
> installed versions), Gate 14 (the environment is reproducible from `uv sync` and `npm ci`).

- [x] The Python dependencies are locked in a committed file — verified on 2026-12-06:
      `backend/uv.lock` exists and is tracked
- [x] The frontend dependencies are locked in a committed file — verified on 2026-12-06:
      `frontend/package-lock.json` exists and is tracked
- [ ] A vulnerability scan runs in the pipeline (`pip-audit` and `npm audit`) and a high or
      critical finding blocks the merge
- [ ] The scan result is attached to the pull request, including the accepted exceptions and
      the reason for each one
- [ ] The pinned versions are re-verified against the official registries whenever the project
      is resumed, and any change is recorded as an ADR before the code changes
- [ ] No dependency is installed from a URL or a git reference at install time
- [ ] A software bill of materials is generated for each release
- [ ] The licences of the direct dependencies are compatible with a commercial use of the
      platform, and the inventory is recorded in `docs/`
- [ ] The pinned transitive tree contains no package with a known unpatched advisory, with
      the scan as evidence
- [ ] The `postinstall` script of `frontend/package.json` performs no network call and no
      install-time execution beyond its documented message
- [ ] The build does not fetch anything from the network at build time, so the build is
      reproducible offline
- [ ] The history of the repository is scanned for secrets, so a key that was committed and
      later removed is still found
- [ ] The token of the pipeline declares the minimum permissions, and it is read-only in the
      pull requests
- [ ] The licence of each model of the catalogue allows the commercial use of the platform,
      and the inventory is recorded; the models are the supply chain of this product, and the
      detail is in Gate 28

---

## Gate 18 — Application security hardening

> **Covered already in Phase 1:** Gate 2 (JWKS token validation, the `exp`, `aud` and issuer
> checks, no `service_role` in end-user requests, no hash or internal column in a response),
> Gate 3.1 (the permission is checked in the use case, 403 and 404 are distinguished), Gate 3.4
> (private buckets, a signed URL of one hour, no base64 in the database), Gate 5 (one error
> envelope with a machine-readable code).

- [ ] The frontend and the API answer with the security headers `Content-Security-Policy`,
      `Strict-Transport-Security`, `X-Content-Type-Options`, `Referrer-Policy` and
      `Permissions-Policy` — **current state: no header is configured.** `backend/vercel.json`
      declares only the functions and the rewrites
- [ ] The content security policy allows no inline script, or every exception is justified and
      recorded
- [ ] The responses that carry data send `Cache-Control: no-store`
- [ ] The allowed CORS methods and headers are limited to the ones the application uses —
      **current state: the configuration allows every method and every header**
      (`backend/app/main.py`, the `CORSMiddleware` registration)
- [ ] A rate limit protects the sign-in, the document registration and the analysis endpoints;
      the limit and the window are `[PENDING]` (Annex B) and the rejection is 429 with the
      standard envelope
- [ ] Repeated failed sign-ins are throttled, and the lockout policy is `[PENDING]`
      (Annex B)
- [ ] Every response carries a correlation identifier, and the same identifier appears in the
      logs of that request
- [ ] The correlation identifier is generated by the server, and a client-supplied one is
      accepted only after validation
- [ ] The password policy of the identity provider is defined and enforced; the values are
      `[PENDING]` (Annex B)
- [ ] Multi-factor authentication is available to administrators, or its absence is recorded
      as an accepted risk in `docs/PENDING-DECISIONS.md`
- [ ] The session lifetime and the refresh behaviour are defined; the refresh token is
      rotated by the provider, and a revoked session is rejected on the next request (the
      rejection is covered by Phase 1 Gate 2)
- [ ] The secrets have been rotated at least once and the rotation procedure is documented:
      the Supabase service key, the SMTP password and the model-provider key when it is
      enabled
- [ ] No endpoint prints a secret, including the health and configuration probes
- [ ] Every privileged operation is recorded in the audit log with its actor, its action, its
      target and its outcome, and the log cannot be modified by a user (the record of the
      successful case is covered by Phase 1 Gate 3.3)
- [ ] A privileged operation that **fails** is also recorded, with the technical reason and
      without the payload
- [ ] The application never uses a database password at runtime: it speaks PostgREST, and the
      migration path is a separate credential (the constraint is covered by Phase 1 Gate 11)
- [ ] Every value that reaches a filter or a query is parameterized; no user value is
      interpolated into SQL or into a PostgREST filter
- [ ] The body size cap is enforced by the server and not only by the client
- [ ] The startup refuses to run in production with an empty `CORS_ORIGINS`
- [ ] The request validation rejects unknown fields instead of ignoring them
- [ ] The file validation compares the declared MIME type with the magic bytes, and the two
      must agree
- [ ] The lifetime of the signed URL is configurable and bounded by a maximum; today it is a
      constant of one hour
- [ ] Every route that the production server exposes is described in the OpenAPI contract
- [ ] The storage key cannot be traversed: it is built from server-side identifiers, and the
      name of the file is not part of it
- [ ] The repository is private, or its public nature is an accepted risk recorded with its
      reason — **current state: the repository is public** (`gh api` reports
      `"private": false`)

---

## Gate 19 — Observability and operations

> **Covered already in Phase 1:** Gate 9 (`/health` and `/ready`), Gate 11 (the process is
> stateless and holds no connection between requests), Gate 2 and Gate 10 (no document content
> in the logs).

- [ ] The production logs are structured (one JSON object per event) with the correlation
      identifier, the route, the method, the status and the duration — **current state: the
      logs are plain text** (`logging.basicConfig` with a text format in
      `backend/app/main.py`)
- [ ] The log level can be raised without a redeployment; the value comes from `LOG_LEVEL`,
      so this item is satisfied by the configuration and only needs a recorded procedure
- [ ] The logs never contain document content, extracted text, tokens or credentials
- [ ] The metrics cover the business and not only the process: documents analysed, analyses
      completed, findings created, active organizations
- [ ] The metrics never contain document content, nor an identifier that identifies a
      document
- [ ] Every request is timed, and the duration appears in the log of that request; the
      `AuditContextMiddleware` is the place to add it
- [ ] One correlation identifier connects the browser, the API and the database calls of a
      single operation
- [ ] An error tracker is configured for the production deployment, or its absence is
      recorded as an accepted risk in `docs/PENDING-DECISIONS.md`
- [ ] The alert set is defined: the API is unavailable, the readiness probe fails, the
      database latency passes the threshold, and the storage bucket approaches its limit
- [ ] Every alert names its destination and links to its runbook
- [ ] The availability of the production alias is measured from outside the network that
      serves it, not from the same host
- [ ] The retention of the platform logs and of the audit log is defined; the audit log keeps
      a longer retention, and the value is `[PENDING]` (Annex B)
- [ ] The growth of the audit log is bounded: today it grows without limit, so a retention or
      partitioning strategy is decided
- [ ] The operational runbook exists and covers the target check, the credentials, the backup
      gate, the reset, the seeders, the verification and the cleanup — **verified on
      2026-12-06: `docs/CLOUD-DATABASE-OPERATIONS.md`**
- [ ] The incident process states who declares an incident, who communicates it, and when the
      postmortem is written
- [ ] A postmortem template exists

---

## Gate 20 — Performance and capacity

> **Covered already in Phase 1:** Gate 4 (the analysis does not run inside an HTTP request,
> the writes are batched), Gate 5 (the pagination is capped and clamped), Gate 6 (the progress
> is per fragment), Gate 9 (the list returns its pagination metadata).

- [ ] The response time of the API is measured under the expected load and the objective is
      met; the load script is `backend/scripts/load_test_api.py` (in progress on 2026-12-06)
- [ ] The duration of each function is declared per route in `backend/vercel.json` and the
      longest route fits the platform limit; today every route declares 60 seconds
- [ ] No list endpoint returns an unbounded collection
- [ ] Every query that filters or orders by a column has an index, and the advisor is the
      recurring check (Phase 1 Gate 1 covers the foreign keys)
- [ ] The frontend bundle has a size budget that the build enforces; today no budget exists
- [ ] The bundle does not contain the model weights; the weights are downloaded at runtime and
      kept in the browser cache
- [ ] The initial download of 1,5 to 3 GB is communicated before it starts (the consent
      dialog is covered by Phase 1 Gate 7)
- [ ] The server cost per analysed document is known: the analysis runs in the browser, so the
      marginal cost is the storage and the API call
- [ ] The capacity limits of the free profile (a bucket of 1 GB, two emails per hour) are
      monitored and not assumed; the check is still pending in Phase 1 Gate 11
- [ ] A real file of 100 pages and 30 to 50 MB is uploaded through the real flow, not only
      through a unit test; the check is still pending in Phase 1 Gate 3.4
- [ ] The behaviour of the product is defined when the browser cannot run the model: the
      coverage of the hardware requirement is 88,6 % of the browsers, and the remaining users
      receive an explicit message instead of a failure in the middle of the analysis
- [ ] The expected duration of the analysis is shown before it starts, with the number of
      pages and the device in mind; the detail is in Gate 28
- [ ] The download of the model does not block the interface, and its progress is visible
- [ ] The storage of an organization grows with its use, and the growth is measured per
      organization so that one organization cannot consume the capacity of the others
- [ ] Every list is **complete**: no view loads a fixed page of one hundred records and
      filters it in memory. **Current state: the risks view requests the documents with a
      fixed size of one hundred and searches the loaded subset in memory**
      (`frontend/src/views/RisksView.vue`), so a pentest that is not in the first page is
      invisible and a search never reaches it

---

## Gate 21 — Resilience, backup and disaster recovery

> **Covered already in Phase 1:** Gate 3.4 (deleting a document also deletes its stored file),
> Gate 11 (the database timeout answers 503 with a domain error instead of an unhandled
> exception), Gate 3.2 (an interrupted job releases the document).

- [ ] The recovery point objective and the recovery time objective are defined; both are
      `[PENDING]` (Annex B)
- [ ] A backup is taken before every destructive operation, and the procedure is in
      `docs/CLOUD-DATABASE-OPERATIONS.md`, section 3
- [ ] A restore has been **rehearsed**: a backup was restored into a scratch project and the
      data was compared. A dump that was never restored is not a backup
- [ ] The backup covers the schema, the data, the Storage objects and the Auth accounts; a
      database dump alone covers only the first two
- [ ] The Storage objects are backed up separately from the database
- [ ] A backup schedule exists for the production project, or the absence of a schedule is
      recorded as an accepted risk (today the platform runs on a free profile)
- [ ] The audit log is included in the backup
- [ ] The product degrades instead of breaking when a dependency fails: the analysis
      continues in the browser and the API answers 503 with the standard envelope. The API
      side is implemented; the behaviour of the interface is still to be verified
- [ ] The transient failures of the database call are retried with a backoff; **current
      state: there is no retry** in `backend/app/adapters/supabase/client.py`
- [ ] The deployment can be rolled back to the previous version without needing a migration
      that is not reversible
- [ ] Every migration is reversible, or it states in the file that it is not
- [ ] The migration history of the remote project is compared with the local folder before
      every deployment (the procedure is in `docs/CLOUD-DATABASE-OPERATIONS.md`, section 3)

---

## Gate 22 — Data governance and compliance

> **Covered already in Phase 1:** Gate 1 (RLS and isolation by organization on every table
> that holds user data), Gate 3.4 (the file is private and is deleted with the document),
> Gate 13.1 (the history is append-only), Gate 13.4 (the export is authenticated and limited
> by RLS).

- [ ] The retention of the documents, the analyses and the stored files is defined and
      enforced; the value is `[PENDING]` (Annex B)
- [ ] The deletion of a report removes the PDF responses of the `responses` bucket; the
      implementation is in progress on the branch (ADR-57)
- [ ] A subject can obtain a copy of their own data; the endpoint and its scope are
      `[PENDING]` (Annex B)
- [ ] The audit log cannot be edited by a user and outlives the operational logs
- [ ] The encryption at rest is provided by the platform, and TLS is enforced on every
      endpoint; this is recorded explicitly in the documentation
- [ ] The keys and their rotation are documented in `docs/STARTUP.md`
- [ ] The scope of compliance (for example a certification, a regulation, or a sector rule)
      is a customer decision and is `[PENDING]`; this checklist does not claim it
- [ ] The list of processors and subprocessors is written down (the database and identity
      provider, the hosting provider, the email provider, and the model provider when it is
      enabled)
- [ ] The consent for the archive is explicit in the interface, and it states where the file
      is stored and for how long
- [ ] The data of an organization is isolated in the database **and** in the storage bucket,
      including the stored objects
- [ ] The export of the data is documented as a read-only export and not as a backup (ADR-62)
- [ ] The region where the data is stored is written down, and it is checked against the
      requirement of the customer — **current state: the cloud project is in West US
      (Oregon)**, and a customer with a local residency requirement is not served there
- [ ] The procedure of notification of a breach is defined: who is notified, within what
      time, and with what
- [ ] The agreement of processing of the data is written, and it names the processors
- [ ] The audit log can be exported for an external auditor, in a format that is readable
      without the application
- [ ] The audit trail has a **read path**: an endpoint and a screen for the holders of
      `audit_log.view`. **Current state: the trail is written**
      (`backend/app/adapters/supabase/audit.py`) and the permission exists in the matrix, but
      the application has no way to read it
- [ ] The deliverability of the email is verified: the sending domain publishes SPF, DKIM and
      DMARC, so a credential does not arrive in the spam folder

---

## Gate 23 — Accessibility and inclusive design

> **Covered already in Phase 1:** Gate 7 (the contrast of both modes is verified by
> `npm run verify:design`, the focus is visible, the theme is applied before rendering).

- [ ] The interface meets WCAG 2.2 level AA, verified by an automated audit on the main
      screens
- [ ] The automated audit runs in the pipeline, or its report is attached to the pull request
- [ ] The whole flow (sign in, upload, analysis, results, risks, templates, users) is
      navigable with the keyboard alone
- [ ] The focus order follows the visual order, and the focus returns to the trigger when a
      dialog closes
- [ ] The status messages (progress, errors, results) are announced to a screen reader
- [ ] The tables and the charts have a textual alternative
- [ ] The rendered pages, and not only the tokens, are verified for contrast in both modes
- [ ] The 375 px and 768 px viewports are verified for every screen as a recurring check, not
      only when a view changes
- [ ] The interface declares the language of the document and honors the reduced-motion
      preference
- [ ] The states of error and of "without permission" are reachable with the keyboard, and
      they are announced to a screen reader
- [ ] The message of an error is associated with the element that caused it, and it does not
      replace the content of the screen

---

## Gate 24 — Quality engineering

> **Covered already in Phase 1:** Gate 8 (the unit and integration suites exist), Gate 9 (the
> contract snapshot), Gate 14 (the whole toolchain passes).

- [ ] The backend has a coverage floor that the pipeline enforces; today no threshold is
      configured
- [ ] The frontend has a coverage floor as well
- [ ] A mutation test on the domain rules proves that the tests detect a broken rule; the
      manual check for the reserved field names is the current practice
- [ ] The end-to-end flow (sign in, upload, analyse, consult, delete) is covered by a browser
      test; **current state: no end-to-end framework is installed** in `frontend/`
- [ ] The contract between the frontend and the backend is verified in the pipeline, not only
      on a workstation
- [ ] The schema drift is detected in the pipeline: the migrations are applied to an empty
      database and the result is compared with the production catalog
- [ ] The tests do not depend on each other's order, and the integration suite can run in
      parallel
- [ ] The fixtures are synthetic: no real document, credential or personal data is committed
- [ ] A performance regression is detected automatically, and not only by a load test that a
      person runs by hand
- [ ] The new tests of the pending-gates pass are kept: the lifecycle, the injection suite
      with explicit cleanup assertions, the concurrency suite, the logging privacy test and
      the DTO test of the job use case

---

## Gate 25 — Environment and configuration governance

> **Covered already in Phase 1:** Gate 2 (the startup fails when a variable is missing), Gate
> 11 (the production variables live in the provider), Gate 14 (each side has a versioned
> `.env.example`).

- [ ] There are three environments (local, staging, production) that run the same migrations
      and the same code; **current state: staging does not exist**
- [ ] No environment variable is read outside `app/config.py`
- [ ] The production secrets are never downloaded to a workstation; the provider returns them
      masked
- [ ] The feature flags, if any, have an owner and an expiry date
- [ ] The free-profile limits that apply to production (the bucket, the email quota, the
      inactivity pause) are written in the runbook with the action to take when they are
      reached
- [ ] A change of environment variable is documented in the release notes, because the
      startup fails when a variable is missing
- [ ] The demo data does not contaminate the tenant of production: the seeders declare the
      environment they may write in, and the template scripts refuse a target that is not a
      local stack or a demonstration organization. This was necessary on 2026-12-03, when the
      templates of the demonstration had to be repaired in the cloud
- [ ] There is a procedure to remove the demo data of a tenant, and it is rehearsed

---

## Gate 26 — Documentation and handover

> **Covered already in Phase 1:** Gate 0 (the required documents are read and consulted),
> Gate 15 (every ADR has a date and a rationale, the documentation checker reports nothing),
> Gate 12 (a provider change does not change the use cases).

- [ ] The onboarding of a new developer is documented: the environment, the commands, and the
      first change to make
- [ ] The deprecation policy is defined: how a version is retired and how long the notice
      lasts
- [ ] The transfer of ownership to a support team is documented: what is monitored, what is
      escalated, and what the first response is
- [ ] The operations runbook is rehearsed by someone who did not write it
- [ ] The document that lists the open proposals is kept current with the decisions that
      close them
- [ ] Every new architectural decision of this phase has an ADR with its date, its
      alternatives and its consequences
- [ ] The version of the API is declared, and a change that breaks the contract is a new
      version and not a silent change
- [ ] The deprecation of a version of the contract states the notice and the date, and the
      affected clients are identified
- [ ] The procedure of a support window, of a maintenance window and of a freeze of changes
      is written

---

## Gate 27 — Multi-tenancy at scale

> **Covered already in Phase 1:** Gate 1 (row level security and isolation by organization on
> every table that holds user data), Gate 3.1 (403 and 404 are distinguished), Gate 3.4 (the
> objects of the bucket are isolated by organization), Gate 13.4 (the export is limited by the
> visibility of the user).

- [ ] One organization cannot reach the data of another one through **any** route: the list,
      the detail, the export, the report, the job, the template and the stored object. The
      isolation is verified for each of them, and not only for the documents
- [ ] The access of a deactivated user ends within a **bounded window**, and that window is
      written down — **current state: the deactivation applies a ban**
      (`backend/app/adapters/supabase/admin.py:138`), and an access token that was already
      issued stays valid until it expires
- [ ] The deactivation revokes the refresh tokens of the user, so the session cannot be
      extended after the fact
- [ ] The removal of a user from an organization ends the access to the data of that
      organization, and the removal is recorded in the audit log
- [ ] An organization is created and configured without the intervention of an engineer: the
      administrator creates it, assigns the roles and activates the templates
- [ ] A quota exists per organization for the documents, the storage, the analyses and the
      exports, and it is enforced with a clear error instead of a failure of the provider
- [ ] The rate limit is per organization and per user, so one organization cannot consume the
      capacity of the others (a noisy neighbour)
- [ ] The migration of an organization to another one, and the removal of one, do not leave
      rows that no organization owns
- [ ] The tests of isolation run with two organizations **at the same time**, and not only in
      sequence

---

## Gate 28 — The local engine and the supply chain of the model

> The analysis runs in the browser with a model that the user downloads at runtime. For an
> enterprise, that download is a supply chain: it comes from the network, it has a licence,
> and it lands on the device of the user. **Current state:** the frontend declares no
> `modelURL`, no `revision` and no checksum; the catalogue of the weights comes from the
> installed library.

- [ ] The version of the model is pinned: the catalogue names the exact model and its
      revision, and an update of the library does not silently change the model that is
      downloaded
- [ ] The integrity of the downloaded weights is verified before they are used, and not only
      by the transport
- [ ] The catalogue states the licence of each model, and that licence allows the commercial
      use of the platform
- [ ] The customer can serve the weights from its own infrastructure, for an environment
      without internet access or with a policy that forbids a public download; the endpoints
      are configurable and not hard-coded
- [ ] The free space of the device is verified before the download starts, and the interface
      explains the size and the time
- [ ] The expected duration of the analysis is shown before it starts, depending on the device
      and on the number of pages
- [ ] The behaviour on a device that is too slow is defined and communicated, instead of
      leaving the user waiting for hours
- [ ] The model is stored somewhere the user can clear, and the interface says how
- [ ] The browser is treated as a trust boundary: the interface states what the browser does
      with the document and what it never does
- [ ] The decision of enabling a hosted engine remains an ADR that states what leaves the
      device, and it is never enabled silently (ADR-23, ADR-63 and ADR-66)

---

## Gate 29 — Language, locale and time

> **Current state:** the interface is in English; the format of the date is written with
> `en-US` in several views and without a locale in others; the dates are rendered in UTC on
> purpose, so that the day does not shift. There is no configuration of the locale and there
> is no time zone of the organization.

- [ ] The language of the interface is decided and documented, and it is not a constant
      repeated across the components
- [ ] The format of the date, the time and the number follows the locale of the reader and
      not a fixed `en-US`
- [ ] The time zone of the organization is defined: the instants are stored in UTC and
      rendered in that time zone
- [ ] The target date of a vulnerability and the date of a follow-up keep the day for the
      reader, without shifting it
- [ ] The exported report and the email use the same format as the interface, so a value does
      not change when it leaves the application
- [ ] The text of the email is translated with the rest of the interface, and the subject
      stays fixed per report type (ADR-87)
- [ ] The identifier of the locale is declared in the document, and the direction of the
      text is handled when a language that is read from right to left is added
- [ ] The messages of the API carry a code and not a sentence, so the client can translate
      them; the envelope already carries `errors[].code` (Gate 5)
- [ ] The tests of the date do not depend on the time zone of the machine that runs them,
      and the suite gives the same result in any zone
- [ ] The precision of the numbers of the exports does not depend on the locale of the
      reader

---

## Gate 30 — Session and navigation experience

> **Covered already in Phase 1:** Gate 2 (the token is validated and a revoked token is
> rejected on the next request), Gate 7 (the theme is applied before the application mounts).
> The guard of the router restores the session before it decides, sends an anonymous visitor
> to the sign-in carrying the intended route, sends a user who must change the credential to
> that page, and returns a user without a permission to the home.
>
> **Current state:** the guard returns early for any public route, so `/login` shows the
> form even when a valid session is already open.

- [ ] Opening a public route with a session already active sends the user to the home
      instead of showing the sign-in — **current state: the guard returns early for every
      public route**, so `/login` renders the form with an open session
- [ ] The restore of the session happens before the decision, so a reload does not flash the
      sign-in screen
- [ ] After signing in, the user lands on the route they intended, and not always on the
      home
- [ ] The token never travels in the URL, and the address of the sign-in carries no
      credential
- [ ] Signing out clears the session, the permissions and the cached data of the stores, and
      it returns to a public route
- [ ] A session that expires while the user works returns to the sign-in with a message that
      explains it, and it does not discard the work in progress
- [ ] A change of session in one tab is reflected in the other tabs, without a reload
- [ ] The history of the browser is not polluted: the sign-in and the sign-out do not leave
      entries that the back button replays
- [ ] A user who lacks a permission sees an explicit message instead of a silent redirect to
      the home
- [ ] A route that requires a credential change cannot be skipped, and the change returns to
      the route that was intended
- [ ] A deep link to a document of another organization answers 404 and shows the state of
      "not found", not a blank screen

---

## Gate 31 — Error experience and interface states

> **Covered already in Phase 1:** Gate 5 (one envelope, with a machine-readable code), Gate 7
> (the notice component states that an error is never shown only as a toast), Gate 23 (the
> status messages are announced).
>
> **Current state:** the views show their own errors with the notice component, and there is
> **no global handler**: an exception while a component renders leaves a blank screen, and a
> dynamic import that fails leaves the application stuck.

- [ ] A global error handler exists: an exception that no view handles shows a recoverable
      screen instead of a blank one, and it offers to reload
- [ ] A promise that is rejected without a handler is captured and shown in the same way
- [ ] A dynamic import that fails (a new deployment invalidates the chunk that the browser
      had cached) is detected and offers a reload; **current state: the routes are lazy, so
      this failure mode exists**
- [ ] The error of the API is translated into a message per code, and the code is never shown
      raw to the user
- [ ] The interface never shows a stack trace, the raw JSON of a response, an SQL error or an
      identifier of an internal column
- [ ] Every error that the user cannot solve alone offers the action that solves it: retry,
      sign in again, or ask the administrator
- [ ] A failure carries the identifier of the request, so the support team can find it in the
      logs
- [ ] The states of the interface are an explicit inventory: empty, no results with a filter
      applied, loading, error, without permission, session expired, without connection and
      partial data
- [ ] The same state is drawn with the same component in every view, and no view
      re-implements its own notice
- [ ] A state of error is never only a toast, and a toast never carries information that only
      exists for a few seconds
- [ ] A destructive action asks for confirmation and names what is going to be deleted
- [ ] A successful action gives a feedback that says what happened, and it never fails
      silently
- [ ] The states of the interface exist in both modes, and the verification of the design
      rules covers them
- [ ] A visual regression is detected in the pipeline with a comparison of screenshots, so a
      change that breaks the design does not reach production
- [ ] The failure of the analysis (the engine, the model, the device) has its own message and
      not the generic one of the API

---

## Annex A — Open items carried over from Phase 1

> The Phase 1 checklist still holds items that are not closed. They are listed here so the
> two phases are read together. The state below was observed on 2026-12-06 on the branch
> `feat/verification-gates-pending`: five commits are published (the deletion of the PDF
> responses, the 503 on a database timeout, ADR-87 and the storage audit) and the rest of the
> work is still in the working tree, uncommitted.

| Phase 1 gate | Item | State on 2026-12-06 |
|---|---|---|
| Gate 2 | The logs contain neither document content nor extracted text | Test written, uncommitted |
| Gate 3.4 | A 100-page PDF uploads successfully | Pending: needs a real 30 to 50 MB file |
| Gate 4 | Every use case returns a DTO | The job use case is being changed; the change is uncommitted |
| Gate 6 | No LLM call leaves the controlled environment | The boundary test is being written; uncommitted |
| Gate 7 | Without WebGPU the interface says so explicitly | Component written, uncommitted |
| Gate 7 | The ETL and the LLM run in a Web Worker | The worker exists; the change is uncommitted |
| Gate 7 | The reusable components of the design system exist | Partial: the inventory continues with each story |
| Gate 8 | A complete lifecycle test covers create to delete | Test written, uncommitted |
| Gate 8 | The injection suite causes no 500 and destroys no data | Test written, uncommitted |
| Gate 8 | The cleanup assertions are explicit | Test written, uncommitted |
| Gate 8 | The concurrency suite causes no lost writes | Test written, uncommitted |
| Gate 10 | The extracted text appears in no log, trace or metric | Test written, uncommitted |
| Gate 11 | The API answers in under 300 seconds under load | The load script is being written; uncommitted |
| Gate 11 | The cloud project is not paused for inactivity | Checkable against the cloud; not yet recorded |
| Gate 11 | The 50 MB limit was tested with a real 100-page PDF | Pending, as in Gate 3.4 |
| Gate 11 | The usage of the 1 GB bucket is monitored | The audit commit exists; the monitoring does not |
| Gate 13.1 | The PDF responses are associated with a vulnerability and a test | Partial: it still needs to run with the integration variables |
| Gate 13.1 | Deleting a report deletes its PDF response objects | Implemented in the branch, to be verified |
| Gate 13.5 | The reusable templates have a documented scope and permissions | Decided in ADR-87; the management interface remains a proposal |
| Gate 13.5 | Deleting a report removes its PDF responses from the bucket | Implemented in the branch, to be verified |
| Gate 13.4 | The JSON export is restorable | Deferred by ADR-62: it is an export, not a backup |

---

## Annex B — Decisions that only the customer can make

> These items are marked `[PENDING]` above. They are not gaps in the implementation: they are
> values that the project cannot invent. Each one belongs in `docs/PENDING-DECISIONS.md` with
> its impact and its assumption.

| Decision | Value | Where it applies |
|---|---|---|
| Availability objective and the measurement window | `[PENDING]` | Gate 19, Gate 21 |
| Recovery point objective and recovery time objective | `[PENDING]` | Gate 21 |
| Retention of the documents, the analyses and the files | `[PENDING]` | Gate 22, Gate 19 |
| Retention of the audit log against the operational logs | `[PENDING]` | Gate 19, Gate 22 |
| Rate limits and the lockout policy of the sign-in | `[PENDING]` | Gate 18 |
| Password policy and the use of multi-factor authentication | `[PENDING]` | Gate 18 |
| Scope of the compliance (certification, regulation, sector rule) | `[PENDING]` | Gate 22 |
| Existence and budget of a staging environment | `[PENDING]` | Gate 25 |
| The deliverable of the data export for a subject | `[PENDING]` | Gate 22 |
| The budget and the calendar of the project | `[PENDING]` | Annex A, Phase 1 |
| The region of the data and the residency requirement of the customer | `[PENDING]` | Gate 22 |
| The procedure of notification of a breach | `[PENDING]` | Gate 22 |
| The language of the interface and the time zone of the organization | `[PENDING]` | Gate 29 |
| The maximum window between a deactivation and the loss of access | `[PENDING]` | Gate 27 |
| The quota of documents, storage and analyses per organization | `[PENDING]` | Gate 27 |
| The option of serving the weights of the model internally | `[PENDING]` | Gate 28 |

---

## Annex C — How to close an item in this phase

1. **Produce the evidence first.** A command that runs, a test that fails when the behaviour
   is wrong, a document that names the decision.
2. **Write the evidence on the same line as the box**, with the path and the line number or
   the exact command and its result, exactly as Phase 1 does.
3. **A new decision becomes an ADR** in `docs/ARCHITECTURE.md`, with its date, its
   alternatives and its consequences, and the proposal it closes is updated in
   `docs/PENDING-DECISIONS.md` in the same work unit.
4. **A gate is not implemented; it is verified.** Marking a box because the code exists is the
   failure mode this file exists to prevent.
5. **A gate that cannot be verified yet stays open** with the reason next to it. An open gate
   with a reason is information; a closed gate without evidence is a false claim.
