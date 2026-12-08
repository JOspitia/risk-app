<script setup lang="ts">
/**
 * One widget of the report template (ADR-90).
 *
 * The card owns the frame and the studio controls; `MetricChart` owns every
 * value and every chart mark. The card never computes a count.
 *
 * The frame keeps square corners: a KPI card is a region of the grid, not an
 * object. The border radius of the visual belongs to the plot area and is
 * applied by the chart component.
 */
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
  type CSSProperties,
} from 'vue'

import MetricChart from '@/components/MetricChart.vue'
import type { WidgetResult } from '@/services/metrics'
import {
  GRID_COLUMNS,
  GRID_ROWS,
  widgetDescription,
  widgetLabel,
  type ReportWidget,
} from '@/shared/metrics'

type MenuAction =
  | 'open'
  | 'close'
  | 'move-up'
  | 'move-down'
  | 'duplicate'
  | 'delete'

/** The sides of the frame a border can be drawn on. */
type BorderSide = 'top' | 'right' | 'bottom' | 'left'

const props = defineProps<{
  /** The configuration of the widget. */
  widget: ReportWidget
  /** The value the backend answered with, when it is available. */
  result: WidgetResult | null
  /** Whether the widget is selected in the studio. */
  selected: boolean
  /** Whether the report is in studio mode. */
  editable: boolean
}>()

const emit = defineEmits<{
  /** The user selects the widget. */
  select: []
  /** The user opens the rows behind the number, with the group they pressed. */
  drill: [bucket: string]
  /** The corner menu opened, closed, or one of its actions was chosen. */
  menu: [action: MenuAction]
  /** The user changes the size of the widget in the grid. */
  resize: [size: { width: number; height: number }]
}>()

const MENU_ACTIONS: { action: MenuAction; label: string }[] = [
  { action: 'move-up', label: 'Move up' },
  { action: 'move-down', label: 'Move down' },
  { action: 'duplicate', label: 'Duplicate' },
  { action: 'delete', label: 'Delete' },
]

const menuId = useId()
const menuOpen = ref(false)
const trigger = ref<HTMLButtonElement | null>(null)
const menu = ref<HTMLElement | null>(null)

const label = computed(() => widgetLabel(props.widget))
const description = computed(() => widgetDescription(props.widget))
const visual = computed(() => props.widget.visual)

/** The width of one side of the frame; every side when the widget names none. */
function sideWidth(side: BorderSide): string {
  const visible = visual.value.border_sides.length === 0 || visual.value.border_sides.includes(side)
  if (!visible) return '0px'
  return `${visual.value.border_width ?? 1}px`
}

const cardStyle = computed<CSSProperties>(() => ({
  backgroundColor: visual.value.background ?? undefined,
  opacity: visual.value.opacity === null ? undefined : visual.value.opacity / 100,
  borderColor: visual.value.border_color ?? undefined,
  borderStyle: 'solid',
  borderTopWidth: sideWidth('top'),
  borderRightWidth: sideWidth('right'),
  borderBottomWidth: sideWidth('bottom'),
  borderLeftWidth: sideWidth('left'),
}))

const titleStyle = computed<CSSProperties>(() => ({
  color: visual.value.title_color ?? undefined,
}))

function menuItems(): HTMLButtonElement[] {
  return Array.from(menu.value?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])
}

function focusItem(index: number): void {
  const items = menuItems()
  if (items.length === 0) return
  const normalized = (index + items.length) % items.length
  items[normalized]?.focus()
}

function openMenu(focus: 'first' | 'last' | 'none' = 'first'): void {
  if (menuOpen.value) return
  menuOpen.value = true
  emit('select')
  emit('menu', 'open')
  if (focus === 'none') return
  void nextTick(() => focusItem(focus === 'first' ? 0 : -1))
}

function closeMenu(returnFocus = true): void {
  if (!menuOpen.value) return
  menuOpen.value = false
  emit('menu', 'close')
  if (returnFocus) void nextTick(() => trigger.value?.focus())
}

function toggleMenu(): void {
  if (menuOpen.value) closeMenu()
  else openMenu()
}

function choose(action: MenuAction): void {
  emit('menu', action)
  closeMenu()
}

function onTriggerKeyDown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    openMenu('first')
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    openMenu('last')
  } else if (event.key === 'Escape') {
    closeMenu()
  }
}

function onMenuKeyDown(event: KeyboardEvent): void {
  const items = menuItems()
  const current = items.indexOf(document.activeElement as HTMLButtonElement)
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    focusItem(current + 1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    focusItem(current - 1)
  } else if (event.key === 'Home') {
    event.preventDefault()
    focusItem(0)
  } else if (event.key === 'End') {
    event.preventDefault()
    focusItem(-1)
  } else if (event.key === 'Escape') {
    event.preventDefault()
    closeMenu()
  } else if (event.key === 'Tab') {
    closeMenu(false)
  }
}

function onDocumentPointerDown(event: PointerEvent): void {
  const target = event.target
  if (!(target instanceof Node)) return
  if (menu.value?.contains(target) || trigger.value?.contains(target)) return
  closeMenu(false)
}

function onCardKeyDown(event: KeyboardEvent): void {
  if (!props.editable || event.target !== event.currentTarget) return
  if (event.key !== 'Enter' && event.key !== ' ') return
  event.preventDefault()
  emit('select')
}

function resize(widthOffset: number, heightOffset: number): void {
  emit('resize', {
    width: Math.min(GRID_COLUMNS, Math.max(1, props.widget.width + widthOffset)),
    height: Math.min(GRID_ROWS, Math.max(1, props.widget.height + heightOffset)),
  })
}

onMounted(() => document.addEventListener('pointerdown', onDocumentPointerDown))
onBeforeUnmount(() => document.removeEventListener('pointerdown', onDocumentPointerDown))
</script>

<template>
  <article
    data-widget-card
    class="relative h-full border border-border bg-surface p-4"
    :class="[
      selected ? 'outline outline-2 outline-primary-border' : '',
      editable ? 'cursor-pointer' : '',
    ]"
    :style="cardStyle"
    :tabindex="editable ? 0 : undefined"
    :aria-label="`${label} widget`"
    @click="editable && emit('select')"
    @keydown="onCardKeyDown"
  >
    <header class="flex min-w-0 items-start justify-between gap-2">
      <div class="min-w-0">
        <h3
          v-if="visual.show_title"
          data-widget-title
          class="break-words text-sm font-semibold text-text-2"
          :style="titleStyle"
        >
          {{ label }}
        </h3>
        <p class="mt-1 text-xs text-text-3">
          {{ description }}
        </p>
      </div>

      <button
        v-if="editable"
        ref="trigger"
        data-widget-menu-trigger
        type="button"
        class="flex h-8 w-8 shrink-0 items-center justify-center border border-control-border bg-surface-2 text-text hover:bg-surface-3"
        aria-label="Widget actions"
        aria-haspopup="menu"
        :aria-expanded="menuOpen"
        :aria-controls="menuId"
        @click.stop="toggleMenu"
        @keydown.stop="onTriggerKeyDown"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 16 16"
          fill="currentColor"
          aria-hidden="true"
        >
          <path d="M3 7.25h2v1.5H3zM7 7.25h2v1.5H7zM11 7.25h2v1.5h-2z" />
        </svg>
      </button>
    </header>

    <div
      v-if="editable && menuOpen"
      :id="menuId"
      ref="menu"
      class="absolute right-4 top-16 z-10 w-48 border border-control-border bg-surface"
      role="menu"
      aria-label="Widget actions"
      @click.stop
      @keydown="onMenuKeyDown"
    >
      <button
        v-for="item in MENU_ACTIONS"
        :key="item.action"
        type="button"
        class="flex h-8 w-full items-center px-3 text-left text-sm text-text hover:bg-surface-2"
        role="menuitem"
        @click="choose(item.action)"
      >
        {{ item.label }}
      </button>
    </div>

    <MetricChart
      v-if="result !== null"
      :buckets="result.buckets"
      :total="result.total"
      :visual="visual"
      @drill="emit('drill', $event)"
    />
    <p
      v-else
      class="mt-4 text-sm text-text-3"
    >
      No data available.
    </p>

    <p
      v-if="result?.truncated"
      class="mt-2 text-xs text-text-3"
    >
      Only the first groups are shown.
    </p>

    <!-- What the canvas adds to the card, inside its frame: a line that sits
         below the card overflows the row and the next card paints over it. -->
    <slot />

    <div
      v-if="editable && selected"
      class="mt-3 flex items-center gap-2 border-t border-border pt-3"
      role="group"
      aria-label="Widget size"
      @click.stop
    >
      <button
        type="button"
        class="flex h-8 w-8 items-center justify-center border border-control-border bg-surface-2 text-text hover:bg-surface-3 disabled:opacity-60"
        aria-label="Make widget narrower"
        :disabled="widget.width <= 1"
        @click="resize(-1, 0)"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="square"
          aria-hidden="true"
        >
          <path d="M10 4L6 8l4 4" />
        </svg>
      </button>
      <button
        type="button"
        class="flex h-8 w-8 items-center justify-center border border-control-border bg-surface-2 text-text hover:bg-surface-3 disabled:opacity-60"
        aria-label="Make widget wider"
        :disabled="widget.width >= GRID_COLUMNS"
        @click="resize(1, 0)"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="square"
          aria-hidden="true"
        >
          <path d="M6 4l4 4-4 4" />
        </svg>
      </button>
      <button
        type="button"
        class="flex h-8 w-8 items-center justify-center border border-control-border bg-surface-2 text-text hover:bg-surface-3 disabled:opacity-60"
        aria-label="Make widget shorter"
        :disabled="widget.height <= 1"
        @click="resize(0, -1)"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="square"
          aria-hidden="true"
        >
          <path d="M4 6l4 4 4-4" />
        </svg>
      </button>
      <button
        type="button"
        class="flex h-8 w-8 items-center justify-center border border-control-border bg-surface-2 text-text hover:bg-surface-3 disabled:opacity-60"
        aria-label="Make widget taller"
        :disabled="widget.height >= GRID_ROWS"
        @click="resize(0, 1)"
      >
        <svg
          class="h-4 w-4"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="square"
          aria-hidden="true"
        >
          <path d="M4 10l4-4 4 4" />
        </svg>
      </button>
    </div>
  </article>
</template>
