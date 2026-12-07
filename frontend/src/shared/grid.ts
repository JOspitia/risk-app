/**
 * The columns the canvas of a report offers (ADR-90).
 *
 * A report is a grid of four columns on a wide screen, two on a tablet, and
 * one on a phone. A widget that spans two columns on a desktop is one card per
 * row on a phone, so the reader never scrolls sideways and no chart is
 * squeezed to a width where its labels stop being readable.
 */
import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'

import { GRID_COLUMNS } from './metrics'

/** The breakpoints of the canvas, from the narrowest to the widest. */
export const CANVAS_BREAKPOINTS = [
  { maxWidth: 767, columns: 1 },
  { maxWidth: 1279, columns: 2 },
] as const

/** The columns a viewport of the given width offers. */
export function columnsFor(width: number): number {
  let columns: number = GRID_COLUMNS
  for (const breakpoint of CANVAS_BREAKPOINTS) {
    if (width <= breakpoint.maxWidth) columns = Math.min(columns, breakpoint.columns)
  }
  return columns
}

/** The query of a breakpoint, as the browser understands it. */
function queryOf(maxWidth: number): string {
  return `(max-width: ${maxWidth}px)`
}

/** Whether the browser can answer the breakpoints of the canvas. */
function canReadViewport(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
}

/**
 * The columns the canvas offers right now, and it follows the viewport.
 *
 * Without `matchMedia` — a test environment that does not stub it — the canvas
 * keeps the four columns of the design, so a test that says nothing about the
 * viewport reads the desktop layout.
 */
export function useCanvasColumns(): Ref<number> {
  const columns = ref(GRID_COLUMNS)
  const lists: MediaQueryList[] = []

  function update(): void {
    if (!canReadViewport()) return
    let next: number = GRID_COLUMNS
    for (const breakpoint of CANVAS_BREAKPOINTS) {
      if (window.matchMedia(queryOf(breakpoint.maxWidth)).matches) {
        next = Math.min(next, breakpoint.columns)
      }
    }
    columns.value = next
  }

  onMounted(() => {
    update()
    if (!canReadViewport()) return
    for (const breakpoint of CANVAS_BREAKPOINTS) {
      const list = window.matchMedia(queryOf(breakpoint.maxWidth))
      if (typeof list.addEventListener !== 'function') continue
      list.addEventListener('change', update)
      lists.push(list)
    }
  })

  onBeforeUnmount(() => {
    for (const list of lists) list.removeEventListener('change', update)
    lists.length = 0
  })

  return columns
}
