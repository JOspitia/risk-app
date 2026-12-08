/**
 * The model of the report widgets (ADR-90).
 *
 * Pure functions and types: they translate the values of the API into the
 * words the reader sees. They add no rule: the backend owns the meaning of
 * every metric and every visual, and these helpers only name what it already
 * answered.
 */

/** How a widget is drawn: its type, its palette and its style overrides. */
export type WidgetVisual = {
  type: string
  palette: string
  title: string | null
  show_title: boolean
  background: string | null
  opacity: number | null
  border_color: string | null
  border_width: number | null
  border_sides: string[]
  border_radius: number | null
  title_color: string | null
  show_labels: boolean
}

/** One widget of the report: its data, its visual and its interaction. */
export type ReportWidget = {
  metric: string
  dimension: string
  scope: string
  period_days: number
  threshold_days: number
  service: string | null
  visual: WidgetVisual
  filters: Record<string, string[]>
  sort: string
  width: number
  height: number
}

/** The metrics the report can show. */
export const METRICS = [
  'open',
  'overdue',
  'pending_follow_up',
  'acceptance',
  'closed',
  'unassigned',
] as const

/** The ways the findings can be grouped. */
export const DIMENSIONS = [
  'none',
  'status',
  'service',
  'service_version',
  'assignee',
  'age',
] as const

/** The scope of the findings a widget counts. */
export const SCOPES = ['organization', 'mine'] as const

/** The periods a widget can count. Zero days means every finding. */
export const PERIODS = [0, 30, 90, 365] as const

/** The ways a widget can be drawn. */
export const CHART_TYPES = [
  'kpi',
  'bar',
  'bar_horizontal',
  'bar_stacked',
  'donut',
  'line',
  'area',
  'heatmap',
  'table',
] as const

/** The palettes a chart can use. */
export const PALETTES = ['single', 'category', 'sequential'] as const

/** The orders a widget can show its buckets in. */
export const SORTS = ['value_desc', 'value_asc', 'label_asc', 'label_desc'] as const

/** The fields a widget can filter by. */
export const FILTER_FIELDS = ['status', 'assignee', 'service', 'service_version'] as const

/** The maximum number of widgets of a layout. */
export const MAX_WIDGETS = 12

/** The maximum number of values a single filter accepts. */
export const MAX_FILTER_VALUES = 20

/** The columns the grid of the canvas offers. */
export const GRID_COLUMNS = 4

/** The rows the grid of the canvas offers. */
export const GRID_ROWS = 3

const METRIC_LABELS: Record<string, string> = {
  open: 'Open vulnerabilities',
  overdue: 'Overdue',
  pending_follow_up: 'Pending follow-ups',
  acceptance: 'Active acceptances',
  closed: 'Closed',
  unassigned: 'Without owner',
}

export const DIMENSION_LABELS: Record<string, string> = {
  none: '',
  status: 'by status',
  service: 'by service',
  service_version: 'by version',
  assignee: 'by owner',
  age: 'by age',
}

export const SCOPE_LABELS: Record<string, string> = {
  organization: 'the organization',
  mine: 'my responsibility',
}

export const PERIOD_LABELS: Record<string, string> = {
  '0': 'all time',
  '30': 'last 30 days',
  '90': 'last 90 days',
  '365': 'last year',
}

export const CHART_TYPE_LABELS: Record<string, string> = {
  kpi: 'Number',
  bar: 'Column',
  bar_horizontal: 'Bar',
  bar_stacked: 'Stacked column',
  donut: 'Donut',
  line: 'Line',
  area: 'Area',
  heatmap: 'Heatmap',
  table: 'Table',
}

export const PALETTE_LABELS: Record<string, string> = {
  single: 'Single color',
  category: 'By category',
  sequential: 'By intensity',
}

export const SORT_LABELS: Record<string, string> = {
  value_desc: 'Highest first',
  value_asc: 'Lowest first',
  label_asc: 'Name, A to Z',
  label_desc: 'Name, Z to A',
}

export const FILTER_FIELD_LABELS: Record<string, string> = {
  status: 'Status',
  assignee: 'Owner',
  service: 'Service',
  service_version: 'Version',
}

/** The name of a metric. */
export function metricLabel(metric: string): string {
  return METRIC_LABELS[metric] ?? metric
}

/** The name of a chart type. */
export function chartTypeLabel(type: string): string {
  return CHART_TYPE_LABELS[type] ?? type
}

/** The name of a palette. */
export function paletteLabel(palette: string): string {
  return PALETTE_LABELS[palette] ?? palette
}

/** The name of a filter field. */
export function filterFieldLabel(field: string): string {
  return FILTER_FIELD_LABELS[field] ?? field
}

/** The title of a widget: the metric, and how it is grouped. */
export function widgetLabel(widget: ReportWidget): string {
  if (widget.visual.title !== null && widget.visual.title.trim() !== '') {
    return widget.visual.title
  }
  const base = metricLabel(widget.metric)
  const dimension = DIMENSION_LABELS[widget.dimension] ?? widget.dimension
  return dimension === '' ? base : `${base} ${dimension}`
}

/** The subtitle of a widget: the scope, the period, and the service. */
export function widgetDescription(widget: ReportWidget): string {
  const parts: string[] = []
  parts.push(SCOPE_LABELS[widget.scope] ?? widget.scope)
  if (widget.period_days > 0) {
    parts.push(PERIOD_LABELS[String(widget.period_days)] ?? `last ${widget.period_days} days`)
  }
  if (widget.service !== null && widget.service !== '') {
    parts.push(widget.service)
  }
  if (widget.threshold_days > 0) {
    parts.push(`target date passed ${widget.threshold_days} days ago`)
  }
  return parts.join(' · ')
}

/** The filters of a widget, as words. */
export function widgetFilterSummary(widget: ReportWidget): string {
  const parts: string[] = []
  for (const field of Object.keys(widget.filters).sort()) {
    const values = widget.filters[field] ?? []
    if (values.length === 0) continue
    parts.push(`${filterFieldLabel(field)}: ${values.join(', ')}`)
  }
  return parts.join(' · ')
}

/** The key that identifies a widget in a list. */
export function widgetKey(widget: ReportWidget): string {
  return [
    widget.metric,
    widget.dimension,
    widget.scope,
    widget.period_days,
    widget.threshold_days,
    widget.service ?? '',
    widget.visual.type,
    widget.visual.palette,
    widget.sort,
  ].join('|')
}

/** The visual a widget starts from. */
export function defaultVisual(): WidgetVisual {
  return {
    type: 'kpi',
    palette: 'single',
    title: null,
    show_title: true,
    background: null,
    opacity: null,
    border_color: null,
    border_width: null,
    border_sides: [],
    border_radius: null,
    title_color: null,
    show_labels: false,
  }
}

/** The widget the user starts from when they add one. */
export function emptyWidget(): ReportWidget {
  return {
    metric: 'open',
    dimension: 'none',
    scope: 'organization',
    period_days: 0,
    threshold_days: 0,
    service: null,
    visual: defaultVisual(),
    filters: {},
    sort: 'value_desc',
    width: 1,
    height: 1,
  }
}

/** Copy a widget, so the editor never mutates the stored one. */
export function cloneWidget(widget: ReportWidget): ReportWidget {
  return {
    ...widget,
    visual: { ...widget.visual, border_sides: [...widget.visual.border_sides] },
    filters: Object.fromEntries(
      Object.entries(widget.filters).map(([field, values]) => [field, [...values]]),
    ),
  }
}
