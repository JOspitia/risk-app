/**
 * Readable labels for the values the API stores as keys.
 *
 * A raw key is never drawn on a reading surface (ADR-79). When a key is not
 * known, the fallback is the key humanized — underscores replaced by spaces and
 * the first letter capitalized — and never the key as the system stores it.
 *
 * The status list is the one the domain declares in
 * `backend/app/domain/services/risk_rules.py`; the role list is the one seeded
 * in `supabase/migrations/003_roles_and_permissions.sql`.
 */

const STATUS_LABELS: Record<string, string> = {
  open: 'Open',
  in_remediation: 'In remediation',
  pending_retest: 'Pending retest',
  pending_validation: 'Pending validation',
  accepted: 'Accepted',
  closed: 'Closed',
}

const ROLE_LABELS: Record<string, string> = {
  admin: 'Administrator',
  analyst: 'Analyst',
  auditor: 'Auditor',
}

/**
 * The status of an analysis attempt.
 *
 * The values are the ones the job tracker stores (`backend/app/adapters/http/schemas/jobs.py`).
 * They are read by people who do not know the pipeline, so the labels are
 * plain words: a failed attempt is "Failed", not "Error".
 */
const JOB_STATUS_LABELS: Record<string, string> = {
  queued: 'Waiting',
  in_progress: 'Analyzing',
  completed: 'Completed',
  error: 'Failed',
  interrupted: 'Stopped',
}

/**
 * Turns a stored key into a readable label.
 *
 * `in_remediation` becomes `In remediation`. An empty key becomes an em dash,
 * because an empty label is worse than an explicit absence.
 */
export function humanizeKey(value: string): string {
  const words = value.replaceAll('_', ' ').trim()
  if (!words) return '—'
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The readable label of a finding status. */
export function statusLabel(value: string): string {
  return STATUS_LABELS[value] ?? humanizeKey(value)
}

/** The readable label of a role. */
export function roleLabel(value: string): string {
  return ROLE_LABELS[value] ?? humanizeKey(value)
}

/** The readable label of an analysis attempt. */
export function jobStatusLabel(value: string): string {
  return JOB_STATUS_LABELS[value] ?? humanizeKey(value)
}

/**
 * The status options of the management form, in the order the domain declares
 * them. A form and a list must not offer the same statuses in a different order.
 */
export const STATUS_OPTIONS: { value: string; text: string }[] = Object.entries(STATUS_LABELS).map(
  ([value, text]) => ({ value, text }),
)
