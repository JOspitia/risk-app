import { describe, expect, it } from 'vitest'

import {
  emptyWidget,
  metricLabel,
  widgetDescription,
  widgetKey,
  widgetLabel,
} from './metrics'

const widget = {
  metric: 'overdue',
  dimension: 'service',
  scope: 'mine',
  period_days: 30,
  threshold_days: 0,
  service: 'API',
}

describe('metricLabel', () => {
  it('names the metric the reader knows', () => {
    expect(metricLabel('pending_follow_up')).toBe('Pending follow-ups')
  })

  it('keeps an unknown metric visible', () => {
    expect(metricLabel('invented')).toBe('invented')
  })
})

describe('widgetLabel', () => {
  it('adds the grouping to the name of the metric', () => {
    expect(widgetLabel(widget)).toBe('Overdue by service')
  })

  it('leaves the name alone when there is no grouping', () => {
    expect(widgetLabel({ ...widget, dimension: 'none' })).toBe('Overdue')
  })
})

describe('widgetDescription', () => {
  it('says the scope and the period', () => {
    expect(widgetDescription(widget)).toBe('my responsibility · last 30 days · API')
  })

  it('says the threshold when the widget has one', () => {
    expect(widgetDescription({ ...widget, threshold_days: 15 })).toContain(
      'target date passed 15 days ago',
    )
  })
})

describe('widgetKey', () => {
  it('tells two different widgets apart', () => {
    expect(widgetKey(widget)).not.toBe(widgetKey({ ...widget, metric: 'open' }))
  })

  it('gives the same key to the same widget', () => {
    expect(widgetKey(widget)).toBe(widgetKey({ ...widget }))
  })
})

describe('emptyWidget', () => {
  it('starts from the metric of the home', () => {
    expect(emptyWidget().metric).toBe('open')
    expect(emptyWidget().dimension).toBe('none')
  })
})
