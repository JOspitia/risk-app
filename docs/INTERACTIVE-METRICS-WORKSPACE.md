# Interactive metrics workspace — implementation proposal

> **Status:** `[DECIDED]` and **implemented** (ADR-88, 2026-12-07; **amended by
> ADR-90**, 2026-12-07). The workspace exists: the aggregate is `public.risk_metrics`
> (migration 045, amended by migration 046 with the filters of the widget), the rows
> behind a number are `public.risk_metric_rows` (migration 046), the layout lives in
> `public.dashboard_layouts`, and the endpoints are `POST /api/v1/dashboard/metrics`,
> `POST /api/v1/dashboard/widgets/data`, `GET` and `PUT /api/v1/dashboard/layout`, and
> `POST /api/v1/dashboard/layout/reset`.
> **The units of ADR-90 (S8 to S14) are implemented as well:** the rules of the widget
> (`backend/app/domain/services/report_rules.py`), the filters and the underlying data
> (migration 046), the catalog of the nine chart types and the three palettes
> (`frontend/src/shared/charts.ts` and `MetricChart.vue`), the WYSIWYG canvas
> (`AnalyticsTemplate.vue` with `MetricWidget.vue`), the inspector and the toolbar
> (`ReportInspector.vue`, `ReportToolbar.vue`) with the table of the underlying data
> (`ReportDataTable.vue`), and the home that consumes the template
> (`frontend/src/views/HomeView.vue`).
> This document keeps the proposal as it was written, with the places where the
> implementation differs from it marked, so the reason of every decision stays readable.
>
> **What ADR-93 changed (2026-12-07):** the drill-down opens the rows of **the group
> that was pressed**, not the rows of the whole widget: `public.risk_metric_rows`
> (migration 047) takes the dimension and the group, and keeps only the rows of that
> group. The table of the underlying data no longer shows the key of the finding.

> **What ADR-92 changed (2026-12-07):** the board no longer opens with the four
> indicators. It opens with **one chart over the whole width of the canvas** — the open
> findings by age, drawn as an **area** — and **two charts at half the width** below it,
> the open findings by status and by service; the four indicators and the other chart
> types follow. The catalog gained the **area** type, so it holds nine chart types.
>
> **What ADR-91 changed (2026-12-07):** the default layout of the proposal is no longer the
> four indicators and two generic groupings. The board a user sees before configuring
> anything is the four indicators plus **one widget of every chart type**, and a layout
> accepts **twelve widgets** instead of eight. The attention list stays below it.
>
> **What ADR-90 changed:** the configure mode is no longer the dialog of section 4.3.
> The customer asked for the studio of Freshservice Analytics, so the template became a
> **WYSIWYG canvas** (section 4.3), the widget carries a **visual** and **filters**
> (section 4.1), and the interaction is analytic: the drill-down and the underlying
> data (section 5.2).
>
> **Reference:** the dashboard model of **Freshservice** (the ITSM service desk of
> Freshworks). Section 1 says what that model is and, more importantly, what of it
> transfers to this platform and what does not.
>
> **Written:** 2026-12-07.

---

## 1. The reference: Freshservice, and what of it transfers

Freshservice is a service-desk product: agents work a queue of **incidents** and
**service requests**, each with an **SLA** and an escalation path; a **catalog** of
requestable services; a **CMDB** of assets; a **change and release** process; and a
**dashboard** whose widgets can be scoped, filtered and saved per agent.

The transferable idea is **not** the ticketing domain. It is the dashboard model:

| Freshservice | The transferable idea |
|---|---|
| A dashboard of widgets | A home made of **widgets**, each with its own metric and scope, instead of a fixed row of counters |
| A widget with a scope | A widget answers a question **about a chosen slice**: "open in *my* services, *this* quarter" |
| Per-agent saved views | A layout **the user configures and keeps**, per user, not a layout the product imposes on everyone |
| Agent-specific filters (team, group, priority) | Filters over the dimensions the domain actually has: service, version, status, assignee, target-date window |
| The requester portal | *(not transferable)* — this platform has no requester role |

What does **not** transfer, and must not be copied: tickets, SLA policies, escalation
ladders, the CMDB, the change and release process, the agent workspace. This platform
analyses documents and manages the findings that come out of them; it is not a service
desk, and a metric built on ITSM vocabulary would answer questions nobody asks here.

---

### 1.1 Beyond the dashboard: from a metric to the work it represents

**Recommendation `[PROPOSED]`: start with personal saved views in All vulnerabilities (`/risks`).** The home answers “what needs attention?” and already lets users inspect the rows behind a chart. A saved view answers “which findings should I work on again today?” without rebuilding the same filters. Keep the analytics canvas and attention list unchanged; reuse the existing findings and detail flow rather than creating a second inbox.

| Freshservice pattern | Risk-app adaptation | Timing |
|---|---|---|
| [Saved ticket views](https://support.freshservice.com/support/solutions/articles/154774-filtering-tickets-using-views) | Save a named, personal set of finding filters. For example, save a report search together with the existing finding-status filter. | **Start here.** It adds a repeatable daily workflow without changing finding states or ownership. |
| [Due times and SLA policies](https://support.freshservice.com/support/solutions/articles/156457-defining-your-default-sla-policy) | Use existing due dates to distinguish overdue findings from findings without a date. If the queue proves useful, consider one in-app reminder before a due date. | **Later.** No SLA engine, business-hours calendar, or escalation hierarchy. Reminder timing and recipients are `[OPEN]`. |
| [Event, condition, action workflows](https://support.freshservice.com/support/solutions/articles/50000011845-manage-workflows-for-service-desk) | When an authorized user opens an unassigned finding, suggest its report's primary owner for review if that person is eligible. The user confirms through the existing management action; nothing is assigned automatically. | **Later.** Validate whether unassigned findings are a recurring problem before adding routing rules or a workflow builder. |

### 1.2 Implementation checklist — personal saved views `[PROPOSED]`

**Approved first slice:** Save and reopen the existing report search, finding search, and finding-status filters in `/risks`. Keep reports grouped by pentest and reuse the existing list and detail actions. Do not include an assignee or due-date filter, change the Home, share views, add dashboard shortcuts, or send notifications in this slice.

Follow the steps in order. The **step** describes what to implement; its **gate** describes what to verify before moving on. Gate numbers below are local to this proposal. As in the [project checklist](../CHECKLIST.md#how-to-read-the-checkboxes), mark an item `[x]` only when evidence is recorded beside it, such as a story or ADR link for a decision, or a test result against the running application for behavior. Unchecked items are pending; this section does not approve implementation or change any contract.

#### Step 0 — Define the story and scope

- [ ] **Gate 0 · Scope:** Record the user story and its acceptance criteria. Confirm that supported filters are limited to report search, finding search, and finding status.
- [ ] **Gate 0 · Decisions:** Document where personal views are stored and how changes are explicitly saved. Record an ADR if the choice changes the data model or API contract; record unresolved product decisions in [PENDING-DECISIONS.md](PENDING-DECISIONS.md).
- [ ] **Gate 0 · Performance baseline:** Before writing code, use a production build and synthetic data to measure initial load on `/risks`, time from applying representative filters to visible results, and initial load on the Home (`/`). Record the dataset size, test device and network conditions, cache state, request count, transferred bytes, and timings. Use this baseline and any existing project budgets to set regression thresholds before implementation.

#### Step 1 — Save a named filter combination

- [ ] **Gate 1 · Persistence:** Apply supported filters on `/risks`, save a named view, sign out and back in, and confirm that the name and filter criteria are still available.
- [ ] **Gate 1 · Privacy and isolation:** Verify that the view stores criteria, not finding rows or document text. With two users and two organizations, verify that one user cannot read or modify another user's personal view and that switching organizations does not expose views or findings from the previous one.

#### Step 2 — Reopen a view and work on current findings

- [ ] **Gate 2 · Live results:** Reopen a saved view after a matching finding changes. Confirm that the results reflect current data and permissions, not a snapshot. Repeat after the user loses access to a previously visible finding.
- [ ] **Gate 2 · Existing filters and empty results:** Verify that reopening a view applies the same report search, finding search, and status behavior as setting those filters manually, and keeps the active filters visible when nothing matches.
- [ ] **Gate 2 · Explicit changes:** Change filters for the current visit, leave, and reopen the saved view. Verify that temporary edits did not overwrite it. Confirm that an explicit save persists the changed criteria.

#### Step 3 — Verify the existing workflow

- [ ] **Gate 3 · Regression:** Verify that `/risks` still works without a saved view, matching findings open the existing detail flow, and the Home's analytics canvas and attention list are unchanged.

#### Step 4 — Verify application performance before closing the story

- [ ] **Gate 4 · Browser and network:** Compare initial loads of `/risks` and the Home with the baseline, and measure reopening a saved view against applying equivalent filters manually. Use the same production build settings, synthetic dataset, and test conditions. Verify that saved-view code and requests are not loaded on the Home and that opening a view does not trigger duplicate findings requests.
- [ ] **Gate 4 · API and database:** Verify that reopening a view reuses the existing authorized portfolio and findings requests with the same pagination and filter behavior, rather than adding a fetch-all request. Compare response size and request count for representative filters. Inspect database query plans only if the measurements identify a query bottleneck, and repeat the comparison after any change.
- [ ] **Gate 4 · Evidence and limits:** Attach before-and-after timings, request counts, transferred bytes, and query evidence. Resolve regressions outside the agreed thresholds before closing the story. Do not trade away current authorization, organization isolation, or pagination to meet a performance target.

#### Step 5 — Close the story with evidence

- [ ] **Gate 5 · Delivery evidence:** Run the focused saved-view tests and directly affected regressions, then record their results and the performance evidence. Keep authorization, organization isolation, and existing required merge checks blocking. Do not rerun the full repository suite during each local iteration or change CI requirements as part of this story. Update only affected project checklist items and attach evidence.

### 1.3 Deferred follow-ups

- **My overdue findings:** Defer the preset until the product defines how a finding's free-text assignee maps to an account and whether the preset includes all non-closed findings or only those in open status. This also needs portfolio-wide filters that the current grouped screen does not expose.
- **Due-date reminders:** Revisit after saved views are in use. Define the need, timing, and recipients before drafting a separate story. An SLA engine and escalation hierarchy remain out of scope.
- **Owner suggestions:** Revisit only if unassigned findings are a recurring problem. Define owner eligibility and verify that any assignment still requires explicit confirmation through the existing management action.

These follow-ups are proposals, not steps required to close personal saved views. None introduces tickets, a requester portal, or a service desk.

---

## 2. The need

Today the home (`/`, `HomeView.vue`) is the **attention inbox**: four fixed indicators
(open, overdue, pending follow-ups, active acceptances) and the list of items that need
a decision. Those four are the same for everybody, and they answer a single question:
*what requires a decision now*.

That is the right default, and it stays. But a lead with twelve services needs a
different lens: only their services, only the findings that are theirs, only the last
quarter, only the ones already past the target date by more than thirty days. Today
that answer requires leaving the home and opening `/risks` with filters by hand.

**The request:** the home shows **interactive metrics**, and the user adjusts them
dynamically — which metrics are on screen, what each one is counted over, and the
scope of the count — according to what they need to see.

The proposal is therefore not "add charts to the home". It is: **the home's indicator
block becomes a configurable workspace**, whose default layout is the four generic
indicators of ADR-79 plus two generic groupings, and whose user layout is that person's
own.

---

## 3. The conflict with a decided principle, stated up front

`docs/FRONTEND-ARCHITECTURE.md` section 11.1 and **ADR-79** decide that the home is
not a welcome screen but an attention inbox, and that it shows **no per-status
counters**, because they answer *"how many are in each state"*, not *"what do I have
to do"*.

The request asks, in effect, for per-status and per-dimension counters. Ignoring ADR-79
would be a defect; the contradiction has to be resolved on the record, not worked
around silently.

**Proposed resolution (needs an ADR that amends ADR-79):**

1. The **default layout is generic**: the four indicators of ADR-79, the open findings
   by status, and the open findings by service, followed by the attention list, in that
   order, for every user who does not configure anything. Every widget of it answers
   something that matters to anybody who uses the platform, the way the generic system
   template does: it works for an organization that never configured anything.
2. The **attention list is never replaced**. It remains the answer to *what requires a
   decision now*, in every layout. A workspace adds lenses; it does not remove the
   decision queue.
3. A **configured counter always answers a decision question**. The default scope of a
   widget is *the user's own responsibility* — the services and versions they own, and
   the findings assigned to them — not the whole organization. A counter scoped to "my
   services, pending retest, older than 30 days" answers *what do I have to do*; a
   counter scoped to "every finding in the organization, grouped by status" answers the
   census question ADR-79 rejects, and the interface does not offer it by default.
4. The **organization-wide census stays where it belongs**: `/reports` (the
   indicators and attention inbox of HU-13), which already exists for it.

With those four points, the feature is an extension of ADR-79 rather than a reversal
of it. Without them it is a reversal, and it should not be built.

---

## 4. The model

### 4.1 Widget

A widget is the unit a user arranges. **ADR-90 splits it in three parts: the data, the
visual and the interaction.**

**The data** — what is counted, and over which slice:

| Part | Meaning | Example |
|---|---|---|
| **metric** | what is counted | open findings · overdue findings · pending follow-ups · active acceptances · findings in a status · findings pending a retest · findings without an assignee |
| **dimension** | how the count is grouped | none (a single number) · status · service · service version · assignee · age bucket · target-date window |
| **scope** | which slice of the data | organization (default for the census) · **the user's own responsibility** (default for a configured widget) · a chosen service · a chosen version |
| **period** | the time window | all time · last 30 days · last quarter · last 12 months · custom |
| **threshold** | the line that turns the number into a signal | "overdue by more than 30 days" · "more than 5 open" · "none" |

**The visual** — how it is drawn: the **chart type** (one of nine: the KPI card, the
vertical bar, the horizontal bar, the stacked bar, the donut, the line, the area, the
heatmap and the summary table), the **palette** (one color, one color per category, or a
sequential scale), and the **style overrides** (the background, the opacity, the border with its
color, its width and its visible sides, the title with its text, its color and its
visibility, and the radius of the **plot area** — the card frame keeps the square
corners of the design system). The overrides are a customization of the design system,
not a second one: a value the widget does not override keeps its token.

**The interaction** — the **filters** (a fixed enumeration of fields: status, owner,
service and version), the **sort** of the buckets, the **drill-down** (a click on a mark
opens the rows of that group of the widget that was clicked, never a filter for the whole
report), and the **size** of the widget in the grid.

> **What changed from the proposal:** the widget of section 4.1 had only the five data
> parts. ADR-90 adds the visual and the interaction, because the customer asked for
> interchangeable chart types, for the customization of the look, and for filters and
> drill-down. The rules of these two parts live in
> `backend/app/domain/services/report_rules.py`, and the API validates them before the
> layout is persisted.

### 4.2 Layout

A layout is an ordered list of widgets plus the chosen scope and period. It is **per
user**: the product ships one default layout; each user can configure their own, and
their layout is what the home shows when they sign in.

The home shows the configured layout **above** the attention list, never instead of it.
A user who configures nothing sees exactly what they see today.

### 4.3 The configure mode

> **What changed from the proposal (ADR-90):** the dialog of stacked forms is
> **replaced**. The customer asked for the studio of Freshservice Analytics, so the
> home enters a **studio mode** and the editing happens on the canvas itself.

One **Customize** action on the home enters the studio mode of the template:

- The **canvas shows the grid** behind the widgets, and every widget can be selected
  with a click, dragged to be reordered, and resized. The drag is a gesture, so every
  action it offers also has a **keyboard equivalent**: the corner menu of the widget
  offers move up, move down, duplicate and delete, and the size of the widget is also
  changed with two controls. The empty cells of the studio are **cells of the same
  grid**, never a layer over it, so the guide can never be taller than the canvas and
  can never cover the block that follows it.
- The **inspector** shows the widget that is selected, in three tabs:
  **Visualizations** (the grid of the nine chart types), **Data** (the metric, the
  group by, the scope, the period, the threshold, the service, the order and the
  filters) and **Format** (the title, the background and the opacity, the border and
  the radius, the palette and the data labels). It is a **panel the user opens and
  closes**: the studio opens with the canvas at its full width, the panel opens when a
  widget is selected or from the toolbar, and its header carries a visible **Close**
  button. On a wide screen it is a fixed column of 340 px beside a canvas that takes
  the rest of the width; under the large breakpoint it is a full-width panel under the
  canvas, and it scrolls into view when it opens.
- The **toolbar** on top offers add a chart, add a KPI, the theme of the report, show
  or hide the inspector, reset the design, undo, exit without saving, and the primary
  **Done**, which is what persists the layout.
- Every change is applied **live**, on the canvas, while the choice is made.
- The **canvas follows the viewport**: four columns on a wide screen, two on a tablet,
  and one on a phone. A widget wider than the columns of the viewport takes the whole
  row, so no chart is squeezed and the screen never scrolls sideways.

---

## 5. Data and API

### 5.1 What exists today

| Resource | What it gives |
|---|---|
| `GET /api/v1/risks/summary` | `RiskSummaryDTO`: `open`, `overdue_count`, `pending_follow_ups`, `current_acceptances`, `requiring_attention`, **`by_status: dict[str,int]`**, **`by_pentest: list[PentestSummaryResource]`** |
| `GET /api/v1/risks` | the paginated list, filterable by `search`, `status`, `service`, `service_version`, `page`, `size` |
| `public.risks` | `status` (6 values), `assignee`, `target_date`, `decision`, `created_at`, `updated_at`, plus the finding fields in `data` (JSONB) |

So the two dimensions that matter most — **by status** and **by pentest** — are already
aggregated by the summary. The missing pieces are the other dimensions (service,
version, assignee, age), the **scope** (the user's own responsibility), and the
**period**.

### 5.2 The proposal

**One aggregate endpoint, bounded:**

```
POST /api/v1/dashboard/metrics
    body: { "widgets": [
        { "metric": "open|overdue|pending_follow_up|acceptance|closed|unassigned",
          "dimension": "none|status|service|service_version|assignee|age",
          "scope": "organization|mine",
          "period_days": 0|30|90|365,
          "threshold_days": 0,
          "service": null,
          "visual": { "type": "kpi|bar|bar_horizontal|bar_stacked|donut|line|heatmap|table",
                      "palette": "single|category|sequential",
                      "title": null, "show_title": true,
                      "background": null, "opacity": null,
                      "border_color": null, "border_width": null, "border_sides": [],
                      "border_radius": null, "title_color": null, "show_labels": false },
          "filters": { "status|assignee|service|service_version": ["value"] },
          "sort": "value_desc|value_asc|label_asc|label_desc",
          "width": 1..4, "height": 1..3 }
    ] }
```

```
POST /api/v1/dashboard/widgets/data
    body: { "widget": { ...the same widget... }, "limit": 1..100 }
```

> **What changed from the proposal (ADR-90):** the widget carries the visual, the
> filters, the sort and the size, and a **second endpoint** returns the rows behind a
> number. The rows come from a second database function, `public.risk_metric_rows`
> (migration 046), which applies the same isolation and the same filters as the
> aggregate, and which is **bounded**: at most one hundred rows, and the answer says
> when it was cut. The function takes the filters as a `jsonb` parameter with a **fixed
> enumeration of fields**; the values are never interpolated into the query.

> **What changed from the proposal:** the endpoint takes the **whole layout in one
> call** and answers every widget of it, instead of one call per widget. The home
> needs the value of every widget at once, and a request per widget would make the
> home wait for eight round trips. The method is `POST` because the request carries
> the batch of widgets, not a query string. The scope `service:<name>` of the
> proposal became the `service` field of the widget, and the period is a number of
> days instead of a string, so the value that reaches the database is already the
> value the count uses.

Rules the endpoint must obey, from the contracts of the project:

- **The use case checks the permission** (`documents.view`), not only the router, and it
  returns a **DTO**, never the row (`backend/app/application/dto/`).
- The response is a **bounded** aggregate: at most **20 buckets** per widget, and a
  `truncated` flag with the count of the rest. No unbounded collection is ever
  returned (Gate 5, Gate 20).
- The aggregation happens **in the database**, through a PostgREST **RPC** in the
  `public` schema (the project speaks HTTP to Postgres; there is no TCP connection to
  the database in the runtime path). The RPC is `security definer` with an explicit
  `search_path`, and it relies on the same RLS the rest of the data uses, so the
  organization isolation is not re-implemented in the query.
- Every filter value is **parameterized**; the filter set is a fixed enumeration, never
  an interpolated fragment.
- The response carries the **standard envelope** and the standard machine-readable
  error codes (`Gate 5`).
- The metrics carry **counts and metadata only**: no finding title, no description, no
  evidence, no document text. A metric is a number with a label.
- The **underlying data** is the one answer that carries the rows behind a number, and
  it carries only what the user needs to recognise them: the key, the title, the
  status, the owner, the target date, the service, the version, the severity and the
  score. The table shows the title, the status, the owner, the target date, the service
  and the score, and never the key of the finding, which is an identifier of the
  application (ADR-93). The description, the evidence and the text of the document never
  leave the database (ADR-89, and the privacy rule of `AGENTS.md`).

### 5.3 Where the layout is stored

A layout is per user, so it needs a place. Proposal: a new table, with a migration
and policies like every other table:

```
public.dashboard_layouts
    id            uuid primary key default gen_random_uuid()
    user_id       uuid not null references auth.users(id) on delete cascade
    organization_id uuid not null references public.organizations(id) on delete cascade
    name          text not null default 'default'
    layout        jsonb not null default '[]'::jsonb
    created_at    timestamptz not null default now()
    updated_at    timestamptz not null default now()
    unique (user_id, name)
```

> **What changed from the proposal:** the column `is_default` is not stored. The
> default layout is the content, not a flag: the API answers `is_default` when the
> stored widgets are the four indicators of ADR-79, and it answers the default
> layout when the user has no row at all. One layout per user is kept, under the
> name `default`.

- **RLS**: a user reads and writes their own layouts; an administrator of the
  organization reads the organization's; nobody reads across organizations.
- The JSON payload is **validated against a schema before it is persisted** (the same
  rule the LLM output follows): a layout that does not validate is rejected with the
  standard envelope, not stored.
- A user without the `documents.view` permission has **no** layout: the workspace is
  not rendered at all, and the home keeps its current empty state.
- The layout is **not** a document, an analysis, or a finding: it is not part of the
  deletion flow, and it is not part of the export.

---

## 6. Frontend

### 6.1 The design system is enough — with one addition

The workspace is assembled from components that already exist: `Panel` and `PanelTitle`
for the frame, `MetricCard` for a number, `SelectField` for the filters, `Slider` for
a threshold, `Toolbar` for the configure action, `DataTable` and `TableColumn` for the
buckets, `StatusBadge` for a status, `EmptyState` for "nothing in this scope", and
`InlineNotice` for the error. **No new visual vocabulary is needed**, except for the
grouped form of a metric.

**The grouped form.** A widget with a dimension is not a number but a small set of
numbers. Two options were considered:

- **(a) No chart library.** The buckets are drawn with the design tokens: a row per
  bucket with a proportional bar (`ProgressBar` already exists) and the count as
  text. Zero new dependencies, fully accessible by construction, and consistent with a
  design system that has no chart rule today. It is a table with bars, not a chart.
- **(b) A chart library** (a sparkline, a stacked bar). It brings a dependency, a
  bundle cost, a second design language to keep consistent, and a set of
  accessibility obligations that have to be met from scratch.

**The decision is (b): `chart.js` 4.6.3 with the Vue binding `vue-chartjs` 5.3.7**
(ADR-89). The proposal recommended (a), and the customer answered differently on
2026-12-07: a dashboard that only informs is not a dashboard, and the reader had to
compare the lengths of the bars by eye to see which group carries the risk.

What the choice costs, and how it is paid:

- **The dependency** is pinned in the lock file and recorded in section 1.0 of
  `docs/ARCHITECTURE.md`, with the ADR that explains it.
- **The second design language** is kept consistent by one rule, added to section 10.4
  of `docs/FRONTEND-ARCHITECTURE.md`: square corners, no animation, the palette of the
  current mode, and every value published as text.
- **The accessibility obligations** are met from the start: a canvas is not read by a
  screen reader, so the exact count of every group is in the tooltip and in a table
  that only a screen reader sees. The number is never carried by the bar alone — the
  same rule that section 10.3 states for the slider.

### 6.2 The wiring

- A Pinia store, `useMetricsWorkspace`, holds the layout, the resolved widgets, the
  fetched values, and the rows behind the number the user drilled into. It caches the
  values per widget so a re-ordering of the layout does not re-fetch.
- The **studio mode** is a mode of the template, not a dialog (ADR-90). It edits a copy
  of the layout; the canvas applies it live; **Done** persists it
  (`PUT /api/v1/dashboard/layout`), **Reset** restores the default.
- The **template is generic**: `AnalyticsTemplate` receives the widget configuration and
  the data by props, and knows nothing about findings. The risks metrics are one
  consumer of it (ADR-90, and the delivery clause of the customer: "wrap the template
  in a component that receives `widgetsConfig` and `dataSource` by props").
- The default layout is **not stored**: it is the product's, and it applies to every
  user who has no saved layout. That keeps the "no configuration, no difference"
  promise exact.
- The requests are **debounced** and the widget values are requested in **one** call
  for the whole layout (a batch of widgets in the body of one request), not one
  request per widget.

### 6.3 Accessibility (WCAG 2.2 AA)

The workspace is a reading surface with controls, and the rules of Gate 23 apply:

- Every grouped metric has a **textual alternative**: the same numbers are available
  in a `DataTable` (a "as a table" action, or the table under the bars on wide
  screens). A bar is never the only carrier of a value.
- The configure dialog is fully **keyboard operable**, the focus moves into it, is
  trapped while it is open, and returns to the trigger when it closes.
- The metric values are **announced** when they change (an `aria-live="polite"` region
  that announces the new value, not the whole layout).
- The bars are never the only indication of a state: the color is accompanied by the
  text, and the status is named.
- Both modes are verified for contrast, and the reduced-motion preference is honored
  (the bars do not animate).

---

## 7. Security, isolation and limits

| Concern | Rule |
|---|---|
| Permission | `documents.view`, checked in the use case. A user without it has no workspace |
| Isolation | The organization is never a parameter the client can widen: the scope is resolved against the caller's organization inside the use case |
| Leak between users | A layout is read by its owner only; the metrics of one user never appear in another |
| Data exposure | Counts and metadata only; no title, no description, no evidence, no document text |
| Payload | Bounded: at most 20 buckets per widget, at most 12 widgets per layout (ADR-91 raised the bound of 8), a widget definition is a fixed enumeration of metrics and dimensions |
| Cost | The aggregation runs in the database over indexed columns (`status`, `target_date`, `assignee`, `document_id`); the advisor is the recurring check, as in Gate 20 |
| Audit | Changing a personal layout is not a privileged operation and is not audited; the **privileged** operations of the platform stay as they are (`Gate 3.3`) |

---

## 8. The work, in reviewable units

| ID | Work | Route | Risk |
|---|---|---|---|
| S1 | ADR that amends ADR-79 with the four points of section 3, and the pending decisions of Annex A registered in `docs/PENDING-DECISIONS.md` | parent | none |
| S2 | The aggregate endpoint: the RPC, the use case, the DTO, the route, the error codes | parent | item 2 (RLS on the new RPC) |
| S3 | The layout table: the migration, the RLS policies, the validation of the JSON payload | parent | item 2 |
| S4 | The frontend workspace: the store, the widgets, the default layout, the loading and empty states | parent | item 3 (the home changes for every user) |
| S5 | The configure mode: the dialog, the metric and dimension catalogs, the save and reset | parent | item 3 |
| S6 | The design-system rule of the grouped metric, added to section 10, and the verifier updated | parent | none |
| S7 | The tests: the endpoint, the isolation, the layout persistence, the component, the keyboard flow | parent | none |

**The units of ADR-90** (the template became generic and interactive):

| ID | Work | Route | Risk |
|---|---|---|---|
| S8 | ADR-90, the pending decisions PP-38 to PP-42, and the model of the widget | parent | none |
| S9 | The domain rules of the widget: the chart types, the palettes, the style, the filters | parent | none |
| S10 | The filters of the aggregate and the endpoint of the underlying data (migration 046) | parent | item 2 (the RLS of the new function) |
| S11 | The catalog of the chart types and the palettes over Chart.js | parent | none |
| S12 | The WYSIWYG canvas: the grid, the selection, the drag, the resize, the corner menu | parent | none |
| S13 | The inspector, the toolbar and the table of the underlying data | parent | none |
| S14 | The home consumes the template; the documentation and the tests | parent | item 3 (the home changes for every user) |

Each unit stays under about 400 authored lines, and the tests and the documentation
travel with the behavior they cover. The work is **not** a rewrite of the home: the
default layout keeps the four indicators, adds two generic groupings, and never replaces
the attention list.

> **Status of the units:** S1 to S7 are implemented in the branch
> `feat/interactive-metrics-workspace`. The decisions of Annex A are registered as
> PP-31 to PP-37 in `docs/PENDING-DECISIONS.md`, and they are **open**: the customer
> has not answered them, so the workspace ships the conservative reading of each one
> (the scope `organization` and the scope `mine`, the five dimensions, the four
> periods, no export, no sharing, and one layout per user).
>
> **The units of the branch:** six commits, one per behavior: the decision
> (`abe2616`), the aggregate and the layout (`c0dca20`), the HTTP layer
> (`384ff53`), the home and the workspace (`e6d8a85`), the design system
> (`320fcda`), and the evidence (the last commit of the branch). The first two are larger than the
> usual slice, because the aggregate, its rules, its migration and its tests
> are one behavior: splitting them would leave the tree with a function that
> nothing exercises.

### Acceptance criteria (in the style of the user stories)

- A user with `documents.view` sees the four indicators, the two generic groupings, and
  the attention list on the home, when they have configured nothing.
- A user whose backend cannot answer the workspace endpoints sees the four indicators of
  ADR-79 read from the summary: the home is never blank, and the attention list is never
  replaced.
- A user who adds a widget sees the count for the chosen metric, dimension, scope and
  period, and it matches the same count in `/risks` with the equivalent filters.
- A user who configures a scope of "my responsibility" sees only the findings assigned
  to them and the ones of the services they own.
- A user in another organization sees a count of zero for a scope that names a service
  that is not theirs, and never a count that would reveal its existence.
- A user without `documents.view` sees no workspace and no error.
- The layout survives a reload and a new session.
- The workspace is fully operable with the keyboard, and every value is available as
  text.

---

## Annex A — Decisions that only the customer can make

| Decision | Value | Where it applies |
|---|---|---|
| The default metrics of a configured widget | `[PENDING]` | section 4.1, the metric catalog |
| Whether the workspace is per user or per role | `[PENDING]` | section 4.2, section 5.3 |
| Whether severity and score may be used as a dimension | `[PENDING]` | section 4.1; the design system says score and severity are not used as a priority before an approved rubric exists |
| The retention of a saved layout after it is abandoned | `[PENDING]` | section 5.3 |
| Whether the grouped metric uses a chart library | **`[DECIDED]` — Chart.js 4.6.3** (ADR-89), closed by the customer on 2026-12-07 | section 6.1, option (a) |
| Whether the metrics may be exported, and in which format | `[PENDING]` | section 9; ADR-72 keeps the exports in their own route |
| Whether a layout may be shared with the organization | `[PENDING]` | section 5.3, the RLS of the table |
| The period options offered | `[PENDING]` | section 4.1 |

## Annex B — Out of scope

- The ITSM part of the reference: tickets, SLA, escalation, CMDB, changes, releases.
- Replacing the attention list, or moving it below the workspace.
- The organization-wide census: it stays in `/reports`.
- A chart library (until the decision of Annex A).
- The visual regression pipeline and the multi-organization quota (they belong to
  Gate 23 and Gate 27, not to this proposal).
- Any change to the **response contract** of `/api/v1/risks/summary`: the new
  endpoint is separate, and the existing one keeps its shape.

---

## Annex C — What this proposal depends on

Two facts of the repository that this proposal found while it was written, and that
have to be settled before S4:

1. **The component inventory of section 10 is behind.** The inventory names 21
   components (plus the slider of 10.3), and the project has **31** components in
   `frontend/src/components/`. Nine of them — `MetricCard`, `AttentionList`,
   `RiskPortfolioList`, `UserForm`, `VulnerabilityNavigation`, `RiskDetailsDialog`
   among them — are not in the inventory, and the verifier
   (`frontend/scripts/verify-components.mjs`) does not notice, because it checks one
   direction only: that every inventory item has a file, not that every file is
   inventoried. The workspace adds more components, so the inventory has to be
   completed and the verifier has to check both directions.
2. **The severity and the score are not typed fields.** They live inside the `data`
   JSONB of the finding and are surfaced only *when available*. A dimension over
   severity therefore needs a confirmed key set and a decision on the rubric (Annex
   A) before it can be built.
