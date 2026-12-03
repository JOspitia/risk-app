/**
 * Verifier of the frontend design system.
 *
 * It checks, against the real code, the rules of
 * `docs/FRONTEND-ARCHITECTURE.md`. It is not a guide: it is what decides
 * whether a component complies or not.
 *
 * Usage:
 *
 *     npm run verify:design
 *
 * It fails (exit code 1) when it finds a violation or when a mandatory rule
 * is not implemented. That is why it fails today: the `@theme` block with
 * the zero radius scale is not in `styles.css` yet.
 */

import { readFileSync, readdirSync, statSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

import { compile } from 'tailwindcss'

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const SRC = join(ROOT, 'src')
const STYLES = join(SRC, 'styles.css')

const problems = []

function problem(rule, file, detail) {
  problems.push({ rule, file, detail })
}

// ---------------------------------------------------------------------------
// 1. Walk the code files
// ---------------------------------------------------------------------------

/** The files where there can be interface code. */
const EXTENSIONS = new Set(['.vue', '.ts', '.css'])

function codeFiles(directory) {
  const foundFiles = []
  for (const entry of readdirSync(directory)) {
    const filePath = join(directory, entry)
    if (statSync(filePath).isDirectory()) {
      foundFiles.push(...codeFiles(filePath))
      continue
    }
    const dot = filePath.lastIndexOf('.')
    if (dot > -1 && EXTENSIONS.has(filePath.slice(dot))) {
      foundFiles.push(filePath)
    }
  }
  return foundFiles
}

const FILES = codeFiles(SRC)

/** Line number of the first match. */
function lineOf(text, index) {
  return text.slice(0, index).split('\n').length
}

/**
 * Removes the comments before searching.
 *
 * Without this, the verifier finds the rules **inside the comments that
 * explain them**: the name of a forbidden class written in a comment would
 * be a violation. Comments are not code.
 */
function withoutComments(text, extension) {
  let clean = text.replace(/\/\*[\s\S]*?\*\//g, (block) => block.replace(/[^\n]/g, ' '))
  if (extension === '.css') {
    return clean
  }
  // One-line comment. The `(?![:/])` avoids cutting an `https://`.
  clean = clean.replace(/\/\/(?![:/])[^\n]*/g, (line) => line.replace(/[^\n]/g, ' '))
  if (extension === '.vue') {
    clean = clean.replace(/<!--[\s\S]*?-->/g, (block) => block.replace(/[^\n]/g, ' '))
  }
  return clean
}

// ---------------------------------------------------------------------------
// 2. Rules that are checked by searching the code
// ---------------------------------------------------------------------------

/**
 * Each rule is a name, the regular expression that searches the violation
 * and the reason. The first three are the ones of section 3 of the document;
 * the fourth and the fifth, the ones of section 3.3.
 */
const CODE_RULES = [
  {
    name: `No glassmorphism (3.1)`,
    reason: `The blur and the translucency are the effect. The depth goes with borders.`,
    pattern: /\bbackdrop-(blur|filter|brightness|contrast|saturate|opacity)\b/,
  },
  {
    name: `No semi-transparent background (3.1)`,
    reason: `A color with alpha is translucency. Only the dialog overlay may have it.`,
    pattern: /\b(?:bg|text|border|from|via|to|ring|outline|divide|fill|stroke|shadow|accent|caret|decoration|placeholder)-[a-zA-Z0-9#()[\]._-]+\/\d{1,3}\b/,
    exception: /overlay/,
  },
  {
    name: `No shadow (7)`,
    reason: `The depth is built with 1 pixel borders, not with shadows.`,
    pattern: /\b(?:shadow|drop-shadow)-[a-zA-Z0-9-]+\b/,
  },
  {
    name: `No gradient (3.3)`,
    reason: `The palette is solid. A decorative gradient is the mark of a generated interface.`,
    pattern: /\b(?:bg|from|via|to)-gradient-[a-zA-Z0-9-]+\b|\blinear-gradient\b|\bradial-gradient\b|\bconic-gradient\b/,
  },
  {
    name: `No emoji (3.3, 14)`,
    reason: `The icons are monochrome SVG. An emoji in an administrative interface is an oversight.`,
    pattern: /\p{Extended_Pictographic}/u,
  },
]

for (const file of FILES) {
  const raw = readFileSync(file, 'utf8')
  const dot = file.lastIndexOf('.')
  const text = withoutComments(raw, file.slice(dot))
  const name = relative(ROOT, file)

  for (const rule of CODE_RULES) {
    // `matchAll` requires a global pattern.
    const pattern = new RegExp(rule.pattern.source, `${rule.pattern.flags}g`)
    for (const match of text.matchAll(pattern)) {
      if (rule.exception && rule.exception.test(match[0])) {
        continue
      }
      problem(
        rule.name,
        `${name}:${lineOf(text, match.index)}`,
        `${match[0]} -- ${rule.reason}`,
      )
    }
  }
}

// ---------------------------------------------------------------------------
// 3. The radius: by construction, not by convention (15.1)
// ---------------------------------------------------------------------------

const css = readFileSync(STYLES, 'utf8')

/** Extracts the `@theme { ... }` block from the stylesheet. */
function themeBlock(text) {
  const start = text.indexOf('@theme')
  if (start === -1) {
    return null
  }
  const from = text.indexOf('{', start)
  if (from === -1) {
    return null
  }
  let level = 0
  for (let i = from; i < text.length; i += 1) {
    if (text[i] === '{') level += 1
    if (text[i] === '}') {
      level -= 1
      if (level === 0) {
        return text.slice(from + 1, i)
      }
    }
  }
  return null
}

const theme = themeBlock(css)

if (theme === null) {
  problem(
    `The zero radius scale (15.1)`,
    'src/styles.css',
    `There is no @theme block. Without it, the color tokens and the radius scale do not exist.`,
  )
} else {
  // The default Tailwind scale, from `--radius` to `--radius-4xl`.
  const SCALE = [
    'radius',
    'radius-xs',
    'radius-sm',
    'radius-md',
    'radius-lg',
    'radius-xl',
    'radius-2xl',
    'radius-3xl',
    'radius-4xl',
  ]
  for (const name of SCALE) {
    const found = theme.match(new RegExp(`--${name}:\\s*([^;]+);`))
    if (!found) {
      problem(
        `The zero radius scale (15.1)`,
        'src/styles.css',
        `Missing --${name} in the @theme block.`,
      )
      continue
    }
    if (found[1].trim() !== '0px') {
      problem(
        `The zero radius scale (15.1)`,
        'src/styles.css',
        `\`--${name}\` is \${found[1].trim()}\`, it must be \`0px\`.`,
      )
    }
  }

  // Compilation check: the scale utilities give square corners, and the own
  // tokens and `rounded-full` keep their radius.
  try {
    const compiler = await compile(`@theme {${theme}}\n@tailwind utilities;`)
    const output = compiler.build([
      'rounded',
      'rounded-lg',
      'rounded-4xl',
      'rounded-none',
      'rounded-full',
      'rounded-badge',
      'rounded-bar',
    ])
    const variables = Object.fromEntries(
      [...output.matchAll(/(--radius[\w-]*):\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]),
    )
    const expected = {
      rounded: '0px',
      'rounded-lg': '0px',
      'rounded-4xl': '0px',
      'rounded-none': '0',
      'rounded-full': 'calc(infinity * 1px)',
      'rounded-badge': '2px',
      'rounded-bar': '2px',
    }
    for (const [utility, value] of Object.entries(expected)) {
      const rule = [...output.matchAll(/\.rounded[\w-]*\s*\{[^}]*\}/g)]
        .map((m) => m[0])
        .find((r) => r.startsWith(`.${utility} `) || r.startsWith(`.${utility}{`) || r.startsWith(`.${utility}\n`))
      if (!rule) {
        problem(
          `The allowed radius (15.1)`,
          'src/styles.css',
          `The utility \`${utility}\` is not generated: its token is missing in @theme.`,
        )
        continue
      }
      const raw = (rule.match(/border-radius:\s*([^;]+);/) ?? [])[1]?.trim()
      const resolved = raw
        ? raw.replace(/var\((--[\w-]+)\)/g, (_, v) => variables[v] ?? `var(${v})`)
        : undefined
      if (resolved !== value) {
        problem(
          `The allowed radius (15.1)`,
          'src/styles.css',
          `\`${utility}\` produces \${resolved}\`, \${value}\` was expected.`,
        )
      }
    }
  } catch (error) {
    problem(
      `The zero radius scale (15.1)`,
      'src/styles.css',
      `Tailwind did not compile the @theme block: ${error.message}`,
    )
  }
}

// ---------------------------------------------------------------------------
// 4. The contrast of the two modes (4.3)
// ---------------------------------------------------------------------------

/**
 * Calculates the contrast ratio of two colors, with the WCAG 2.x formula.
 *
 * @param {string} one color `#rrggbb`
 * @param {string} two color `#rrggbb`
 * @returns {number} the contrast ratio
 */
function contrast(one, two) {
  const luminance = (color) => {
    const value = color.replace('#', '')
    const channels = [0, 2, 4].map((i) => parseInt(value.slice(i, i + 2), 16) / 255)
    const linear = (c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
    const [r, g, b] = channels.map(linear)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const a = luminance(one)
  const b = luminance(two)
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
}

/** The color that a variable of the stylesheet declares. */
function valueOf(css, variable) {
  const found = css.match(new RegExp(`${variable}:\\s*(#[0-9a-fA-F]{6})`))
  return found ? found[1].toLowerCase() : null
}

/**
 * The tint of a color: the difference between the blue channel and the red
 * one.
 *
 * A neutral gray has a tint of 0. A blue has a positive tint. That is what
 * tells the fourth level of the text scale apart from the third one.
 */
function tintOf(color) {
  const value = color.replace('#', '')
  const red = parseInt(value.slice(0, 2), 16)
  const blue = parseInt(value.slice(4, 6), 16)
  return blue - red
}

/**
 * The contrast checks, per token.
 *
 * Each entry says which color goes over which one, and the minimum it has
 * to give.
 */
const COMPARISONS = [
  { on: `--mode-text`, with: `--mode-background`, min: 4.5, what: `emphasis text` },
  { on: '--mode-text-2', with: '--mode-background', min: 4.5, what: 'body text' },
  { on: '--mode-text-3', with: '--mode-background', min: 4.5, what: 'secondary text' },
  { on: '--mode-text-2', with: '--mode-surface', min: 4.5, what: 'body text on panel' },
  { on: '--mode-text-3', with: '--mode-surface', min: 4.5, what: 'secondary text on panel' },
  { on: '--mode-text-3', with: '--mode-surface-2', min: 4.5, what: 'secondary text on header' },
  { on: '--mode-text-3', with: '--mode-surface-3', min: 4.5, what: 'secondary text on selected item' },
  { on: '--mode-text-4', with: '--mode-background', min: 4.5, what: 'subdued text' },
  { on: '--mode-text-4', with: '--mode-surface', min: 4.5, what: 'subdued text on panel' },
  { on: '--mode-text-4', with: '--mode-surface-2', min: 4.5, what: 'subdued text on header' },
  { on: '--mode-text-4', with: '--mode-surface-3', min: 4.5, what: 'subdued text on selected item' },
  { on: '--mode-primary-text', with: '--mode-background', min: 4.5, what: 'blue text' },
  { on: '--mode-primary-text', with: '--mode-surface', min: 4.5, what: 'blue text on panel' },
  { on: '--mode-primary-text', with: '--mode-surface-2', min: 4.5, what: 'blue text on header' },
  { on: `--mode-control-border`, with: `--mode-background`, min: 3, what: `control border` },
  { on: `--mode-control-border`, with: `--mode-surface`, min: 3, what: `control border on panel` },
  { on: `--mode-success-text`, with: `--mode-success-subtle`, min: 4.5, what: `success text` },
  { on: `--mode-warning-text`, with: `--mode-warning-subtle`, min: 4.5, what: `warning text` },
  { on: `--mode-error-text`, with: `--mode-error-subtle`, min: 4.5, what: `error text` },
  { on: '--mode-primary-text', with: '--mode-primary-subtle', min: 4.5, what: 'blue text on subtle blue' },
]

/** The two modes, with the CSS block that defines them. */
const MODES = [
  { name: 'dark', block: /:root,\s*\n\[data-theme='dark'\]\s*\{([\s\S]*?)\n\}/ },
  { name: 'light', block: /\[data-theme='light'\]\s*\{([\s\S]*?)\n\}/ },
]

for (const mode of MODES) {
  const found = css.match(mode.block)
  if (!found) {
    problem(
      `The two modes (4.5)`,
      'src/styles.css',
      `The block of mode \`${mode.name}\` is not found.`,
    )
    continue
  }

  const block = found[1]
  const colors = {}
  for (const name of [...COMPARISONS.flatMap((c) => [c.on, c.with])]) {
    const value = valueOf(block, name)
    if (value === null) {
      problem(
        `The two modes (4.5)`,
        'src/styles.css',
        `Missing \`${name}\` in mode \`${mode.name}\`.`,
      )
    }
    colors[name] = value
  }

  for (const comparison of COMPARISONS) {
    const one = colors[comparison.on]
    const two = colors[comparison.with]
    if (!one || !two) {
      continue
    }
    const value = contrast(one, two)
    if (value < comparison.min) {
      problem(
        `The two modes (4.5)`,
        'src/styles.css',
        `Mode \`${mode.name}\`: ${comparison.what} (${comparison.on} over ${comparison.with}) gives ${value.toFixed(2)}:1, minimum ${comparison.min}:1`,
      )
    }
  }

  // The white text on the primary button, in both modes.
  const primary = valueOf(block, '--mode-primary')
  if (primary !== null) {
    const value = contrast('#ffffff', primary)
    if (value < 4.5) {
      problem(
        `The two modes (4.5)`,
        'src/styles.css',
        `: white over the primary button gives ${value.toFixed(2)}:1, minimum 4.5:1`,
      )
    }
  }

  // The text scale has to remain a scale.
  //
  // The contrast guarantees that `text-4` can be read. It does not
  // guarantee that it reads **different** from `text-3`: if both colors
  // match, there is contrast but no hierarchy, and the fourth level of the
  // scale stops existing.
  //
  // The progression is NOT measured with the contrast ratio. `text-3` is a
  // blue and `text-4` is a neutral gray: they have almost the same
  // luminance (that is why the ratio gives ~1.00:1), and what tells them
  // apart is the **tint**. That is why the check measures the difference
  // between channels: the tint of `text-4` has to be smaller than the one
  // of `text-3`.
  const text3 = valueOf(block, '--mode-text-3')
  const text4 = valueOf(block, '--mode-text-4')
  if (text3 !== null && text4 !== null) {
    const tint3 = tintOf(text3)
    const tint4 = tintOf(text4)
    if (tint4 >= tint3) {
      problem(
        `The text scale (4.1)`,
        'src/styles.css',
        `Mode \`${mode.name}\`: \`--mode-text-4\` (${text4}) has a tint of ${tint4} and \`--mode-text-3\` (${text3}) one of ${tint3}. The fourth has to be more neutral than the third, or the two read the same.`,
      )
    }
  }
}

// ---------------------------------------------------------------------------
// 5. The allowed radius only where it belongs (3.2)
// ---------------------------------------------------------------------------

/** Components that may use `rounded-full`. */
const WITH_CIRCLE = ['Avatar', 'ThemeToggle', 'RiskDetailsDialog']

for (const file of FILES) {
  const raw = readFileSync(file, 'utf8')
  const dot = file.lastIndexOf('.')
  const text = withoutComments(raw, file.slice(dot))
  const name = relative(ROOT, file)

  for (const match of text.matchAll(/\brounded-full\b/g)) {
    if (!WITH_CIRCLE.some((c) => name.includes(c))) {
      problem(
        `The radius only where it belongs (3.2)`,
        `${name}:${lineOf(text, match.index)}`,
        `\`rounded-full\` can only be used in ${WITH_CIRCLE.join(' and ')}.`,
      )
    }
  }
}

// ---------------------------------------------------------------------------
// 6. No raw payload on a reading surface (14, ADR-79)
// ---------------------------------------------------------------------------

/** The ranges of the `<template>` blocks of a single-file component. */
function templateRanges(text) {
  const ranges = []
  for (const match of text.matchAll(/<template[^>]*>/g)) {
    const start = match.index + match[0].length
    const end = text.indexOf('</template>', start)
    ranges.push([start, end === -1 ? text.length : end])
  }
  return ranges
}

for (const file of FILES) {
  if (!file.endsWith('.vue')) {
    continue
  }
  const raw = readFileSync(file, 'utf8')
  const text = withoutComments(raw, '.vue')
  const name = relative(ROOT, file)
  const ranges = templateRanges(text)

  for (const match of text.matchAll(/JSON\.stringify\(/g)) {
    const insideTemplate = ranges.some(([start, end]) => match.index >= start && match.index < end)
    if (!insideTemplate) {
      continue
    }
    problem(
      `No raw payload on a reading surface (14)`,
      `${name}:${lineOf(text, match.index)}`,
      `A payload dump belongs to a developer tool, not to a screen. Show the fields with their labels.`,
    )
  }
}

// ---------------------------------------------------------------------------
// 7. Report
// ---------------------------------------------------------------------------

console.log(`Files reviewed: ${FILES.length}`)

if (problems.length === 0) {
  console.log('No violations: the code complies with the design system.')
  process.exit(0)
}

console.log(`\nProblems: ${problems.length}\n`)
for (const p of problems) {
  console.log(`  [${p.rule}]`)
  console.log(`      ${p.file}`)
  console.log(`      ${p.detail}\n`)
}
process.exit(1)
