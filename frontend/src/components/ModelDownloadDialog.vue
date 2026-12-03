<script setup lang="ts">
/**
 * Model download dialog (HU-05).
 *
 * **The user is asked before downloading gigabytes** (CA-03): the screen's
 * button opens this dialog, where the user makes the decision. The
 * "Download the model" button starts the download and requests persistent
 * storage from the browser (CA-04).
 *
 * The dialog explains three things because the user is an administrative
 * staff member and may not know what a model is:
 *
 * 1. **How much** is downloaded.
 * 2. **That it is downloaded once** and stays on this device.
 * 3. **That the document never leaves this device**.
 *
 * The copy avoids "your" and addresses the user neutrally (section 14 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 */
import { computed } from 'vue'

import ProgressBar from '@/components/ProgressBar.vue'
import Button from '@/components/Button.vue'
import Dialog from '@/components/Dialog.vue'
import {
  formatoTamano,
  formatoTiempoRestante,
  segundosEstimados,
  ESTIMATED_DOWNLOAD_SPEED_MB_S,
  type DownloadProgress,
} from '@/services/browserAnalysisEngine'

const props = withDefaults(
  defineProps<{
    /** Whether the dialog is open. */
    open?: boolean
    /** Name of the model to download. */
    nombreModelo: string
    /** Total expected download size in bytes. */
    bytesTotales: number
    /** Whether the download is in progress. */
    descargando?: boolean
    /** Download progress, if available. */
    progreso?: DownloadProgress | null
    /** Most recent error message, if any. */
    error?: string | null
  }>(),
  {
    open: false,
    descargando: false,
    progreso: null,
    error: null,
  },
)

const emit = defineEmits<{
  close: []
  descargar: []
  reintentar: []
}>()

/** Download size, formatted for display. */
const tamano = computed(() => formatoTamano(props.bytesTotales))

/** Estimated minutes at the assumed download speed. */
const minutosEstimados = computed(() => Math.max(1, Math.round(segundosEstimados(props.bytesTotales) / 60)))

/** Percentage of the current download. */
const porcentaje = computed(() => props.progreso?.porcentaje ?? 0)

/** Downloaded bytes, formatted for display. */
const descargado = computed(() => formatoTamano(props.progreso?.bytesDescargados ?? 0))

/** Remaining time, formatted for display. */
const restante = computed(() => formatoTiempoRestante(props.progreso?.segundosRestantes ?? null))
</script>

<template>
  <Dialog
    :open="open"
    title="Download the model"
    @close="emit('close')"
  >
    <template v-if="error !== null">
      <p class="text-sm text-error-text">
        {{ error }}
      </p>
    </template>

    <template v-else-if="descargando">
      <p class="text-sm text-text-2">
        Downloading {{ nombreModelo }}...
      </p>

      <div class="mt-3">
        <ProgressBar
          :percentage="porcentaje"
          :label="`Download of ${nombreModelo}`"
        />
      </div>

      <p class="mt-2 text-sm text-text">
        {{ Math.round(porcentaje) }}% ({{ descargado }} of {{ tamano }})
      </p>
      <p class="text-xs text-text-3">
        {{ restante }} remaining
      </p>
    </template>

    <template v-else>
      <p class="text-sm text-text-2">
        To analyze on this device, the browser needs to download the model
        {{ nombreModelo }} ({{ tamano }}).
      </p>
      <p class="mt-2 text-sm text-text-2">
        The model is downloaded once and stays on this device. Analysis runs
        locally; when a document is saved, its PDF is archived in private project
        storage. Document text is not sent to public AI services.
      </p>
      <p class="mt-2 text-xs text-text-3">
        At a speed of {{ ESTIMATED_DOWNLOAD_SPEED_MB_S }} MB/s, it will take about
        {{ minutosEstimados }} minutes.
      </p>
    </template>

    <template #acciones>
      <Button
        variante="secundario"
        @click="emit('close')"
      >
        {{ descargando ? 'Close' : 'Cancel' }}
      </Button>

      <Button
        v-if="error !== null"
        id="reintentar-descarga"
        variante="primary"
        @click="emit('reintentar')"
      >
        Retry
      </Button>

      <Button
        v-else-if="!descargando"
        id="confirmar-descarga"
        variante="primary"
        @click="emit('descargar')"
      >
        Download the model
      </Button>
    </template>
  </Dialog>
</template>
