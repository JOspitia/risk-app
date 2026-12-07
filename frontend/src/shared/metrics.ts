/**
 * The names of the metrics workspace (ADR-88).
 *
 * Pure functions: they translate the values of the API into the words the
 * reader sees. They add no rule: the backend owns the meaning of every
 * metric, and these labels only name what it already answered.
 */

/** One widget of the workspace, as the API returns it. */
export type MetricWidget = {
  metric: string
  dimension: string
  scope: string
  period_days: number
  threshold_days: number
  service: string | null
}

/** The metrics the workspace can show. */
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

/** The maximum number of widgets of a layout. */
export const MAX_WIDGETS = 8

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

/** The name of a metric. */
export function metricLabel(metric: string): string {
  return METRIC_LABELS[metric] ?? metric
}

/** The title of a widget: the metric, and how it is grouped. */
export function widgetLabel(widget: MetricWidget): string {
  const base = metricLabel(widget.metric)
  const dimension = DIMENSION_LABELS[widget.dimension] ?? widget.dimension
  return dimension === '' ? base : `${base} ${dimension}`
}

/** The subtitle of a widget: the scope, the period, and the service. */
export function widgetDescription(widget: MetricWidget): string {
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

/** The key that identifies a widget in a list. */
export function widgetKey(widget: MetricWidget): string {
  return [
    widget.metric,
    widget.dimension,
    widget.scope,
    widget.period_days,
    widget.threshold_days,
    widget.service ?? '',
  ].join('|')
}

/** The widget the user starts from when they add one. */
export function emptyWidget(): MetricWidget {
  return {
    metric: 'open',
    dimension: 'none',
    scope: 'organization',
    period_days: 0,
    threshold_days: 0,
    service: null,
  }
}
