/**
 * Verifier of the reusable component inventory (Gate 7 of `CHECKLIST.md`).
 *
 * It checks two things against the real code:
 *
 * 1. **The inventory exists.** Every component of section 10 of
 *    `docs/FRONTEND-ARCHITECTURE.md` has its file in
 *    `frontend/src/components/`. The list of components is read from the
 *    document: the document is the source of truth, not this file.
 * 2. **The screens do not reimplement it.** A view does not draw its own
 *    button, field, table, or cell: it uses the component. A screen that
 *    draws its own is a second implementation of the same thing, and the
 *    design system says there is one.
 *
 * Usage:
 *
 *     npm run verify:components
 *
 * It fails (exit code 1) when it finds a violation.
 */

import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SRC = join(ROOT, 'src')
const COMPONENTS = join(SRC, 'components')
const VIEWS = join(SRC, 'views')
const DOC = resolve(ROOT, '..', 'docs', 'FRONTEND-ARCHITECTURE.md')

const problems = []

function problem(rule, file, detail) {
  problems.push({ rule, file, detail })
}

// ---------------------------------------------------------------------------
// 1. The inventory of the document
// ---------------------------------------------------------------------------

/**
 * The components of section 10, read from the document.
 *
 * The first column of the table of section 10 names the component. The
 * document is the source of truth: a component that is added to the
 * document has to be added to the implementation below, and the verifier
 * says so when it is missing.
 *
 * Only the inventory table counts. The subsections (10.1 form fields, 10.2
 * buttons, 10.3 slider) describe the rules of the components and carry
 * their own tables: the variants of a button and the parts of a slider are
 * not components of the inventory.
 */
function inventoryNames() {
  const document_ = readFileSync(DOC, 'utf8')
  const start = document_.indexOf('## 10. Component inventory')
  if (start === -1) {
    problem(
      'The component inventory (10)',
      relative(ROOT, DOC),
      'Section 10 is not in the document: the inventory cannot be read.',
    )
    return []
  }
  const rest = document_.slice(start)
  const end = [rest.indexOf('\n### '), rest.indexOf('\n## ')]
    .filter((index) => index !== -1)
    .sort((a, b) => a - b)[0]
  const section = end === undefined ? rest : rest.slice(0, end)

  const names = []
  for (const line of section.split('\n')) {
    const cells = line.split('|')
    if (cells.length < 4) continue
    const name = cells[1].replace(/`/g, '').trim()
    if (name === '' || name === 'Component' || /^-+$/.test(name)) continue
    names.push(name)
  }
  return names
}

/**
 * The file that implements each component of the inventory.
 *
 * The name in the document and the name of the file are not always the same:
 * the analysis progress view is a view, and its file says so.
 */
const IMPLEMENTATION = {
  AppShell: 'AppShell.vue',
  Panel: 'Panel.vue',
  PanelTitle: 'PanelTitle.vue',
  DataTable: 'DataTable.vue',
  TableColumn: 'TableColumn.vue',
  AttentionList: 'AttentionList.vue',
  MetricCard: 'MetricCard.vue',
  MetricWidget: 'MetricWidget.vue',
  MetricChart: 'MetricChart.vue',
  AnalyticsTemplate: 'AnalyticsTemplate.vue',
  ReportInspector: 'ReportInspector.vue',
  ReportToolbar: 'ReportToolbar.vue',
  ReportDataTable: 'ReportDataTable.vue',
  TextField: 'TextField.vue',
  SelectField: 'SelectField.vue',
  TextAreaField: 'TextAreaField.vue',
  Button: 'Button.vue',
  LinkButton: 'LinkButton.vue',
  Toolbar: 'Toolbar.vue',
  Pagination: 'Pagination.vue',
  StatusBadge: 'StatusBadge.vue',
  ProgressBar: 'ProgressBar.vue',
  EmptyState: 'EmptyState.vue',
  InlineNotice: 'InlineNotice.vue',
  Dialog: 'Dialog.vue',
  ThemeToggle: 'ThemeToggle.vue',
  Loading: 'Loading.vue',
  ModelDownloadDialog: 'ModelDownloadDialog.vue',
  ModelOnDevice: 'ModelOnDevice.vue',
  WebGpuNotice: 'WebGpuNotice.vue',
  RiskDetailsDialog: 'RiskDetailsDialog.vue',
  RiskPortfolioList: 'RiskPortfolioList.vue',
  SavedRiskViews: 'SavedRiskViews.vue',
  UserForm: 'UserForm.vue',
  VulnerabilityNavigation: 'VulnerabilityNavigation.vue',
  'the analysis progress view': 'AnalysisProgress.vue',
  SignInPanel: 'SignInPanel.vue',
}

/**
 * The components that section 10.3 defines outside the table.
 *
 * The slider is a component of the design system as well, and it is checked
 * with the same rule.
 */
const ALSO_IN_THE_INVENTORY = ['Slider.vue']

const INVENTORY = inventoryNames()

for (const name of INVENTORY) {
  const file = IMPLEMENTATION[name]
  if (file === undefined) {
    problem(
      'The component inventory (10)',
      relative(ROOT, DOC),
      `The component \`${name}\` of section 10 has no implementation: the verifier does not know which file carries it.`,
    )
    continue
  }
  if (!existsSync(join(COMPONENTS, file))) {
    problem(
      'The component inventory (10)',
      `src/components/${file}`,
      `The component \`${name}\` of section 10 does not exist: the screens would have to draw it themselves.`,
    )
  }
}

for (const file of ALSO_IN_THE_INVENTORY) {
  if (!existsSync(join(COMPONENTS, file))) {
    problem(
      'The component inventory (10.3)',
      `src/components/${file}`,
      'The slider of section 10.3 does not exist.',
    )
  }
}

// ---------------------------------------------------------------------------
// 2. The screens do not reimplement the inventory
// ---------------------------------------------------------------------------

/**
 * The native elements that a component of section 10 replaces.
 *
 * The rule is about the **screen**, not about the component: a component
 * may hold the markup it needs, and a screen may not.
 */
const PRIMITIVES = [
  { tag: 'button', component: 'Button' },
  { tag: 'select', component: 'SelectField' },
  { tag: 'textarea', component: 'TextAreaField' },
  { tag: 'table', component: 'DataTable' },
  { tag: 'th', component: 'TableColumn' },
  { tag: 'td', component: 'TableColumn' },
]

/**
 * The types of input that no component of section 10 covers.
 *
 * The file picker and the checkbox are not form fields of the design
 * system: they keep the native control, and the verifier does not ask for a
 * component that does not exist.
 */
const NATIVE_INPUT_TYPES = ['file', 'checkbox', 'radio', 'hidden']

/** Removes the comments before searching. */
function withoutComments(text) {
  let clean = text.replace(/\/\*[\s\S]*?\*\//g, (block) => block.replace(/[^\n]/g, ' '))
  clean = clean.replace(/\/\/(?![:/])[^\n]*/g, (line) => line.replace(/[^\n]/g, ' '))
  return clean.replace(/<!--[\s\S]*?-->/g, (block) => block.replace(/[^\n]/g, ' '))
}

/** Line number of the first match. */
function lineOf(text, index) {
  return text.slice(0, index).split('\n').length
}

const VIEW_FILES = readdirSync(VIEWS)
  .filter((file) => file.endsWith('.vue'))
  .map((file) => join(VIEWS, file))

for (const file of VIEW_FILES) {
  const raw = readFileSync(file, 'utf8')
  const text = withoutComments(raw)
  const name = relative(ROOT, file)

  for (const primitive of PRIMITIVES) {
    const pattern = new RegExp(`<${primitive.tag}(?=[\\s>])`, 'g')
    for (const match of text.matchAll(pattern)) {
      problem(
        'The screens do not reimplement the inventory (10)',
        `${name}:${lineOf(text, match.index)}`,
        `A screen does not draw its own \`<${primitive.tag}>\`: it uses \`${primitive.component}\`.`,
      )
    }
  }

  for (const match of text.matchAll(/<input\b[^>]*>/g)) {
    const type = /type\s*=\s*"([^"]*)"/.exec(match[0])?.[1] ?? 'text'
    if (NATIVE_INPUT_TYPES.includes(type)) {
      continue
    }
    problem(
      'The screens do not reimplement the inventory (10)',
      `${name}:${lineOf(text, match.index)}`,
      `A screen does not draw its own \`<input>\`: it uses \`TextField\`.`,
    )
  }
}

// ---------------------------------------------------------------------------
// 3. The inventory describes every component
// ---------------------------------------------------------------------------

/**
 * Every component of `src/components/` is in the inventory.
 *
 * The inventory of section 10 is a contract with the people who read the
 * screens: it says what the system has. A component that the document does
 * not describe is a component nobody knows about, and the next reader cannot
 * tell whether it is part of the design system or an accident.
 */
const IMPLEMENTED_FILES = new Set([
  ...Object.values(IMPLEMENTATION),
  ...ALSO_IN_THE_INVENTORY,
])

for (const file of readdirSync(COMPONENTS).sort()) {
  if (!file.endsWith('.vue')) continue
  if (!IMPLEMENTED_FILES.has(file)) {
    problem(
      'The component inventory (10)',
      `src/components/${file}`,
      `The component \`${file}\` is not in the inventory of section 10: the document does not describe it.`,
    )
  }
}

// ---------------------------------------------------------------------------
// 4. Report
// ---------------------------------------------------------------------------

console.log(`Components checked: ${INVENTORY.length + ALSO_IN_THE_INVENTORY.length}`)
console.log(`Views reviewed: ${VIEW_FILES.length}`)

if (problems.length === 0) {
  console.log('No violations: the inventory exists and no screen reimplements it.')
  process.exit(0)
}

console.log(`\nProblems: ${problems.length}\n`)
for (const p of problems) {
  console.log(`  [${p.rule}]`)
  console.log(`      ${p.file}`)
  console.log(`      ${p.detail}\n`)
}
process.exit(1)
