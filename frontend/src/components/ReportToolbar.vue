<script setup lang="ts">
/**
 * The toolbar of the report studio (S13).
 *
 * The quick actions of the editor: add a chart, add a KPI, the theme of the
 * report, restore the design, undo, and the primary action that closes the
 * studio and stores the layout.
 *
 * The toolbar holds no state: every action is an event the studio answers.
 * "Done / Save view" is the only primary button of the studio, and it stays
 * disabled while the layout is unchanged or while it is being stored: a
 * button that saves nothing is a button that lies.
 *
 * The actions are buttons and a labelled selector, so every action the
 * pointer offers also has a keyboard equivalent (section 13 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 */
import Button from '@/components/Button.vue'
import SelectField from '@/components/SelectField.vue'
import Toolbar from '@/components/Toolbar.vue'
import { PALETTES, PALETTE_LABELS } from '@/shared/metrics'

const props = withDefaults(
  defineProps<{
    /** Whether the layout differs from the stored one. */
    dirty: boolean
    /** Whether the layout is being stored. */
    saving: boolean
    /** Whether the inspector panel is open. */
    inspectorOpen?: boolean
  }>(),
  { inspectorOpen: false },
)

const emit = defineEmits<{
  /** The user asks for a new chart widget. */
  'add-chart': []
  /** The user asks for a new KPI widget. */
  'add-kpi': []
  /** The user asks to restore the stored design. */
  reset: []
  /** The user asks to undo the last change. */
  undo: []
  /** The user opens or closes the inspector panel. */
  'toggle-inspector': []
  /** The user closes the studio and stores the layout. */
  save: []
  /** The user leaves the studio without storing anything. */
  cancel: []
  /** The user chooses the theme of the report. */
  theme: [string]
}>()

const themeOptions = PALETTES.map((palette) => ({
  value: palette,
  text: PALETTE_LABELS[palette] ?? palette,
}))
</script>

<template>
  <Toolbar dense>
    <Button
      variant="secondary"
      :disabled="props.saving"
      @click="emit('add-chart')"
    >
      Add chart
    </Button>

    <Button
      variant="secondary"
      :disabled="props.saving"
      @click="emit('add-kpi')"
    >
      Add KPI
    </Button>

    <SelectField
      label="Report theme"
      :options="themeOptions"
      :disabled="props.saving"
      @update:model-value="(value: string) => emit('theme', value)"
    />

    <Button
      variant="secondary"
      :disabled="props.saving"
      :aria-pressed="props.inspectorOpen ? 'true' : 'false'"
      @click="emit('toggle-inspector')"
    >
      {{ props.inspectorOpen ? 'Hide inspector' : 'Show inspector' }}
    </Button>

    <Button
      variant="ghost"
      :disabled="props.saving"
      @click="emit('reset')"
    >
      Restore design
    </Button>

    <Button
      variant="ghost"
      :disabled="props.saving"
      @click="emit('undo')"
    >
      Undo
    </Button>

    <Button
      variant="ghost"
      :disabled="props.saving"
      @click="emit('cancel')"
    >
      Exit without saving
    </Button>

    <Button
      variant="primary"
      :disabled="!props.dirty || props.saving"
      @click="emit('save')"
    >
      Done / Save view
    </Button>
  </Toolbar>
</template>
