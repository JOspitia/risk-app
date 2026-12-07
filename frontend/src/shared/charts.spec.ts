import { describe, expect, it } from 'vitest'

import {
  MAX_AXIS_LABEL,
  MAX_MARK_RADIUS,
  axisColors,
  chartColors,
  chartConfig,
  formatNumber,
  formatShare,
  markRadius,
  rampColor,
  rampInk,
  shortLabel,
} from '@/shared/charts'
import { defaultVisual, type WidgetVisual } from '@/shared/metrics'

function visual(overrides: Partial<WidgetVisual> = {}): WidgetVisual {
  return { ...defaultVisual(), ...overrides }
}

describe('chartColors', () => {
  it('repeats one color for the single palette, in each mode', () => {
    expect(chartColors('single', 'dark', 3)).toEqual(['#2a6fd4', '#2a6fd4', '#2a6fd4'])
    expect(chartColors('single', 'light', 2)).toEqual(['#1d5fbf', '#1d5fbf'])
  })

  it('cycles the colors of the categories when there are more groups than colors', () => {
    const dark = chartColors('category', 'dark', 8)

    expect(dark).toHaveLength(8)
    expect(dark.slice(0, 6)).toEqual([
      '#2a6fd4',
      '#e3bc63',
      '#5a7299',
      '#2e7d52',
      '#8ab4f0',
      '#ee8f8b',
    ])
    expect(dark[6]).toBe(dark[0])
    expect(dark[7]).toBe(dark[1])
  })

  it('gives the categories of the light mode their own tokens', () => {
    expect(chartColors('category', 'light', 2)).toEqual(['#1d5fbf', '#8a6413'])
  })

  it('interpolates the ramp of the sequential palette for the count asked', () => {
    const ramp = chartColors('sequential', 'dark', 3)

    expect(ramp).toHaveLength(3)
    expect(ramp[0]).toBe('#16294a')
    expect(ramp[2]).toBe('#8ab4f0')
    expect(ramp[1]).toBe('#2a6fd4')
  })

  it('answers an empty list when no mark is asked for', () => {
    expect(chartColors('single', 'dark', 0)).toEqual([])
    expect(chartColors('category', 'dark', 0)).toEqual([])
    expect(chartColors('sequential', 'light', 0)).toEqual([])
  })

  it('falls back to the single palette for a palette the domain does not know', () => {
    expect(chartColors('rainbow', 'light', 2)).toEqual(['#1d5fbf', '#1d5fbf'])
  })
})

describe('rampColor and rampInk', () => {
  it('answers the extremes of the ramp', () => {
    expect(rampColor('light', 0)).toBe('#e3ecfa')
    expect(rampColor('light', 1)).toBe('#1d5fbf')
    expect(rampColor('dark', 0)).toBe('#16294a')
    expect(rampColor('dark', 1)).toBe('#8ab4f0')
  })

  it('clamps a ratio outside the range', () => {
    expect(rampColor('dark', -1)).toBe(rampColor('dark', 0))
    expect(rampColor('dark', 4)).toBe(rampColor('dark', 1))
    expect(rampColor('dark', Number.NaN)).toBe(rampColor('dark', 0))
  })

  it('flips the text color with the mode, so the cell stays readable', () => {
    expect(rampInk('dark', 1)).toBe('#0d1626')
    expect(rampInk('dark', 0)).toBe('#f4f8fd')
    expect(rampInk('light', 1)).toBe('#ffffff')
    expect(rampInk('light', 0)).toBe('#0d1626')
  })
})

describe('chartConfig', () => {
  it('draws the column, the bar and the stacked column with the bar of Chart.js', () => {
    expect(chartConfig(visual({ type: 'bar' }))).toEqual({
      kind: 'chart',
      type: 'bar',
      horizontal: false,
      stacked: false,
      fill: false,
    })
    expect(chartConfig(visual({ type: 'bar_horizontal' }))).toEqual({
      kind: 'chart',
      type: 'bar',
      horizontal: true,
      stacked: false,
      fill: false,
    })
    expect(chartConfig(visual({ type: 'bar_stacked' }))).toEqual({
      kind: 'chart',
      type: 'bar',
      horizontal: false,
      stacked: true,
      fill: false,
    })
  })

  it('draws the donut and the line with their own Chart.js type', () => {
    expect(chartConfig(visual({ type: 'donut' })).type).toBe('doughnut')
    expect(chartConfig(visual({ type: 'line' })).type).toBe('line')
  })

  it('draws the area as a line whose surface is filled', () => {
    expect(chartConfig(visual({ type: 'area' }))).toEqual({
      kind: 'chart',
      type: 'line',
      horizontal: false,
      stacked: false,
      fill: true,
    })
  })

  it('answers that the heatmap and the table are not Chart.js charts', () => {
    expect(chartConfig(visual({ type: 'heatmap' }))).toEqual({
      kind: 'heatmap',
      type: null,
      horizontal: false,
      stacked: false,
      fill: false,
    })
    expect(chartConfig(visual({ type: 'table' }))).toEqual({
      kind: 'table',
      type: null,
      horizontal: false,
      stacked: false,
      fill: false,
    })
  })

  it('answers the number for the KPI and for a type the domain does not know', () => {
    expect(chartConfig(visual({ type: 'kpi' })).kind).toBe('kpi')
    expect(chartConfig(visual({ type: 'radar' })).kind).toBe('kpi')
  })
})

describe('markRadius', () => {
  it('answers no radius when the visual overrides nothing', () => {
    expect(markRadius(visual())).toBe(0)
  })

  it('keeps a radius the domain accepts', () => {
    expect(markRadius(visual({ border_radius: 2 }))).toBe(2)
    expect(markRadius(visual({ border_radius: 1 }))).toBe(1)
  })

  it('clamps a radius outside what the domain accepts', () => {
    expect(markRadius(visual({ border_radius: 12 }))).toBe(MAX_MARK_RADIUS)
    expect(markRadius(visual({ border_radius: -3 }))).toBe(0)
  })
})

describe('shortLabel', () => {
  it('keeps a name that fits', () => {
    expect(shortLabel('API')).toBe('API')
    expect(shortLabel('a'.repeat(MAX_AXIS_LABEL))).toBe('a'.repeat(MAX_AXIS_LABEL))
  })

  it('truncates a longer name with an ellipsis', () => {
    const name = 'a'.repeat(MAX_AXIS_LABEL + 5)

    expect(shortLabel(name)).toBe(`${'a'.repeat(MAX_AXIS_LABEL - 1)}…`)
    expect(shortLabel(name)).toHaveLength(MAX_AXIS_LABEL)
  })

  it('accepts a length of its own', () => {
    expect(shortLabel('Payments service', 8)).toBe('Payment…')
  })
})

describe('formatNumber', () => {
  it('separates the thousands and drops the decimals', () => {
    expect(formatNumber(0)).toBe('0')
    expect(formatNumber(999)).toBe('999')
    expect(formatNumber(1234)).toBe('1,234')
    expect(formatNumber(1234567)).toBe('1,234,567')
    expect(formatNumber(12.6)).toBe('13')
  })

  it('answers zero for a value that is not a number', () => {
    expect(formatNumber(Number.NaN)).toBe('0')
    expect(formatNumber(Number.POSITIVE_INFINITY)).toBe('0')
  })
})

describe('formatShare', () => {
  it('answers the share of a group as a whole percentage', () => {
    expect(formatShare(1, 4)).toBe('25%')
    expect(formatShare(3, 3)).toBe('100%')
    expect(formatShare(1, 3)).toBe('33%')
  })

  it('answers zero when there is no total', () => {
    expect(formatShare(0, 0)).toBe('0%')
    expect(formatShare(2, -1)).toBe('0%')
  })
})

describe('axisColors', () => {
  it('answers the tokens of each mode', () => {
    expect(axisColors('dark')).toEqual({
      grid: '#26364f',
      tick: '#92a5be',
      label: '#c2d0e2',
      surface: '#15223a',
    })
    expect(axisColors('light')).toEqual({
      grid: '#d3dae4',
      tick: '#4d5f78',
      label: '#2a3a52',
      surface: '#ffffff',
    })
  })
})
