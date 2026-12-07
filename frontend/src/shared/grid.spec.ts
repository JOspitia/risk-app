import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick } from 'vue'

import { CANVAS_BREAKPOINTS, columnsFor, useCanvasColumns } from './grid'

/** A component that reads the columns of the canvas, so the composable can mount. */
const Probe = defineComponent({
  setup() {
    const columns = useCanvasColumns()
    return { columns }
  },
  template: '<p>{{ columns }}</p>',
})

/** A viewport that answers the breakpoints the way a browser does. */
function stubViewport(initialWidth: number): { resize: (width: number) => void } {
  const state = { width: initialWidth }
  const listeners = new Set<() => void>()

  vi.stubGlobal('matchMedia', (query: string) => {
    const found = /max-width:\s*(\d+)px/.exec(query)
    const maxWidth = found === null ? Number.POSITIVE_INFINITY : Number(found[1])
    return {
      media: query,
      matches: state.width <= maxWidth,
      addEventListener: (_event: string, listener: () => void) => {
        listeners.add(listener)
      },
      removeEventListener: (_event: string, listener: () => void) => {
        listeners.delete(listener)
      },
    }
  })

  return {
    resize(width: number): void {
      state.width = width
      for (const listener of listeners) listener()
    },
  }
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('columnsFor', () => {
  it('offers the four columns of the design on a wide screen', () => {
    expect(columnsFor(1440)).toBe(4)
  })

  it('offers two columns on a tablet', () => {
    expect(columnsFor(1024)).toBe(2)
  })

  it('offers one column on a phone', () => {
    expect(columnsFor(390)).toBe(1)
  })

  it('keeps the width of a breakpoint on its narrow side', () => {
    const [phone, tablet] = CANVAS_BREAKPOINTS
    expect(columnsFor(phone?.maxWidth ?? 0)).toBe(1)
    expect(columnsFor(tablet?.maxWidth ?? 0)).toBe(2)
    expect(columnsFor((tablet?.maxWidth ?? 0) + 1)).toBe(4)
  })
})

describe('useCanvasColumns', () => {
  it('reads the viewport when it mounts and follows it when it changes', async () => {
    const viewport = stubViewport(1440)
    const wrapper = mount(Probe)
    await nextTick()
    expect(wrapper.text()).toBe('4')

    viewport.resize(1024)
    await nextTick()
    expect(wrapper.text()).toBe('2')

    viewport.resize(390)
    await nextTick()
    expect(wrapper.text()).toBe('1')
  })

  it('keeps the four columns when the environment cannot answer the viewport', async () => {
    vi.stubGlobal('matchMedia', undefined)
    const wrapper = mount(Probe)
    await nextTick()

    expect(wrapper.text()).toBe('4')
  })
})
