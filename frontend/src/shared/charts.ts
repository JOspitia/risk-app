/**
 * The catalog of chart types and the palettes of the report template.
 *
 * Pure helpers: no Vue, no Chart.js, no DOM. They answer three questions the
 * component needs before it draws anything:
 *
 * - **Which colors** does a palette produce in a mode (`chartColors`)?
 * - **How** is a visual drawn: which Chart.js type, which axis, stacked or
 *   not, or whether it is not a Chart.js chart at all (`chartConfig`)?
 * - **How is a value written** as text: the short label of the axis, the
 *   formatted number, and the share of a group (`shortLabel`, `formatNumber`,
 *   `formatShare`).
 *
 * The colors are the tokens of `docs/FRONTEND-ARCHITECTURE.md` section 4.3,
 * written here as values because a pure helper cannot read a CSS variable:
 * the component passes the mode, and the mode decides the token.
 */

import type { WidgetVisual } from './metrics'

/** The two modes of the interface. The default of the application is dark. */
export type ChartMode = 'light' | 'dark'

/** The maximum radius the marks accept. The domain accepts at most 2 px. */
export const MAX_MARK_RADIUS = 2

/** The longest name the axis shows. The full name stays in the tooltip. */
export const MAX_AXIS_LABEL = 16

/** The color of a palette with one color: the action blue of the mode. */
const SINGLE_COLORS: Record<ChartMode, string> = {
  dark: '#2a6fd4',
  light: '#1d5fbf',
}

/**
 * The colors of the categories or the series of a mode.
 *
 * Every value is a token of section 4.3: the action blue, the blue used as
 * content, the semantic colors, and the border of a control. The order
 * alternates hue and lightness, so two neighboring marks never read as one.
 */
const CATEGORY_COLORS: Record<ChartMode, string[]> = {
  dark: ['#2a6fd4', '#e3bc63', '#5a7299', '#2e7d52', '#8ab4f0', '#ee8f8b'],
  light: ['#1d5fbf', '#8a6413', '#728599', '#1f6b45', '#174c99', '#a83232'],
}

/**
 * The ramp of the heatmap: from the subtle blue of the mode to its strongest
 * blue. The extremes are `--color-primary-subtle` and the action blue, with
 * the blue used as content between them when the mode has one.
 */
const SEQUENTIAL_RAMPS: Record<ChartMode, string[]> = {
  dark: ['#16294a', '#2a6fd4', '#8ab4f0'],
  light: ['#e3ecfa', '#1d5fbf'],
}

/** How a visual is drawn: a Chart.js chart, or a shape of our own. */
export type ChartKind = 'kpi' | 'chart' | 'heatmap' | 'table'

/** The Chart.js type a visual uses, or `null` when it uses none. */
export type ChartLibraryType = 'bar' | 'line' | 'doughnut'

/** The drawing decisions of a visual. */
export type ChartConfig = {
  /** The shape: a number, a Chart.js chart, a heatmap, or a table. */
  kind: ChartKind
  /** The Chart.js type, or `null` for the shapes Chart.js does not draw. */
  type: ChartLibraryType | null
  /** Whether the index axis is horizontal: the bars grow to the right. */
  horizontal: boolean
  /** Whether the marks stack on one another instead of standing side by side. */
  stacked: boolean
  /** Whether the surface under the line is filled: the area type. */
  fill: boolean
}

/** The text colors and the grid of a mode, for the axes and the labels. */
export type ChartInk = {
  /** The 1 px line of the grid and of the axis. */
  grid: string
  /** The numbers of the value axis. */
  tick: string
  /** The names of the groups. */
  label: string
  /** The surface the marks are drawn on, used to separate two segments. */
  surface: string
}

/** The ink of a mode, read from the tokens of section 4.3. */
const INKS: Record<ChartMode, ChartInk> = {
  dark: { grid: '#26364f', tick: '#92a5be', label: '#c2d0e2', surface: '#15223a' },
  light: { grid: '#d3dae4', tick: '#4d5f78', label: '#2a3a52', surface: '#ffffff' },
}

/** The ink of a mode. */
export function axisColors(mode: ChartMode): ChartInk {
  return INKS[mode]
}

/** Read the three channels of a `#rrggbb` color. */
function channels(color: string): [number, number, number] {
  const value = color.startsWith('#') ? color.slice(1) : color
  const red = Number.parseInt(value.slice(0, 2), 16)
  const green = Number.parseInt(value.slice(2, 4), 16)
  const blue = Number.parseInt(value.slice(4, 6), 16)
  return [red, green, blue]
}

/** Write three channels as `#rrggbb`. */
function hex(red: number, green: number, blue: number): string {
  const channel = (value: number): string =>
    Math.max(0, Math.min(255, Math.round(value)))
      .toString(16)
      .padStart(2, '0')
  return `#${channel(red)}${channel(green)}${channel(blue)}`
}

/** Mix two colors: `ratio` of 0 returns the first, 1 returns the second. */
function mix(from: string, to: string, ratio: number): string {
  const [fromRed, fromGreen, fromBlue] = channels(from)
  const [toRed, toGreen, toBlue] = channels(to)
  return hex(
    fromRed + (toRed - fromRed) * ratio,
    fromGreen + (toGreen - fromGreen) * ratio,
    fromBlue + (toBlue - fromBlue) * ratio,
  )
}

/** Clamp a ratio into the 0 to 1 range. */
function clamp(ratio: number): number {
  if (Number.isNaN(ratio)) return 0
  return Math.max(0, Math.min(1, ratio))
}

/**
 * One color of the sequential ramp of a mode.
 *
 * `ratio` is how strong the value is: 0 is the subtle blue of the mode and 1
 * is its strongest blue.
 */
export function rampColor(mode: ChartMode, ratio: number): string {
  const ramp = SEQUENTIAL_RAMPS[mode]
  const position = clamp(ratio) * (ramp.length - 1)
  const index = Math.floor(position)
  const start = ramp[index]
  const end = ramp[Math.min(index + 1, ramp.length - 1)]
  if (start === undefined || end === undefined) return SINGLE_COLORS[mode]
  return mix(start, end, position - index)
}

/**
 * The text color that reads on a cell of the sequential ramp.
 *
 * The strong end of the ramp is light in dark mode and dark in light mode, so
 * the ink flips with the mode.
 */
export function rampInk(mode: ChartMode, ratio: number): string {
  return clamp(ratio) >= 0.5 ? (mode === 'dark' ? '#0d1626' : '#ffffff') : mode === 'dark' ? '#f4f8fd' : '#0d1626'
}

/**
 * The colors of a palette in a mode, one per mark.
 *
 * - `single` repeats one color: the action blue of the mode.
 * - `category` cycles the colors of the categories, so a group keeps its color
 *   when there are more groups than colors.
 * - `sequential` interpolates the ramp of the mode for the count asked.
 *
 * A palette the domain does not know falls back to `single`, which is the
 * palette a widget starts from.
 */
export function chartColors(palette: string, mode: ChartMode, count: number): string[] {
  const size = Math.max(0, Math.floor(count))
  if (palette === 'category') {
    const colors = CATEGORY_COLORS[mode]
    return Array.from({ length: size }, (_unused, index) => {
      const color = colors[index % colors.length]
      return color ?? SINGLE_COLORS[mode]
    })
  }
  if (palette === 'sequential') {
    if (size === 1) return [rampColor(mode, 1)]
    return Array.from({ length: size }, (_unused, index) => rampColor(mode, index / (size - 1)))
  }
  return Array.from({ length: size }, () => SINGLE_COLORS[mode])
}

/**
 * How a visual is drawn.
 *
 * The type decides everything: which Chart.js type draws it, whether the index
 * axis is horizontal, whether the marks stack, and whether it is a Chart.js
 * chart at all. The heatmap and the table are shapes of our own.
 *
 * A type the domain does not know falls back to `kpi`, the type a widget
 * starts from.
 */
export function chartConfig(visual: WidgetVisual): ChartConfig {
  switch (visual.type) {
    case 'bar':
      return { kind: 'chart', type: 'bar', horizontal: false, stacked: false, fill: false }
    case 'bar_horizontal':
      return { kind: 'chart', type: 'bar', horizontal: true, stacked: false, fill: false }
    case 'bar_stacked':
      return { kind: 'chart', type: 'bar', horizontal: false, stacked: true, fill: false }
    case 'donut':
      return { kind: 'chart', type: 'doughnut', horizontal: false, stacked: false, fill: false }
    case 'line':
      return { kind: 'chart', type: 'line', horizontal: false, stacked: false, fill: false }
    case 'area':
      // An area is a line whose surface is filled: the same marks, and the
      // profile of the series reads as a surface instead of a thread.
      return { kind: 'chart', type: 'line', horizontal: false, stacked: false, fill: true }
    case 'heatmap':
      return { kind: 'heatmap', type: null, horizontal: false, stacked: false, fill: false }
    case 'table':
      return { kind: 'table', type: null, horizontal: false, stacked: false, fill: false }
    default:
      return { kind: 'kpi', type: null, horizontal: false, stacked: false, fill: false }
  }
}

/**
 * The radius of the marks: the bars, the segments, the points.
 *
 * It is the `border_radius` of the visual, which belongs to the plot area and
 * never to the frame of the card. The domain accepts at most 2 px, so a larger
 * value is clamped.
 */
export function markRadius(visual: WidgetVisual): number {
  const radius = visual.border_radius ?? 0
  if (Number.isNaN(radius)) return 0
  return Math.max(0, Math.min(MAX_MARK_RADIUS, radius))
}

/**
 * The name the axis shows. The tooltip, the legend and the table keep the full
 * name: truncating is a decision of the axis, not of the data.
 */
export function shortLabel(name: string, max: number = MAX_AXIS_LABEL): string {
  return name.length > max ? `${name.slice(0, max - 1)}…` : name
}

const NUMBER_FORMAT = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })

/** A count as the reader sees it: the thousands separated, no decimals. */
export function formatNumber(value: number): string {
  if (!Number.isFinite(value)) return '0'
  return NUMBER_FORMAT.format(Math.round(value))
}

/** The share of one group of a total, as a whole percentage. */
export function formatShare(count: number, total: number): string {
  if (!Number.isFinite(total) || total <= 0) return '0%'
  return `${Math.round((count / total) * 100)}%`
}
