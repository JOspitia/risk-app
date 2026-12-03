/**
 * What a finding that needs attention says about its deadline, and what the
 * reader should do next (ADR-71, ADR-79).
 *
 * Both functions are pure: they read the fields the API already returns and
 * decide a label. They add no rule and change no behavior, because the link of
 * the next action always opens the same finding detail.
 */

/**
 * How urgent a deadline is. The component decides the colors from the tone, so
 * the urgency rule lives in one place and the palette lives in the view.
 */
export type DeadlineTone = 'critical' | 'warning' | 'neutral' | 'undated'

export type DeadlineContext = {
  /** The sentence the reader sees: the countdown and the date, or the absence of a date. */
  text: string
  tone: DeadlineTone
  /** Whole days until the target date. Negative when it has passed, null without a date. */
  days: number | null
}

/** The fields the next action is derived from. */
export type NextActionInput = {
  status: string
  assignee?: string | null
  target_date?: string | null
  overdue?: boolean
}

const DAY_IN_MILLISECONDS = 86_400_000

/** Midnight UTC of a date, so a countdown counts calendar days and not hours. */
function midnightUtc(year: number, month: number, day: number): number {
  return Date.UTC(year, month - 1, day)
}

/** Midnight UTC of the target date, read from its `YYYY-MM-DD` form. */
function targetTimestamp(targetDate: string): number {
  const [year, month, day] = targetDate.split('-').map(Number)
  return midnightUtc(year ?? 0, month ?? 1, day ?? 1)
}

/** Midnight UTC of the day the reader is in. */
function todayTimestamp(today: Date): number {
  return midnightUtc(today.getUTCFullYear(), today.getUTCMonth() + 1, today.getUTCDate())
}

/** The date as the reader expects it, in UTC, so a timezone never shifts the day. */
function visibleDate(timestamp: number): string {
  return new Intl.DateTimeFormat('en-US', { dateStyle: 'medium', timeZone: 'UTC' }).format(
    new Date(timestamp),
  )
}

/**
 * The deadline of a finding.
 *
 * Red is for overdue, due today, and due within seven days; amber is for up to
 * thirty days; neutral is for anything further away (ADR-71). A finding whose
 * target date has passed is overdue even when the API did not flag it, so the
 * countdown never reads as a negative number of days left.
 */
export function deadlineContext(
  targetDate: string | null | undefined,
  overdue: boolean,
  today: Date = new Date(),
): DeadlineContext {
  if (!targetDate) {
    return { text: 'Follow-up required · No target date', tone: 'undated', days: null }
  }

  const target = targetTimestamp(targetDate)
  const days = Math.round((target - todayTimestamp(today)) / DAY_IN_MILLISECONDS)
  const date = visibleDate(target)

  if (overdue || days < 0) {
    return { text: `Overdue by ${Math.abs(days)} days · ${date}`, tone: 'critical', days }
  }
  if (days === 0) return { text: `Due today · ${date}`, tone: 'critical', days }
  if (days <= 7) return { text: `Due in ${days} days · ${date}`, tone: 'critical', days }
  if (days <= 30) return { text: `Due in ${days} days · ${date}`, tone: 'warning', days }
  return { text: `Due in ${days} days · ${date}`, tone: 'neutral', days }
}

/**
 * The next action of a finding that needs attention.
 *
 * The first condition that matches wins. The label tells the reader what the
 * finding is waiting for; it does not decide what the management form allows.
 * The day is a parameter so a test can pin the countdown to a fixed date.
 */
export function nextAction(risk: NextActionInput, today: Date = new Date()): string {
  if (!risk.assignee) return 'Assign an owner'
  if (!risk.target_date) return 'Set a target date'

  const { days } = deadlineContext(risk.target_date, risk.overdue ?? false, today)
  if (days !== null && days <= 7) return 'Record a follow-up'

  if (risk.status === 'pending_validation') return 'Validate the closure'
  if (risk.status === 'pending_retest') return 'Review the retest'
  if (risk.status === 'open') return 'Start remediation'
  if (risk.status === 'in_remediation') return 'Record a follow-up'
  return 'Review the finding'
}
