import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { espacioDisponible, type EspacioAlmacenamiento } from '@/services/storage'
import { detectarCapacidad, type CapacidadEquipo } from '@/services/capabilities'

/**
 * Device capabilities (HU-05).
 *
 * Detection **runs once when the application starts** (HU assumption 8): the
 * user needs to know whether the device can handle the workload **before**
 * selecting a file (CA-01). It lives in a store rather than a view so the home
 * and model views share the same result.
 *
 * Detection never throws. On failure, the result says "could not detect" and
 * includes the reason for the view to display (EC-04).
 */
export const useCapabilitiesStore = defineStore('capabilities', () => {
  /** Reported device capabilities. `null` until checked. */
  const capabilities = ref<CapacidadEquipo | null>(null)
  /** Storage information reported by the browser. */
  const espacio = ref<EspacioAlmacenamiento | null>(null)
  /** Whether detection is in progress. */
  const isDetecting = ref(false)
  /** Whether detection has completed; completed checks are not repeated. */
  const hasChecked = ref(false)

  /**
   * Whether the device can run the model.
   *
   * `false` when WebGPU is unavailable (SP-01) or detection has not completed.
   * A device that cannot run the model **cannot analyze locally**: v1 has no
   * alternative path (DP-11).
   */
  const compatible = computed(() => capabilities.value?.webgpu === true)

  /**
   * Why the device is incompatible, or `null` when there is no reason.
   *
   * The reason is **not the same as incompatibility**: a device with WebGPU
   * may still have an informational reason ("the browser does not report
   * memory; choose a model manually"). `compatible` indicates incompatibility.
   */
  const reason = computed(() => capabilities.value?.motivo ?? null)

  /** Estimated VRAM in megabytes, when available. */
  const estimatedVramMb = computed(() => capabilities.value?.vram_estimada_mb ?? null)

  /**
   * Detects device capabilities.
   *
   * **Does not repeat**: detection requests a graphics adapter from the
   * browser, so repeating it in every view would be wasteful. Once checked,
   * the promise resolves immediately.
   */
  async function detect(): Promise<void> {
    if (hasChecked.value || isDetecting.value) {
      return
    }

    isDetecting.value = true
    try {
      capabilities.value = await detectarCapacidad()
      espacio.value = await espacioDisponible()
      hasChecked.value = true
    } finally {
      isDetecting.value = false
    }
  }

  function clear(): void {
    capabilities.value = null
    espacio.value = null
    isDetecting.value = false
    hasChecked.value = false
  }

  return {
    capabilities,
    espacio,
    isDetecting,
    hasChecked,
    compatible,
    reason,
    estimatedVramMb,
    detect,
    clear,
  }
})
