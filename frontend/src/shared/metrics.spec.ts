import { describe, expect, it } from 'vitest'

import {
  cloneWidget,
  defaultVisual,
  emptyWidget,
  metricLabel,
  widgetDescription,
  widgetFilterSummary,
  widgetKey,
  widgetLabel,
  type ReportWidget,
} from './metrics'

/** A widget with the parts the helpers read, and nothing else. */
const widget: ReportWidget = {
  ...emptyWidget(),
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

  it('uses the title of the widget when it has one', () => {
    const titled = cloneWidget(widget)
    titled.visual.title = 'What I owe'
    expect(widgetLabel(titled)).toBe('What I owe')
  })

  it('ignores a blank title', () => {
    const titled = cloneWidget(widget)
    titled.visual.title = '   '
    expect(widgetLabel(titled)).toBe('Overdue by service')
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

describe('widgetFilterSummary', () => {
  it('names every filter with its values, in the order of the field names', () => {
    const filtered = cloneWidget(widget)
    filtered.filters = { status: ['open'], service: ['API'] }
    expect(widgetFilterSummary(filtered)).toBe('Service: API · Status: open')
  })

  it('says nothing when the widget filters nothing', () => {
    expect(widgetFilterSummary(widget)).toBe('')
  })
})

describe('widgetKey', () => {
  it('tells two different widgets apart', () => {
    expect(widgetKey(widget)).not.toBe(widgetKey({ ...widget, metric: 'open' }))
  })

  it('tells two widgets with a different chart type apart', () => {
    const donut = cloneWidget(widget)
    donut.visual.type = 'donut'
    expect(widgetKey(widget)).not.toBe(widgetKey(donut))
  })

  it('gives the same key to the same widget', () => {
    expect(widgetKey(widget)).toBe(widgetKey({ ...widget }))
  })
})

describe('defaultVisual', () => {
  it('starts from the number, and overrides nothing', () => {
    expect(defaultVisual().type).toBe('kpi')
    expect(defaultVisual().background).toBeNull()
    expect(defaultVisual().border_sides).toEqual([])
  })
})

describe('emptyWidget', () => {
  it('starts from the metric of the home', () => {
    expect(emptyWidget().metric).toBe('open')
    expect(emptyWidget().dimension).toBe('none')
  })

  it('starts from one cell of the grid', () => {
    expect(emptyWidget().width).toBe(1)
    expect(emptyWidget().height).toBe(1)
  })
})

describe('cloneWidget', () => {
  it('copies the visual and the filters, so the editor never mutates the stored widget', () => {
    const stored = cloneWidget(widget)
    stored.filters = { status: ['open'] }
    stored.visual.border_sides = ['top']

    const copy = cloneWidget(stored)
    copy.filters.status?.push('closed')
    copy.visual.border_sides.push('left')
    copy.visual.type = 'donut'

    expect(stored.filters.status).toEqual(['open'])
    expect(stored.visual.border_sides).toEqual(['top'])
    expect(stored.visual.type).toBe('kpi')
  })
})
