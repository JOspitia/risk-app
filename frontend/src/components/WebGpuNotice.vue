<script setup lang="ts">
/**
 * The explicit WebGPU requirement (Gate 7 of `CHECKLIST.md`).
 *
 * The analysis runs **in this browser** (ADR-06), and the model needs WebGPU
 * to run on the device. When the browser does not offer it, the interface
 * says so **before** the analysis starts, instead of letting the person meet
 * a failure in the middle of a long process (SP-01).
 *
 * The notice is driven by the capabilities store, the single place where the
 * device is inspected: the message is the same on every screen, and it never
 * appears while the detection is still running.
 */
import { computed } from 'vue'

import InlineNotice from '@/components/InlineNotice.vue'
import { useCapabilitiesStore } from '@/stores/capabilities'

const capabilities = useCapabilitiesStore()

/**
 * The notice appears only when the detection **finished** and WebGPU is
 * missing. While the detection runs, nothing is said: the device may still
 * turn out to be compatible.
 */
const visible = computed(
  () => capabilities.hasChecked === true && capabilities.compatible !== true,
)

/**
 * The message names WebGPU explicitly, and it says what can be done about
 * it. The reason reported by the detection is added when there is one.
 */
const message = computed(() => {
  const base =
    'Local analysis runs in this browser and needs WebGPU, which this device does not provide. ' +
    'The analysis cannot start here: use Chrome or Edge on a desktop computer with a compatible GPU.'
  const reason = capabilities.reason
  return typeof reason === 'string' && reason !== '' ? `${base} ${reason}` : base
})
</script>

<template>
  <InlineNotice
    v-if="visible"
    :message="message"
    tone="warning"
  />
</template>
