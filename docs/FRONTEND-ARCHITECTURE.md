# Frontend Architecture — Risk-app

> How the browser application looks and is built: the design system, components, screen map,
> and non-negotiable rules.
>
> The product's **why** is in [PRODUCT-CONTEXT.md](PRODUCT-CONTEXT.md). The architecture of the
> entire system is in [ARCHITECTURE.md](ARCHITECTURE.md). The **code contracts**
> (all 9) are in [../SKILL.md](../SKILL.md), and section 11 covers the frontend.

- **Status:** current
- **Last updated:** 2026-12-03

---

## 1. What this document is

This document defines **how the application looks** and **how it is built internally** in the
browser. It exists for two reasons:

1. **The application already has a shape, and that shape is not improvised.** Without a
   written reference, every screen is designed differently and the result looks like a pile
   of screens glued together. This document is the reference: the same panel, button, and
   table everywhere.
2. **Some constraints are non-negotiable** (section 3). These are the kinds of constraints
   that, if unwritten, get lost on the first screen built in a hurry.

What this document **is not**:

- It is not a user guide. That is what the user stories in [HU/](HU/) are for.
- It is not the API contract. That is in section 5 of [ARCHITECTURE.md](ARCHITECTURE.md).
- It is not a list of library components. **There is no component library.** This project's
  components are custom and live in `frontend/src/components/`.

> **Who decides.** This document is the source of truth for design. If a screen needs to
> diverge from it, record that here as `[PROPOSED]` with the reason, or change the rule in
> this document. What must not happen is bypassing the rule in code without leaving a trace.

---

## 2. Principles

`[DECIDED]` Seven principles. When two rules conflict, the first one in the list takes priority.

1. **Solid before decorative.** A panel is a rectangle with a border. It is not a floating
   card with a diffuse shadow, glass, or a gradient. Depth is built with **1-pixel borders**,
   not shadows.
2. **The audience decides what is shown.** The user is administrative and management staff,
   not engineering staff. A screen shows what a decision needs, in the order the decision
   needs it; whatever the system can produce but the decision does not need stays behind a
   detail, a disclosure, or another screen. Technical artifacts — raw payloads, internal
   identifiers, machine counters, raw status and role keys — are not drawn on a reading
   surface. Density follows from this principle: `[DECIDED]` the base typography, the
   control height, and the space between blocks are the management scale of ADR-80
   (sections 5 and 6).
3. **Blue and white.** The palette belongs to one family, in two modes: dark and light.
   Color marks state and action; it does not decorate.
4. **One visual language.** A table in the document list and a table in the user panel are
   **the same component**, not two similar ones.
5. **State is visible.** Every screen has loading, empty, and error states, and all three
   are designed.
6. **No superfluous decoration.** If an element communicates nothing, it is not drawn.
7. **Accessible by construction.** Verified contrast, visible focus, keyboard navigation.
   Accessibility is not a layer added at the end.

---

## 3. Constraints

`[DECIDED]` There are two kinds of constraints, and they are not the same:

- **Prohibited** (3.1 and 3.3): never used, under any circumstances, without exception.
- **Restricted** (3.2): used only where it adds value, and in the specific instances listed
  in this document.

### 3.1 Glassmorphism: prohibited

No "almost," "only on this screen," or "it just looks better."

| Prohibited | Why |
|---|---|
| `backdrop-filter: blur(...)` | Blur is the core of the effect |
| Semitransparent backgrounds (`bg-white/10`, `rgba(...)`) | Translucency is the effect |
| Glass over a photo, gradient, or color | Without a background underneath, there is no glass |
| Bright borders and reflections on edges | Part of the same effect |

Depth is created with **opaque borders**. A panel is `background: var(--color-surface)`
with `border: 1px solid var(--color-border)`. Nothing else.

### 3.2 Rounded corners: restricted

`[DECIDED]` **Read this carefully, because it is easy to get wrong.**

Rounded corners are **not prohibited**. They are **restricted to cases where they add value**.
The mistake to avoid is the opposite: rounding everything, which makes an application look
like a mockup instead of a system.

The rule:

> **Anything that contains information or defines a region has square corners.**
> **Only round elements whose shape communicates something different.**

What **is** rounded, and **only** these:

| Element | Radius | Why this and no other |
|---|---|---|
| Person avatar | Full (circle) | A circle is the universal convention for "this is a person." A square with initials reads as a document |
| Switch knob | Full (circle) | A switch with a square knob is not recognized as a switch |
| Status dot (7.5 px) | Full (circle) | It is a dot. A square dot is an artifact |
| Timeline node (8 px) | Full (circle) | Distinguishes each event from the vertical line without adding a decorative icon |
| Status badge | 2 px | Distinguishes the label from the rest of the cell. Without a radius, a badge is confused with another table cell |
| Progress bar (ends) | 2 px | Communicates "bar." A sharply cut end reads as a block of color |

What is **never** rounded:

| Element | Why |
|---|---|
| Panels, cards, sections | They contain information. A straight edge says "this is a boundary" |
| Tables and their cells | A rounded cell breaks the table grid |
| Form fields | The radius communicates "consumer form field," not "system field" |
| Buttons | They must align to the grid with the rest of the row |
| Dialogs and menus | They are regions, not objects |
| KPI cards | They align to a grid; the radius separates them from that alignment |
| Tabs | The 2 px underline already marks the active tab |

> **The emphasis of the rule:** a form field with rounded corners next to a rounded button
> is exactly the pattern this project does not want. Square corners are what separate an
> "enterprise application" from a "consumer product."

### 3.3 Typical AI-generated designs: prohibited

`[DECIDED]` These patterns are the visible sign of a generated interface. Do not use them.

| Prohibited | What it looks like |
|---|---|
| Decorative gradients | Any `linear-gradient` that is not a table header. The palette is solid |
| Purple and indigo | The default palette of generated interfaces. Here, the only color is the blue in section 4 |
| Floating "cards" with large shadows | `shadow-lg`, `shadow-2xl`, and `drop-shadow` to separate one block from another. Separation uses borders |
| Translucency and blur | See 3.1 |
| Emoji as icons | Icons are monochrome SVGs. An emoji in an administrative interface is careless |
| Gradient or multicolor icons | An icon has one color: the color of its accompanying text |
| Staggered entrance animations | Blocks do not "appear" in sequence on load |
| Decorative animations | Elements do not float, pulse, or bounce. A transition communicates a state change only |
| Large circular button with floating icon | The "suspended action" pattern seen in mockups |
| Conversational assistant with chat bubbles | There is no chat in the application. The engine is a process, not a conversational partner |
| Huge title with subtitle and centered button | This is a landing-page format. This is an application: start with the top bar |
| Avatars with initials in randomly colored circles | Avatars represent a person, with their photo if available, or initials in a **fixed** theme color |
| Floating, rounded progress bar over content | Progress belongs **inside** its panel, in its place |

> **The general criterion:** if an element could be placed in any other application without
> anyone noticing, it probably does not belong. The application looks like the system it is:
> a dense data form, with borders, tables, and little excess whitespace.

---

## 4. Color system

`[DECIDED]` One family: **blue and white**. Color does not decorate: it indicates state and
action.

`[DECIDED]` **The application has both modes: light and dark.** Dark is the
default; light is selected manually. Both are designed **at the same time and in the same
document**, so a component is not built twice or left incomplete in either
mode.

**Why both modes from the start.** `[DECIDED]` A light mode added later is a
half-finished light mode: some components retain the old color, some tokens do not exist in the
other mode, and every new screen raises the same question again. Designing both at the
same time costs twice as much **once** and avoids the real work: redoing them.

**Why mode selection is manual rather than system-based.** `[DECIDED]` The choice does not depend on
`prefers-color-scheme`. It is a project decision, not a system preference: the
same screen looks the same for everyone, and anyone who wants light mode explicitly selects it.
The reason is that the application is used for hours in the same session, and a
theme that changes automatically when the system changes forces users to reread the screen.

> **The default mode is dark.** It is what the product calls for: dark blue and white.

### 4.1 Tokens

They are defined in `frontend/src/styles.css`, inside a Tailwind 4 `@theme` block
(section 15). They are then available as Tailwind utilities: `bg-surface`,
`text-text-3`, and `border-control-border`.

**How the two modes work.** `[DECIDED]` Color tokens are declared **once**
as CSS variables, and each value is determined by the mode:

```css
@theme {
  /* Tokens that depend on the mode. */
  --color-primary: var(--mode-primary);
  --color-background: var(--mode-background);
  --color-text-2: var(--mode-text-2);
}

:root, [data-theme='dark'] {
  --mode-primary: #2a6fd4;
  --mode-background: #0d1626;
  --mode-text-2: #c2d0e2;
  /* ... the rest of the dark mode */
}

[data-theme='light'] {
  --mode-primary: #1d5fbf;
  --mode-background: #f4f6f9;
  --mode-text-2: #2a3a52;
  /* ... the rest of the light mode */
}
```

The `data-theme` attribute goes on the `<html>` element, and the preference is stored in
`localStorage`. The default value (when no preference is saved) is `data-theme="dark"`.

> **Tokens do not depend on the mode; readability tokens do.** Brand blue, error red, and success green are the same in both modes: they represent identity. What changes with the mode is the **background** and what sits on it: the four text levels, four surfaces, borders, and subtle backgrounds.

### 4.2 Brand blue and why it needs two tokens

`[DECIDED]` Verified on 2026-11-28 using the WCAG contrast calculation: **no blue
meets all four thresholds at once** (4.5:1 as text on the dark background, 4.5:1
as text on the light background, 4.5:1 with white on top, and 4.5:1 with black on top). The
blue color space was searched, and none meets all four.

This is not a problem; it is the correct way to model color.

| Token | Dark mode | Light mode | Purpose |
|---|---|---|---|
| `--color-primary` | `#2A6FD4` | `#1D5FBF` | **Background** of the primary button. With white text on top: 4.85:1 and 6.10:1 |
| `--color-primary-text` | `#8AB4F0` | `#174C99` | Blue **text**: links, badge text, blue used as content |
| `--color-primary-subtle` | `#16294A` | `#E3ECFA` | Selected row background, active tab background |
| `--color-primary-border` | `#2A6FD4` | `#1D5FBF` | Focus ring border |

> **The error this prevents.** With a single blue token, a link on a light-mode screen
> against a dark background would have a 2.97:1 ratio, and a button on a dark-mode screen with white text would only
> reach 4.85:1. With two tokens, each use gets the one appropriate to its mode.

### 4.3 Tokens

**Surfaces** (from deepest to most elevated):

| Token | Dark mode | Light mode | Use |
|---|---|---|---|
| `--color-background` | `#0D1626` | `#F4F6F9` | Application background |
| `--color-deep-background` | `#080E1A` | `#E4E8EF` | Dialog overlay background |
| `--color-surface` | `#15223A` | `#FFFFFF` | Panels, tables, menu bodies |
| `--color-surface-2` | `#1B2B47` | `#EEF1F6` | Table header, hovered row, top bar |
| `--color-surface-3` | `#23354F` | `#E2E7EF` | Active item, selected item, progress bar track |

**Borders:**

| Token | Dark mode | Light mode | Use |
|---|---|---|---|
| `--color-border` | `#26364F` | `#D3DAE4` | Internal divider, decorative border |
| `--color-control-border` | `#5A7299` | `#728599` | Field, button, and table border. 3.26:1 and 3.51:1 against the background (WCAG 1.4.11) |

**Text:**

The contrast column gives the value **on the lightest surface in each mode**, the worst case: `--color-surface-3` (`#23354F`) in dark mode, `--color-surface`
(`#FFFFFF`) in light mode. All levels pass 4.5:1 on that surface.

| Token | Dark mode | Light mode | Use | Contrast (dark / light) |
|---|---|---|---|---|
| `--color-text` | `#F4F8FD` | `#0D1626` | Headings, emphasis text | 11.6:1 / 18.1:1 |
| `--color-text-2` | `#C2D0E2` | `#2A3A52` | Body text | 7.9:1 / 11.5:1 |
| `--color-text-3` | `#92A5BE` | `#4D5F78` | Secondary text, help, metadata | 4.9:1 / 6.5:1 |
| `--color-text-4` | `#A3A3A3` | `#4D4D4D` | The most subdued gray: section heading, footer, non-reading text | 4.9:1 / 8.5:1 |

> **The fourth level of the scale is a neutral gray, not a more muted blue.** The reason is calculated, not a matter of taste. A blue in the family that still meets 4.5:1
> on `--color-surface-3` falls **within the perceptual range** of
> `--color-text-3`: the two levels look the same. A neutral gray (zero hue) is distinguishable from a muted blue, so it reads as the final step.
>
> Note: `--color-text-3` and `--color-text-4` have nearly the same contrast in dark mode (4.93:1 and 4.92:1). This is expected: they have the same luminance and are distinguished by hue, not brightness. Therefore, scale progression is checked by hue (section 16.2), not contrast ratio.

**Action blue:** see 4.2. The four tokens are listed there.

**Semantic colors** (subdued, never neon). The background and text change from one mode to the other; the
meaning does not change:

| Token | Use | Dark mode | Light mode |
|---|---|---|---|
| `--color-success` | Success button background | `#2E7D52` | `#1F6B45` |
| `--color-success-text` | Success text | `#8FD3AE` | `#12502F` |
| `--color-success-subtle` | Subtle success background | `#14301F` | `#DCF0E4` |
| `--color-warning` | Warning button background | `#8A6413` | `#8A6413` |
| `--color-warning-text` | Warning text | `#E3BC63` | `#6B4C0C` |
| `--color-warning-subtle` | Subtle warning background | `#332611` | `#F8EED6` |
| `--color-error` | Danger button background | `#A83232` | `#A83232` |
| `--color-error-text` | Error text | `#EE8F8B` | `#8F2626` |
| `--color-error-subtle` | Subtle error background | `#3A1A1A` | `#F8E2E2` |
| `--color-info-text` | Information text | `#8AB4F0` | `#174C99` |

> **Error red and warning amber do not change.** A darker error red on a light background and a lighter one on a dark background would be two different colors with the same meaning. Only the text **on top** changes, because it needs contrast.

### 4.4 Usage rules

- **Brand blue is never used as text without its designated token.** Blue text uses
  `--color-primary-text`. `--color-primary` is the button background.
- **Use one semantic color per state, not for decoration.** Green means "completed," not "a button I like."
- **Action blue is the only saturated blue on the screen.** If there are two bright blues, it is unclear which one is clickable.
- **The semantic background color uses white text; the semantic text color is used
  on a subtle background.** Red text on a red background is unreadable.
- **The document status table** (in progress, completed, error) uses
  `--color-*-subtle` with `--color-*-text`, not the full backgrounds: a saturated color block is too visually heavy in a dense row.
- **`--color-text-4` is a neutral gray and changes with the mode.** It is the fourth scale level, present without competing with readable text. Its value changes between modes (lighter in dark mode, darker in light mode) so it remains legible against that mode's background.
- **Gray is not a status color.** The `disabled` attribute and `opacity` indicate when something is disabled, not a special gray. A disabled control is an exception under WCAG 1.4.3; other uses of `--color-text-4` are **not**.

### 4.5 Changing modes

`[DECIDED]`

- It lives in a `data-theme` attribute on the `<html>` element: `dark` or `light`.
- The preference is stored in `localStorage` and **applied before rendering**, so the opposite mode does not flash on load.
- The control is in the **top bar**, next to the user name. It is a labeled switch, not an icon button.
- **Changing modes does not change the layout.** Measurements, control heights, and table width are the same in both modes. Only color changes. If switching modes requires moving anything, a token is wrong.
- The default mode, when no preference is saved, is **dark**.

---

## 5. Typography

`[DECIDED]` System fonts. **No fonts are loaded over the network**: an administrative application that waits for Google Fonts is slow, and users without internet access cannot see its interface.

```
--font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
--font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
```

They go inside the `@theme` block (section 15), making them available as `font-sans` and
`font-mono`.

### 5.1 Scale

`[DECIDED]` The base is **16 px** (ADR-80). The previous 14 px base was chosen for density: it fit more rows on a screen. The audience of this application is administrative and management staff who read a screen in order to decide, and a decision is not taken by scanning twenty rows as fast as possible. The scale keeps its six steps and their uses; only the sizes change.

| Token | Size | Line height | Use |
|---|---|---|---|
| `--text-xs` | 13 px | 18 px | Field help, table footer, metadata, badge |
| `--text-sm` | 14 px | 20 px | **Table cell**, menu content |
| `--text-base` | 16 px | 24 px | Body, form, button |
| `--text-lg` | 18 px | 26 px | Section heading, panel heading |
| `--text-xl` | 24 px | 32 px | Page heading |
| `--text-2xl` | 32 px | 40 px | Highlighted KPI number. Nothing else |

### 5.2 Rules

- **Cell data uses `--text-sm` and `--font-mono` when it is an
  identifier**: document hash, session ID, template version. A hash is easier to read in monospace and distinguish from a name.
- **Headings use weight 600 (semibold), never 700.** Weight 700 at 16 px on a dark background appears to vibrate.
- **Uppercase text is only for column and section labels.** Use slightly increased `letter-spacing`, never increased `font-weight`.
- **Numbers in a column are right-aligned and use tabular figures**
  (`font-variant-numeric: tabular-nums`). Digits in a number column must align vertically.
- **Only headings are centered.** Lists, tables, and body text are left-aligned.

---

## 6. Spacing and density

`[DECIDED]` A **5 px unit** (ADR-80), declared once as `--spacing: 0.3125rem` in the `@theme`
block. Tailwind derives every numeric spacing utility from it, so `h-8` is 40 px, `p-4` is
20 px, and `gap-4` is 20 px. Use steps 1, 2, 3, 4, 5, 6, 8, and 12.
Do not go above 12: add space to the **panel padding**, not the block margin.

A component that needs a measure of its own declares it in pixels (`w-[260px]`); it does not
redefine the unit.

| Measure | Value | Where |
|---|---|---|
| Control height (field, button, selector) | 40 px | Forms and toolbars |
| Table row height | 50 px | Tables built with `TableColumn` |
| Top bar height | 60 px | Shell |
| Sidebar width | 260 px | Shell |
| Panel padding | 20 px | Panels |
| Content area padding | 25 px | Shell |
| Cell padding | 15 px horizontal, 15 px vertical | `TableColumn` |
| Spacing between form groups | 20 px | Forms |
| Spacing between page sections | 30 px | Pages |

A table that groups its rows under service and version headings sets its own cell padding
(10 px horizontal, 7.5 px vertical): the group rows are already a heading, and the table
reads as a hierarchy rather than as a list.

**The 40 px control height is a decision, not a whim.** The previous 32 px control was
justified by density: twenty rows and four filters on one screen. That argument holds for an
operator who processes rows; it does not hold for someone who reads a screen in order to
decide. The extra 8 px costs a row or two per screen and returns a control that can be hit
without aiming. Because the unit is one token, a future change of density is a change of
`--spacing`, not of every component.

---

## 7. Borders and depth

`[DECIDED]` Depth is built **exclusively** with 1-pixel borders.

| Level | Background | Border | Purpose |
|---|---|---|---|
| 0 | Transparent | None | Nothing. The page background |
| 1 | `--color-background` | None | The page |
| 2 | `--color-surface` | `--color-border` | Panel, table, dialog |
| 3 | `--color-surface-2` | `--color-border` | Table header, top bar, hovered row |
| 4 | `--color-surface-3` | `--color-control-border` | Selected item, focused field |

**Shadows: no.** None. No `shadow-sm`, `shadow-lg`, or `drop-shadow`.

There is exactly one exception: a **dialog overlay** uses `--color-deep-background` at 70% opacity. This is not decorative translucency or glass: it is an opaque veil that separates the dialog from the background. Dialogs are the only elements that float above content because they are modal by definition.

---

## 8. Iconography

`[DECIDED]`

- **Inline SVG**, monochrome, 20 px by default (`h-4`) and 30 px in
  an empty state (`h-6`). The size follows the spacing unit of section 6.
- **1.5 px stroke**, square corners. A rounded icon in a square-cornered sidebar stands
  out, and icons are not among the cases where a radius is allowed (3.2).
- **One color**: `currentColor`. The icon takes the color of its accompanying text.
- **No emoji.** No colored icons.
- **No icon library.** Icons needed by the project are drawn by hand in
  `frontend/src/components/icons/`. There are few: add, document, folder, filter, download, user, settings, alert, chevron, close, search, and status.
- **An icon is never the only information.** An icon-only button needs
  `aria-label`; in the toolbar, the action has text.

---

## 9. Application shell

`[DECIDED]` The application has **one shell**, and all authenticated screens live inside
it. Public screens (sign-in, credential change) are displayed without the shell.

```
┌────────────────────────────────────────────────────────────┐
│ Top bar  60 px                                             │
│ brand · user · sign out                                    │
├──────────────┬─────────────────────────────────────────────┤
│ Sidebar      │ Content area                                │
│ 260 px       │ page title + actions                       │
│              │ panel / table                               │
│ Attention    │                                             │
│ Vulnerability│                                             │
│ Documents    │                                             │
│ Analysis jobs│                                             │
│ Organization │                                             │
│ Users        │                                             │
└──────────────┴─────────────────────────────────────────────┘
```

Below `lg` the sidebar is a drawer over the content, and the top bar carries its toggle
(section 18.2).

### 9.1 Top bar

- Background `--color-surface-2`, with a 1 px bottom border `--color-border`.
- **Left:** the drawer toggle (below `lg`), then the brand (text, in `--color-text`, 600). The
  active organization's name is drawn
  in `--color-text-3` **only when the contract provides it**. `ProfileResource` carries
  `organization_id` and no name, so nothing is drawn in its place: a literal placeholder such
  as "Active organization" tells the reader nothing (ADR-79, PP-28).
- **Right:** the mode switch (`ThemeToggle`), the user's name, their role in
  `--color-text-3`, and the sign-out button. The role is a **readable label** (`Administrator`,
  `Analyst`, `Auditor`), never the role key, and it is not set in monospace. Below `sm` the
  name, the role, and the mode labels are not drawn, so the bar fits at 360 px (section 18.1).
- **No global search.** There is no global search in v1, so do not add a decorative field
  to the bar. Search belongs inside each screen, above its table.

> **The mode switch belongs in the top bar, not only on the sign-in screen.** The mode is
> a personal preference, not a screen preference, so it must be available everywhere. It
> also appears on the public sign-in screen so it can be tried before signing in.

### 9.2 Sidebar

- Background `--color-surface`, with a 1 px right border `--color-border`.
- **Below `lg` it is a drawer, not a column** (section 18.2): hidden until the top bar toggle
  opens it, over the content, behind the dialog veil.
- Sections have an uppercase title in `--text-xs` and `--color-text-4`.
- Navigation item: 20 px icon + 14 px text, 40 px high.
- **Active item:** `--color-surface-3` background and a **2 px left border** in
  `--color-primary`. No blue background or rounded pill: use a border.
- **Items without permission are not shown.** Do not show them as disabled; hide them.
- **The order follows how often a decision is taken, not how the system is organized**
  (ADR-79). Main: `Attention`, `Vulnerability`, `Documents`, `Analysis jobs`. Administration:
  `Organization`, `Users`, `Templates`, `Model configuration`. Technical configuration is the
  last entry of the administration section.
- **The home entry is labeled `Attention`, not `Home`.** The label says what the screen is
  for; the route stays `/` and the route name stays `home`.

### 9.3 Content area

- **No maximum width.** Use all available space. An administrative application should
  make full use of the screen rather than constrain its content.
- Page header: title in `--text-xl` (600) on the left, actions on the right. Separate them
  with a 1 px line, as elsewhere.
- 25 px padding from `lg`, 20 px below it.

> **The `main` element and its padding belong to the shell, not the screen.** `AppShell`
> already provides `<main>` with 25 px of padding. An authenticated screen must **not**
> declare another `<main class="p-5">`; it only places its content in a `<div>`.
>
> The error is not immediately obvious: the content looks fine, but has 50 px of padding
> instead of 25, making those screens look more spacious than the others. The inconsistency
> becomes clear when adjacent screens are compared.
>
> Public screens (sign-in, credential change) **do** declare their own `<main>`: they do
> not live inside the shell and have no inherited padding.
>
> On authenticated routes, the shell is fixed to the viewport and the `<main>` is the only
> vertical scrolling container. The document must not grow when an inner view expands
> content.

---

## 10. Component inventory

`[DECIDED]` **There is no component library.** Components live in
`frontend/src/components/` and are purpose-built. Extract a component when it is needed
twice; at three uses, it becomes part of the system.

| Component | Description | Style notes |
|---|---|---|
| `AppShell` | Application shell | Top bar, sidebar, and content area |
| `Panel` | Content container | 1 px border, 20 px padding, content scrolls sideways when it does not fit, optional title with bottom border |
| `PanelTitle` | Panel heading | `--text-lg` 600, bottom border, actions on the right |
| `DataTable` | Table with header, rows, sorting, and empty state | Sticky header, selectable rows |
| `TableColumn` | Table column | Alignment, width, format (text, number, date, badge) |
| `AttentionList` | The findings that need a decision, ordered by due date | Two columns: the finding with its context, and the deadline with the next action (ADR-71) |
| `MetricCard` | One indicator: a label, a number, and a description | The four indicators of the home and the single-value widget of the workspace |
| `MetricWidget` | One widget of the report template | The frame of the card, the title and its overrides, the corner menu of the studio, and the size controls (ADR-90) |
| `MetricChart` | The catalog of chart types of a widget | Canvas or shape of our own: number, column, bar, stacked column, donut, line, area, heatmap, and summary table. Square corners, no animation, and every value published as text. The surface of the area is a solid token of the ramp of the mode, never a translucent color (ADR-89, ADR-90, ADR-92) |
| `AnalyticsTemplate` | The generic canvas of a report | The grid of widgets, the studio guide drawn with the cells of the same grid, the selection, the drag-and-drop, and the rows opened by a drill-down, which name the group that was pressed. It knows nothing about the data source, and its columns follow the viewport: four, two, or one (ADR-90, ADR-93) |
| `ReportInspector` | The contextual panel of the selected widget | Three tabs: the chart types, the data wells, and the format accordions. It emits a copy of the widget; it never mutates the one it receives. A fixed column of 340 px beside the canvas on a wide screen, a full-width panel under the canvas on a narrow one, with a visible way out (ADR-90) |
| `ReportToolbar` | The toolbar of the studio | Add a chart, add a KPI, the theme of the report, show or hide the inspector, restore the design, undo, exit, and the primary action that stores the view (ADR-90) |
| `ReportDataTable` | The rows behind the number of a widget | `DataTable`, `TableColumn`, and `StatusBadge`; it says when the answer was cut. It shows the title, the status, the owner, the target date, the service and the score, and never the key of the finding, which is an identifier of the application (ADR-90, ADR-93) |
| `TextField` | Form field with label, help, and error | See 10.1 |
| `SelectField` | Dropdown list | Same structure as `TextField` |
| `TextAreaField` | Multiline field | For a template instruction and for the advanced JSON mode of the template editor |
| `Button` | Button with variants | See 10.2 |
| `LinkButton` | Navigation link with a button appearance; keeps link semantics | Shares visual variants with `Button` |
| `Toolbar` | Row of filters and actions for a table | Table header or toolbar above the table; it wraps, and its dense variant tightens the gap for a toolbar with many actions |
| `Pagination` | Previous/next controls and total page count | Square 40 px controls |
| `StatusBadge` | Status label with a dot | **2 px radius.** The only element with a small radius |
| `ProgressBar` | Progress bar | 7.5 px high, 2 px radius at the ends |
| `EmptyState` | No data yet | 30 px icon in `--color-text-4`, title, text, action |
| `InlineNotice` | Error or success message within the content | 3 px **left** border in the semantic color, `--color-surface-2` background |
| `Dialog` | Modal window | `--color-surface` background, `--color-control-border` border, opaque overlay |
| `ThemeToggle` | Dark/light mode switch | 36x20 track, circular knob, "Light" and "Dark" labels on either side |
| `Loading` | Loading state for a block | "Loading..." text in `--color-text-3` + 2.5 px bar. **No animated skeleton** |
| `ModelDownloadDialog` | The download of the model that runs in the browser (HU-05) | Dialog with the progress of the download |
| `ModelOnDevice` | The state of the model in this browser (HU-05) | Progress bar and the actions of the engine |
| `WebGpuNotice` | The notice that the browser does not offer WebGPU (Gate 7) | `InlineNotice` with the requirement, not a generic error |
| `RiskDetailsDialog` | The detail of a finding, with its management actions | Dialog with the data of the finding and the follow-up action (ADR-79) |
| `RiskPortfolioList` | The list of the findings of a report, with its filters | `Toolbar`, `Pagination`, and the detail dialog |
| `SavedRiskViews` | Personal saved filters on the grouped pentest portfolio (ADR-95) | Labeled view selection and explicit open, create, and update actions; inline loading and request feedback |
| `UserForm` | The form of the user administration | Fields of the user and the role of the membership |
| `VulnerabilityNavigation` | The navigation between the sections of the vulnerability module | Links with the same appearance as `LinkButton` |
| the analysis progress view | Live analysis progress | Activity list, progress bar, timestamps (HU-08) |
| `SignInPanel` | Informational panel on the sign-in screen | `--color-surface` background, 1 px right border, square corners. See 11.2 |

### 10.1 Form fields

- **Label above**, in `--text-sm` 600, in `--color-text-2`.
- Field is 40 px high, with `--color-background` background and a 1 px `--color-control-border` border,
  padding 0 10 px.
- **Square corners.** See section 3.2.
- Field text uses `--color-text`; placeholder text uses `--color-text-4`.
- **Focus:** `outline: 2px solid var(--color-primary-border)` with `outline-offset: -1px`
  so the layout does not shift. Focus does not change the field's radius or border; it only
  adds the ring.
- **Error:** border in `--color-error` and message in `--color-error-text` at `--text-xs`,
  below the field. The message is **always visible when there is an error**, not only after
  the field loses focus.
- **Help:** in `--text-xs` and `--color-text-3`, below the field and before any error.
- Connect the label and field using `for` and `id`. Always.

### 10.2 Buttons

| Variant | Background | Text | Border | Use |
|---|---|---|---|---|
| Primary | `--color-primary` | White | None | One primary action per screen |
| Secondary | `--color-surface-2` | `--color-text` | `--color-control-border` | Secondary actions |
| Ghost | Transparent | `--color-link` | None | Tertiary actions, table actions |
| Danger | `--color-error` | White | None | Delete, revoke |

- 40 px high, 0 15 px padding, **square corners**, `--text-base` 500.
- States: `hover`, `active` (darker), `focus` (2 px ring), `disabled`
  (60% opacity, no `hover`).
- **One primary button per screen.** If there are two, one is not the priority.
- Table actions use the **ghost** button variant, without underlining. Navigation links
  also retain button styling when they function as actions; do not use underlined text as a
  visual substitute for a control.
- Destructive actions require confirmation in a dialog, not the browser's `confirm()`.

---

### 10.3 Slider

A numeric value within a range. It is not an `input[type=range]`: the browser control
cannot be styled with the tokens, and the design system is the standard.

| Element | Value |
|---|---|
| Track | `--color-surface-2`, 4 px high, **rounded ends** (`--radius-bar`) |
| Fill | `--color-primary`, from the start to the thumb |
| Thumb | `--color-primary-text`, 16 px diameter, with a 2 px focus ring |
| Value | `--text-base` 500, aligned to the right of the track |

- 40 px high, **square corners** on the track; the rounded end comes from
  `--radius-bar`, not the general radius.
- States: `hover`, `active` (darker), `focus` (2 px ring), `disabled`
  (60% opacity).
- The value is **always** visible: a slider without its number is unusable.
- The use case defines the range, not the component: the component does not know what a
  temperature or context window is.

### 10.4 Charts

`[DECIDED]` (ADR-89, amended by ADR-90) The charts of the report template are drawn by **Chart.js**
(`chart.js` 4.6.3 with the Vue binding `vue-chartjs` 5.3.7). It is the only chart library in the
product, and `MetricChart` is the only place where a dependency of that kind is allowed.

The component is a **catalog of eight types**: the number (KPI), the vertical column, the
horizontal bar, the stacked column, the donut, the line, the heatmap, and the summary table. The
type is a property of the widget, and the data behind it does not change when the type does.

| Element | Value |
|---|---|
| Marks | The palette of the widget: one color, one color per category, or a sequential ramp for the heatmap |
| Corners of the marks | **Square** (`borderRadius: 0`) unless the visual asks for at most 2 px, which is the radius of the **plot area**, never of the frame of the card |
| Grid line | `--color-border`, 1 px |
| Axis text | `--color-text-2` for the groups, `--color-text-3` for the counts |
| Tooltip | The exact count, without a color box: the color carries no information |
| Data labels | Off by default; the widget may ask for them, and then every mark carries its count |

- **No animation.** A bar that grows is decoration, not information: the chart is drawn as
  it is (`animation: false`).
- **The palette follows the mode.** The colors are the tokens of section 4.3, and the chart is
  drawn again when the mode changes.
- **Every value is published as text.** The canvas is not read by a screen reader: the
  exact count of every group is in the tooltip, and a table that only a screen reader sees
  carries every group with its count. **The number is never carried by the bar alone.** The
  heatmap and the summary table publish their numbers on the screen.
- **Every action has a keyboard equivalent.** A click on a mark opens the rows behind it; the
  same group is reachable with a button.
- The chart **does not decide what is measured**: it receives the groups and their counts,
  and draws them. The widget decides, and the backend counts.

**The style overrides of a widget are an override, not a second design system.** The background,
the opacity, the border (its color, its width, and its sides) and the title (its text, its color,
and its visibility) are applied as inline styles on the frame of the card, and a value the widget
does not override keeps its token. The frame keeps the square corners of section 3.2 in every
case: a card that contains information has square corners there, and a radius on the frame would
be a change of that decision that the customer still owns.

---

## 11. Screen map

`[DECIDED]` The application's routes. Routes already present in the router are marked complete.

| Route | Screen | HU | Permission | Status |
|---|---|---|---|---|
| `/login` | Sign-in | HU-01 | -- | Complete |
| `/change-password` | Credential change | HU-01 | -- | Complete |
| `/` | Attention inbox (home) | -- | Authenticated | Complete: the report template of ADR-90, whose default board (ADR-91, amended by ADR-92) opens with an area chart over the whole width and two charts at half the width, followed by the four indicators of ADR-79 and one widget of every other chart type, with the studio that arranges them; and the attention list with the date, the countdown, the status, the owner, and the next action per item. The template never replaces the inbox, and the home keeps the four indicators of ADR-79 when the template cannot be loaded |
| `/documents` | History grouped by service, version, and report | HU-09 / HU-13 | `documents.view` | Complete: groups reports by service/version and provides details, findings, reanalysis, and cloning; `View PDF` opens a preview in a dialog without starting the download |
| `/documents/:id` | Analysis details and results | HU-09 | `documents.view` | Complete: states what was analysed (template and version, date, number of findings, sections reviewed) and then presents the findings and the sections as readable lists with labelled fields; download, preview, deletion, and reanalysis are available |
| `/documents/new` | Pentest/report modal, PDF upload, and local extraction | HU-06 / HU-13 | `documents.analyze` | Complete: captures metadata/owner and clones to a new version without copying findings |
| `/documents/:id/analysis` | Live analysis tracking | HU-08 | `documents.analyze` | Complete: execution, reporting, and sequential progress for the local queue |
| `/jobs` | Analyses grouped by document | HU-08 | `documents.view` | Complete: each document is written once with its attempts underneath (the date, the status in plain words, the elapsed time, and the activity read under the attempt); the progress and the current step are shown while the attempt runs, and a stopped attempt offers the retry |
| `/templates` | Template list | HU-11 | `templates.view` | Complete |
| `/templates/:id` | Template editor | HU-11 | `templates.edit` | Complete: the fields are captured in a guided form and the JSON Schema is generated from the rows; the raw JSON stays available as an advanced mode, where it is the source of truth |
| `/model` | Engine configuration | HU-04 | `model_configuration.view` | Complete |
| `/users` | User administration | HU-03 | `users.manage` | Complete |
| `/organization` | Roles, permissions, and members | HU-02 | `organization.manage` | Complete |
| `/reports` | Indicators and attention inbox | HU-13 | `documents.view` | Complete: quick indicators and the actionable inbox, with the pending items, status, responsible person, and due dates in view. Each finding opens its report and detail directly; no exports in the summary (ADR-72) |
| `/vulnerability/reports` | General or detailed vulnerability export | HU-13 | `documents.view` | Complete: dedicated section to choose the scope and the format, with general/detailed XLSX/JSON/CSV exports (ADR-72) |
| `/risks` | Pentests grouped by service/version; each pentest expands inline to show vulnerabilities, which open directly in management details | HU-13 | `documents.view` | Complete: pentests grouped by service/version; each report expands its findings inline by target date. Full management access and the direct links to the detail are preserved (ADR-72) |
| `/follow-ups` | Pentest follow-ups, vulnerability selection, and response PDFs | HU-13 | `documents.view` | Complete: pending pentests and history visible; the vulnerability management is in `/risks` to avoid a duplicated table (ADR-69) |
| `/acceptances` | Acceptances and their due dates | HU-13 | `documents.view` | Complete: compact table with status, responsible person, due date, and buttons to consult or upload associated PDF files (ADR-69) |

HU-13 consultation routes are internal tabs in a single module: the sidebar shows one **Vulnerability** link that opens `/reports` and remains active on `/reports`, `/risks`, `/follow-ups`, `/acceptances`, and `/vulnerability/reports`. The submenu contains Summary, All vulnerabilities, Follow-ups, Acceptances, and Reports. The portfolio breakdown is embedded in the summary, so the standalone `/portfolio-summary` route is retired: no navigation element linked it, and a second entry to the same content is one more place to look (ADR-79). Exports live in their own route, `/vulnerability/reports`, outside the summary and the attention inbox; the summary retains portfolio indicators and status. Management actions are performed from the finding details; saving management updates its fields, and a follow-up adds a dated entry associated with the report and one or more vulnerabilities. The finding dialog records that follow-up directly, so recording one does not require leaving the dialog and finding the finding again (ADR-79). The history is an informative and immutable timeline: status changes show previous status → new status, the actor's name, and the date. Scores and severity are shown when available, but do not prioritize the summary until an approved rubric exists. In “Needs attention”, the color communicates the due date (red for overdue, today, or within 7 days; amber up to 30 days), together with the date and the countdown; the items without a date stay at the end.

In the module, the reading order is the portfolio breakdown, the quick indicators, and then the actionable inbox. In `/risks`, each pentest can expand inline and presents its vulnerabilities by due date; the access to the detail keeps `document_id` and `risk_id`. In `/follow-ups`, the history uses a timeline: each entry separates the date and the status of the email, the selected vulnerabilities, and the saved note, keeping the action to create a new follow-up from the original record.

The history of the risk detail stays vertical to preserve the reading order on narrow screens and with many entries. The management changes of the same save are visually grouped using the existing actor, instant, and note; filters by type and an initial limit of five groups keep the history from taking over the dialog. Assignment or decision diffs are not shown, because those previous/new values are not part of the current record.

**Presentation for management (ADR-69).** The simplification is visual, not per role: indicators, pending items, status, responsible person, and due dates are shown first. The main processes (status change, follow-up record, and PDF upload/consultation) must not stay behind disclosures; the complete detail of each vulnerability remains in its dialog. Only exports, breakdowns, and secondary filters may collapse. No information is removed, and score/severity is not used as a priority.

The HU-13 interface is presented in English at the customer's request. Internationalization
with a language selector is deferred to a later user story; until then, this section keeps its
text in English without adding a multilingual catalog.

The **Main** section provides `Attention`, `Vulnerability`, `Documents`, and `Analysis jobs`, in
that order (ADR-79); the `Upload report` action is
embedded in Documents and protected by `documents.analyze`. The `/documents/new` route retains
router and API permission checks, but does not appear as a separate sidebar item. The portfolio
section is presented as **Vulnerability**; Reports is an internal tab, not a main section.

**All authenticated screens belong inside the shell.** The two public screens do not.

The route and component names are the same, in lowercase and hyphenated, and the view file
has the `View` suffix: `DocumentsView.vue` -> `/documents`. This convention is already
used in the current router and is not changing.

> **A skeleton should look like a screen, not an empty space.** A pending screen already
> has the system page header (title, subtitle, divider) and its corresponding tokens. A
> skeleton without a header stands out immediately from a finished screen and makes the
> whole application look neglected. The content is what is missing, not the structure.

### 11.1 Attention inbox (home)

`[DECIDED]` (ADR-79) This is not a welcome screen with a "Hello." It answers one question:
**what requires a decision now.** Two blocks, in this order:

1. **The indicators**, which are the report template (ADR-88, ADR-90): the default board
   (ADR-91, amended by ADR-92) opens with **one chart over the whole width of the canvas** —
   the open findings by age, drawn as an area — and **two charts at half the width** below it,
   the open findings by status and by service. The four indicators of ADR-79 — open
   vulnerabilities, overdue, pending follow-ups, and active acceptances — follow as numbers,
   and then one widget of every other chart type, each with the grouping that fits it: the
   overdue findings by service, the pending follow-ups by owner, the closed findings by age,
   the open findings by version, and the closed findings by service. Every widget of the
   default is generic: it answers something that
   matters to anybody who uses the platform, the way the generic system template does. The
   user may arrange them in the studio (`AnalyticsTemplate`, with
   `ReportInspector` and `ReportToolbar`); the canvas follows the viewport — four
   columns on a wide screen, two on a tablet, one on a phone — and the inspector is a
   panel the user opens and closes, so the canvas keeps its full width until it is
   needed. A grouped widget draws its groups as a
   chart (`MetricChart`, section 10.4): the shape is what the reader came for, and the
   exact count of every group stays available as text. **When the workspace cannot be loaded, the home
   shows the four indicators of ADR-79 read from the summary:** the workspace is an addition
   to the home, never a requirement, and the screen is never blank. The values
   come from `POST /api/v1/dashboard/metrics`, and the attention list below comes from
   `GET /api/v1/risks/summary`. The two calls implement the same rule (a finding is
   overdue when its target date passed, an acceptance is current while it did not expire,
   a follow-up of the current month covers the month), and the integration test of
   `backend/tests/integration/test_dashboard_metrics.py` pins that the home and the
   summary screen never disagree.
2. **The attention list**, ordered by due date exactly as the summary orders it (ADR-71).
   Each row shows the finding, its report, the status, the owner, the date with its countdown,
   and **the next action**. The row has two columns: the finding with its context on the left,
   and the deadline with the next action on the right, so the deadline column is scanned
   without reading the finding. Below the `md` breakpoint the two columns stack.

The next action is a link that opens the finding detail directly. Its label is derived from
the fields the row already carries; it changes no behavior and adds no rule, because the link
always opens the same detail. The first condition that matches wins:

| Condition | Next action |
|---|---|
| No owner | Assign an owner |
| No target date | Set a target date |
| Overdue, due today, or due within 7 days | Record a follow-up |
| Status `pending_validation` | Validate the closure |
| Status `pending_retest` | Review the retest |
| Status `open` | Start remediation |
| Status `in_remediation` | Record a follow-up |
| Any other status | Review the finding |

What the home does **not** show, and why:

- **No per-status counters.** A count per status of every report answers "how many are in
  each state," not "what do I have to do."
- **No panel that repeats its own button.** A "Next action" panel whose button carries the
  same text as its title adds a click and communicates nothing.
- **No operational activity.** Jobs, failures, and retries stay in `Analysis jobs`: they are
  the process, not the decision.

If there is nothing to show, an empty state says there is no pending work. A user without
`documents.view` sees that the portfolio is unavailable and nothing else.

### 11.2 Sign-in screen

`[DECIDED]` The sign-in screen is the only screen seen by **someone who has not signed in**,
and it must explain **what they are entering**. A two-field form in the center of an empty
screen says "this is a generic form"; it does not say that the document stays on the user's
device.

The screen is divided into **two columns**:

| Area | Contents | Size |
|---|---|---|
| Informational panel (left) | What happens to the document: three properties | 46% of width, up to 640 px |
| Sign-in (right) | Brand, mode switch, form | Remaining width |

- The informational panel uses `--color-surface` and a **1 px right border**. It is not
  a floating card: it is a bounded region, separated by a border (section 7).
- The sign-in column has a **top bar** with the brand on the left and the mode switch on
  the right, with a 1 px bottom border. It uses the shell's visual language so the public
  screen feels like part of the same application.
- The form does **not** grow: it remains at a maximum width of 384 px. A wider sign-in form
  adds nothing; what was missing was not form width, but other useful content.
- **Align the form to the left edge** of its column, not the center. Centering it in a
  780 px column leaves a large empty area to its right.
- **Hide the informational panel on narrow screens** (`hidden lg:flex`). There is not
  enough width for two columns, and an unintentional stacked layout pushes the form out of
  view. Keep the privacy notice below the form: it is the same information, at the point
  where the user decides whether to sign in.

> **The panel contains verified project facts, not marketing copy.** These are the three
> points in section 3 of `docs/PRODUCT-CONTEXT.md` (critical privacy requirement): analysis
> runs in the browser, data is not sent to third-party APIs, and the file is archived in
> private storage. **No figures, promises, or adjectives**: state what the system does. If
> behavior changes, update the panel; a sign-in panel promising something the system does
> not deliver is worse than a blank panel.

---

## 12. Interface states

`[DECIDED]` Every screen that requests data has **three** designed states. All three exist
in the component; they are not improvised in the screen.

| State | Appearance |
|---|---|
| **Loading** | "Loading..." text in `--color-text-3` and a 2.5 px bar. **No animated skeleton**: in a 20-row table, a flashing skeleton is noise |
| **Empty** | `EmptyState`: icon, indication that there is no data, and what to do next |
| **Error** | `InlineNotice` in the semantic color, the API message, and a retry button if applicable |

**Never show an error only as a toast.** A toast closes on its own and is lost. An API error
remains on screen until it is resolved or the user navigates away.

Form errors appear **on the field**, not at the top.

---

## 13. Accessibility

`[DECIDED]` Accessibility is not a layer added at the end.

- **Contrast:** all text meets 4.5:1 against its background (section 4.1). Control borders
  meet 3:1 (WCAG 1.4.11).
- **Visible, square focus:** 2 px ring in `--color-primary-border`, with
  `outline-offset: -1px`. The ring does **not** change the element's radius.
- **Keyboard:** every interactive element is reachable with `Tab` and operated with
  `Enter` and `Space`. The dropdown menu closes with `Escape` and returns focus to its trigger.
- **Structure:** one `h1` per page, with section headings in order and no skipped levels.
  Tables have a `<caption>` or an `aria-label`.
- **Announcements:** action results (analysis complete, error) are announced using
  `role="status"` or `role="alert"`.
- **`prefers-reduced-motion`:** when requested, transitions last 0 ms. Otherwise,
  transitions last 120 ms and apply only to `background-color`, `color`, and
  `border-color`: **never** to `width`, `height`, `transform`, or `opacity` on a content block.

---

## 14. Empty states, messages, and text

`[DECIDED]` All project-maintained content is written in English, including UI copy,
identifiers, code comments, product documentation, user stories, and technical contracts
(see `AGENTS.md` §2.4 and ADR-74). No content is excluded.

- **Error messages are specific and actionable.** "The document could not be loaded"
  does not say what to do. "The file exceeds the 50 MB limit" does.
- **The invalid credentials message is the same** for a nonexistent email and an
  incorrect password: it is already implemented in `stores/session.ts` and must not change.
- **UI text does not use "your" or "your user."** It addresses the person neutrally:
  "Sign in," "Log out," "The document is being analyzed."
- **No emojis in text.**
- **A reading surface does not show a raw payload** (ADR-79). A `JSON.stringify` dump inside
  a `<pre>` is a developer tool; a detail screen shows the fields with their labels instead.
- **A raw key is never a label.** Statuses, roles, and extracted fields are shown with a
  readable label. When a key is unknown, the fallback is the key humanized — underscores
  replaced by spaces, first letter capitalized — and never the key as the system stores it.
- **An error does not ask the reader to inspect the server** (ADR-79). A message such as
  "Check the API logs for the SMTP failure category" is addressed to an engineer; the message
  states what happened and what the person can do next.
- **The extracted `data` fields are labeled by humanizing their key.** They are
  customer-defined (PP-13), so no catalog of field names is invented for them.

---

## 15. How it is implemented in Tailwind

`[DECIDED]` Tailwind 4 is configured through CSS: **there is no `tailwind.config.js`**.
All tokens live in `frontend/src/styles.css`, inside an `@theme` block.

```css
@import 'tailwindcss';

/*
 * Color tokens are declared ONCE, and their value is determined by the mode.
 * Tokens that depend on the mode point to a `--mode-*` variable, which
 * changes with `data-theme` on the `<html>` element.
 */
@theme {
  /* Surfaces: mode-dependent (section 4.3) */
  --color-background: var(--mode-background);
  --color-deep-background: var(--mode-deep-background);
  --color-surface: var(--mode-surface);
  --color-surface-2: var(--mode-surface-2);
  --color-surface-3: var(--mode-surface-3);
  --color-border: var(--mode-border);
  --color-control-border: var(--mode-control-border);

  /* Text: mode-dependent */
  --color-text: var(--mode-text);
  --color-text-2: var(--mode-text-2);
  --color-text-3: var(--mode-text-3);
  --color-text-4: #6b7f9b;               /* the same in both modes */

  /* Action blue: identity. Its shade changes with the mode (section 4.2) */
  --color-primary: var(--mode-primary);
  --color-primary-hover: var(--mode-primary-hover);
  --color-primary-active: var(--mode-primary-active);
  --color-primary-text: var(--mode-primary-text);
  --color-primary-subtle: var(--mode-primary-subtle);
  --color-primary-border: var(--mode-primary);
  --color-link: var(--mode-primary-text);

  /* Semantics: the background and subtle shade change, the meaning does not */
  --color-success: var(--mode-success);
  --color-success-text: var(--mode-success-text);
  --color-success-subtle: var(--mode-success-subtle);
  --color-warning: #8a6413;
  --color-warning-text: var(--mode-warning-text);
  --color-warning-subtle: var(--mode-warning-subtle);
  --color-error: #a83232;
  --color-error-text: var(--mode-error-text);
  --color-error-subtle: var(--mode-error-subtle);
  --color-info-text: var(--mode-primary-text);

  /* Typography: section 5 */
  --font-sans: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
  --font-mono: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace;
  --text-xs: 13px;
  --text-xs--line-height: 18px;
  --text-sm: 14px;
  --text-sm--line-height: 20px;
  --text-base: 16px;
  --text-base--line-height: 24px;
  --text-lg: 18px;
  --text-lg--line-height: 26px;
  --text-xl: 24px;
  --text-xl--line-height: 32px;
  --text-2xl: 32px;
  --text-2xl--line-height: 40px;

  /* Spacing: the unit every numeric utility is derived from (section 6) */
  --spacing: 0.3125rem;

  /* Radius: the Tailwind scale is set to zero (section 3.2) */
  --radius: 0px;
  --radius-xs: 0px;
  --radius-sm: 0px;
  --radius-md: 0px;
  --radius-lg: 0px;
  --radius-xl: 0px;
  --radius-2xl: 0px;
  --radius-3xl: 0px;
  --radius-4xl: 0px;

  /* Allowed radius, with a named token */
  --radius-badge: 2px;
  --radius-bar: 2px;
}

/* Default mode: dark */
:root,
[data-theme='dark'] {
  color-scheme: dark;

  --mode-background: #0d1626;
  --mode-deep-background: #080e1a;
  --mode-surface: #15223a;
  --mode-surface-2: #1b2b47;
  --mode-surface-3: #23354f;
  --mode-border: #26364f;
  --mode-control-border: #5a7299;
  --mode-text: #f4f8fd;
  --mode-text-2: #c2d0e2;
  --mode-text-3: #92a5be;
  --mode-primary: #2a6fd4;
  --mode-primary-hover: #2159b0;
  --mode-primary-active: #1b4a93;
  --mode-primary-text: #8ab4f0;
  --mode-primary-subtle: #16294a;
  --mode-success: #2e7d52;
  --mode-success-text: #8fd3ae;
  --mode-success-subtle: #14301f;
  --mode-warning-text: #e3bc63;
  --mode-warning-subtle: #332611;
  --mode-error-text: #ee8f8b;
  --mode-error-subtle: #3a1a1a;
}

/* Light mode */
[data-theme='light'] {
  color-scheme: light;

  --mode-background: #f4f6f9;
  --mode-deep-background: #e4e8ef;
  --mode-surface: #ffffff;
  --mode-surface-2: #eef1f6;
  --mode-surface-3: #e2e7ef;
  --mode-border: #d3dae4;
  --mode-control-border: #728599;
  --mode-text: #0d1626;
  --mode-text-2: #2a3a52;
  --mode-text-3: #4d5f78;
  --mode-primary: #1d5fbf;
  --mode-primary-hover: #174c99;
  --mode-primary-active: #123d7d;
  --mode-primary-text: #174c99;
  --mode-primary-subtle: #e3ecfa;
  --mode-success: #1f6b45;
  --mode-success-text: #12502f;
  --mode-success-subtle: #dcf0e4;
  --mode-warning-text: #6b4c0c;
  --mode-warning-subtle: #f8eed6;
  --mode-error-text: #8f2626;
  --mode-error-subtle: #f8e2e2;
}
```

### 15.1 Why the radius scale is set to zero

`[DECIDED]` In Tailwind 4, `rounded` resolves to `var(--radius)` and `rounded-sm` to
`var(--radius-sm)`, through `rounded-4xl`. **Setting the scale to zero makes any radius
utility from the default scale produce a square corner**, regardless of what is written.

That makes the section 3.2 rule **enforced by construction**, not convention: a
`rounded-lg` written by mistake or copied from another project produces a square, not a
design violation.

The three cases that do use a radius use **custom tokens** that do not depend on the scale:

| Token | Application | Use |
|---|---|---|
| `rounded-badge` | `border-radius: 2px` | The status badge |
| `rounded-bar` | `border-radius: 2px` | The progress bar |
| `rounded-full` | `border-radius: calc(infinity * 1px)` | The avatar and the switch knob. **This is a static Tailwind value, not part of the scale**, so setting the scale to zero does not affect it |

`rounded-full` is therefore the only way to make a circle in the project, and is used
only in the two components listed in the section 3.2 table.

### 15.2 What is already applied

`[DECIDED]` The section 15 tokens **are already in `frontend/src/styles.css`**, with the
radius scale set to zero, `color-scheme: dark`, and the global focus ring. The applied
theme is the one in section 4.

From the existing code:

- The `rounded` classes in `LoginView.vue` and `ChangePasswordView.vue` **were removed**
  when both screens migrated to the tokens.
- `TextField` and `Button` from the sign-in screen **were moved out of the view** and now
  live in `frontend/src/components/`. They are the foundation for all screens: the next
  component that needs them imports them rather than rewriting them.

What **remains** is the rest of the section 10 inventory. Each component is created when
the user story that needs it is implemented, not before: an unused component is code to
maintain with no product to show for it.

`TextField` and `Button` are created **now**, because the sign-in screen is the first one
to exist and the one whose elements are reused the most.

---

## 16. Verification

`[DECIDED]` The rules in this document are checked, not assumed.

### 16.1 The verifier

There is a command that checks them:

```bash
cd frontend
npm run build
```

The design verifier **also runs as part of
`npm run build`**: a build that does not include design checks reports success with a
broken design, the same error the repository already avoids in the backend.

The verifier does three things:

1. **Searches the code** for rule violations that can happen by accident: blur,
   semitransparent backgrounds, shadows, gradients, and emoji. Comments are ignored: the
   name of a prohibited class in a comment explaining the rule is not a violation.
2. **Compiles Tailwind** with the actual `@theme` block from `styles.css` and checks that
   the radius scale produces square corners and that the three allowed cases retain their
   radius. It does not inspect the text; it inspects the resulting CSS.
3. **Calculates contrast** for token pairs in both modes and checks that the text scale
   remains a scale.

Verified on 2026-11-28 with Tailwind 4.3.5: the twelve radius utilities behave as
described in section 15.1 (`rounded`, `rounded-sm` through `rounded-4xl` produce square
corners; `rounded-full` retains `calc(infinity * 1px)`; `rounded-badge` and
`rounded-bar` produce 2 px).

### 16.2 What each rule checks

| Rule | How it is checked |
|---|---|
| No glassmorphism | No `backdrop-blur` or `backdrop-filter` classes or semitransparent backgrounds in `frontend/src` |
| Radius scale set to zero | The `@theme` block in `styles.css` sets `--radius*` to `0px`, and compilation confirms that `rounded`, `rounded-lg`, and `rounded-4xl` produce square corners |
| Radius only where appropriate | `rounded-full` only on the theme toggle and its knob; `rounded-badge` and `rounded-bar` only in their components |
| No shadows | No `shadow-*` or `drop-shadow*` classes in `frontend/src` |
| No gradients | No `bg-gradient-*` or `linear-gradient` in `frontend/src` |
| No emoji | No emoji in code or UI text |
| Contrast | WCAG calculation on token pairs: 4.5:1 for text and 3:1 for control borders, across **all four surfaces** in each mode, not just the background |
| Text scale | The tint (blue channel minus red channel) of `--color-text-4` must be **less** than that of `--color-text-3` |
| System typography | No fonts loaded over the network: no `@font-face` or `<link>` to a font CDN |
| Spacing unit | `--spacing` is declared in the `@theme` block. The verifier does not measure it: a change of density is a decision (ADR-80), not an accident, and a pixel threshold in a script would turn a documented decision into a failing build |
| Custom theme | `color-scheme: dark` in `styles.css`, not `light dark` |

> **The progression of the text scale is measured by tint, not contrast.** It is the
> only check that cannot be resolved with the contrast ratio, and it is worth understanding
> why: `--color-text-3` is blue and `--color-text-4` is neutral gray. They have nearly
> the same luminance, so their contrast ratio is always ~1.00:1. What distinguishes them
> is tint, and that is what is checked. A contrast ratio of 1.00 between two levels is
> **not** an accessibility problem; it is a visual hierarchy problem, measured another way.

`color-scheme` is checked manually: it is a value, not a rule that can be violated by
accident.

> **A component that violates one of these rules is not merged.** If an exception is
> genuinely needed, document it in section 3 of this document, with its rationale, not
> in the code.

---

## 17. Relationship to the other documents

| Document | What it provides |
|---|---|
| [PRODUCT-CONTEXT.md](PRODUCT-CONTEXT.md) | The product: what it does and for whom. The requirements that give rise to the screens |
| [ARCHITECTURE.md](ARCHITECTURE.md) | The system architecture. Section 1.3 describes the frontend stack |
| [../SKILL.md](../SKILL.md) | The 9 code contracts. Section 11 covers frontend conventions: structure rules, the HTTP client, and browser mode |
| [HU/](HU/INDEX.md) | The behavior of each screen: happy paths, error paths, and acceptance criteria |
| [ANALYSIS-RESULT-CONTRACT.md](ANALYSIS-RESULT-CONTRACT.md) | The shape of a risk. This is what is displayed on the results screen |
| [../CHECKLIST.md](../CHECKLIST.md) | The gates. Gate 7 is for the frontend |

### 17.1 What this document inherits

- **From section 11 of `SKILL.md`:** `<script setup>` with the Composition API, strict
  TypeScript, the HTTP client centralizes the token, global state in Pinia, no `any`, and
  components do not call the API when a store does it.
- **From ADR-06 and ADR-19:** ETL and the LLM run in the browser, in a Web Worker.
  Progress is reported to the server and determined by the server. **This project's UI
  must display a long-running process**: the analysis progress view and the model download dialog
  are part of the design, not decoration.

### 17.2 What this document leaves open

| Question | Where it is noted |
|---|---|
| How many records per page and whether the table uses virtualization | Depends on HU-09. The table will be designed with server-side pagination |
| The name of the active organization in the top bar | Open as PP-28: `ProfileResource` carries `organization_id` and no name. Until the contract provides it, nothing is drawn in its place |
| The exact density of the results screen | Depends on HOW MUCH of a risk is displayed (PP-13) |

What is **not** left open, and why:

| Topic | Decision |
|---|---|
| Light mode | **Yes, there are two modes.** See 4 and 4.5 |
| Component library | None. The components are custom. See section 10 |
| Native control theme | Styled with the theme variables, not left to the system. See 4.5 |
| Corner radius | Decided per component. See 3.2 and 15.1 |
| Sidebar collapse | Decided by ADR-81: below `lg` the sidebar is a drawer, from `lg` it is a column. See section 18 |

---

## 18. Responsive behavior

`[DECIDED]` (ADR-81) The application is used on a desktop, a tablet, and a phone. On a phone
the reader **consults and decides**; technical configuration is designed for a desktop. The
rules are few and explicit, because a responsive layout is a decision, not a reflex.

### 18.1 Breakpoints

Tailwind's own breakpoints are the scale; the application does not define its own.

| Width | Layout |
|---|---|
| Below `sm` (640 px) | One column. The top bar keeps the brand, the drawer toggle, the mode switch, and sign out; the user's name and role are hidden, as are the "Light" and "Dark" labels of the switch |
| `sm` to `lg` (640 to 1024 px) | One column. The top bar shows the name and the role |
| From `lg` (1024 px) | The sidebar is a column of the layout and the content area has its full padding |

### 18.2 The sidebar is a drawer below `lg`

- A fixed 260 px sidebar leaves 100 px of content at 360 px, so below `lg` the sidebar is
  **hidden** and a toggle in the top bar opens it over the content.
- The open drawer has the **same opaque 70% veil** a dialog uses (section 7). It is the only
  other element that floats above content, and for the same reason: it is modal while open.
- The drawer **closes when the route changes** and when `Escape` is pressed. A drawer that
  stays open covers the screen the reader asked for.
- The toggle declares `aria-expanded`, `aria-controls`, and a label that names what it does.
- From `lg` the sidebar is a column again and the toggle is not drawn. The drawer state is
  not persisted: it belongs to a narrow screen, not to the person.

### 18.3 What never scrolls sideways

- **The page never scrolls sideways.** A wide element scrolls **inside its own container**:
  a table inside its panel, a dialog inside its own body.
- `Panel` scrolls its content horizontally, so a table keeps its columns and the panel keeps
  its title. A view does not add its own wrapper for that.
- **A long word wraps.** A file name has no spaces: a title or a metadata line that carries
  one uses `break-words` inside a `min-w-0` container, so the word breaks instead of pushing
  the screen wider.

### 18.4 Touch

- The control height of section 6 (40 px) is the target size of every control: buttons,
  fields, selectors, pagination, and the drawer toggle. A phone is not a reason to enlarge
  the interface further; the management scale already covers it.
- A text link inside a list or a table cell keeps the height of its line. The row around it
  is the tap area of the destination it opens, not the link alone.

### 18.5 What a phone does not do

Technical configuration — the model, the templates, the organization, and the users — is
designed for a desktop: it is a long form with precise values, and a phone is the wrong place
to change it. Those screens remain reachable and functional on a phone; nothing is hidden and
no permission changes. What the phone is for is **consulting and deciding**: the attention
inbox, the findings, the follow-ups, and the acceptances.

