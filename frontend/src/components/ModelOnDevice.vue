<script setup lang="ts">
/**
 * The model on this device (HU-05).
 *
 * This component makes downloading a **decision** rather than a surprise: it
 * shows whether the model is on the device, allows the user to accept or
 * remove it, and displays download progress.
 *
 * Its responsibilities, and nothing more:
 *
 * 1. **Whether the device can run the model.** Without WebGPU, on-device
 *    analysis is unavailable, and v1 has no alternative (SP-01, DP-11): the
 *    notice explains what is missing, why, and what to do; **no download is offered**.
 * 2. **Whether the model is already on the device.** If it is, nothing is
 *    downloaded and the application works without a connection (CA-07, CA-11).
 * 3. **The download**, with its consent dialog (CA-03) and visible progress
 *    (CA-05).
 * 4. **Removal**, for users who want to free up space (CA-10).
 */
import { computed, ref, watch } from 'vue'

import InlineNotice from '@/components/InlineNotice.vue'
import ProgressBar from '@/components/ProgressBar.vue'
import Button from '@/components/Button.vue'
import ModelDownloadDialog from '@/components/ModelDownloadDialog.vue'
import Dialog from '@/components/Dialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import {
  bytesDeModelo,
  formatoTamano,
  formatoTiempoRestante,
} from '@/services/browserAnalysisEngine'
import { TAMANO_MAXIMO_MODELO_MB } from '@/services/capabilities'
import { useCapabilitiesStore } from '@/stores/capabilities'
import { useDownloadsStore } from '@/stores/downloads'
import type { EngineModel } from '@/stores/model'

/**
 * Chrome's WebGPU documentation.
 *
 * The SP-08 notice must link to the browser documentation: someone who sees
 * "WebGPU is missing" may not know what that means, and the notice is not
 * useful without somewhere to learn more.
 */
const DOCUMENTACION_WEBGPU = 'https://developer.chrome.com/docs/web-platform/webgpu'

const props = defineProps<{
  /** The model in question. `null` when none is selected yet. */
  modelo: EngineModel | null
  /** Whether the device can run the model. */
  compatible: boolean
  /** Why the device is incompatible. */
  motivo: string | null
}>()

const downloads = useDownloadsStore()
const capabilities = useCapabilitiesStore()

/** Whether the download consent dialog is open. */
const descargandoAhora = ref(false)

/** Whether the removal confirmation dialog is open. */
const confirmandoBorrado = ref(false)

/** Model status on this device. */
const status = computed(() =>
  props.modelo === null ? null : downloads.statusDe(props.modelo.key),
)

/** Model size in bytes. */
const bytesTotales = computed(() =>
  props.modelo === null ? 0 : bytesDeModelo(props.modelo.estimated_vram_mb),
)

/** Whether the model exceeds the strict download limit in HU-05. */
const superaLimite = computed(
  () => props.modelo !== null && props.modelo.estimated_vram_mb > TAMANO_MAXIMO_MODELO_MB,
)

/** Model size, formatted for display. */
const tamano = computed(() => formatoTamano(bytesTotales.value))

/** Remaining time, formatted for display. */
const restante = computed(() =>
  formatoTiempoRestante(status.value?.segundosRestantes ?? null),
)

/** Download percentage. */
const porcentaje = computed(() => status.value?.porcentaje ?? 0)

/** Downloaded bytes, formatted for display. */
const descargado = computed(() =>
  formatoTamano(status.value?.bytesDescargados ?? 0),
)

/**
 * Check whether the model is in the cache.
 *
 * Repeat this check when the model changes: each model has its own copy on
 * the device.
 */
watch(
  () => props.modelo?.key,
  (clave) => {
    if (clave !== undefined) {
      void downloads.comprobar(clave)
    }
  },
  { immediate: true },
)

watch(
  () => status.value?.status,
  (nuevoEstado) => {
    // A completed download must not leave the consent dialog open: that dialog
    // is only for confirmation, progress, or retry.
    if (nuevoEstado === 'descargado' && descargandoAhora.value) {
      descargandoAhora.value = false
    }
  },
)

/** Open the dialog to request consent for the download. */
function pedirDescarga(): void {
  descargandoAhora.value = true
}

/**
 * Download the model.
 *
 * The dialog button calls this event handler, so the download (and the
 * request for persistent storage) starts here (CA-04).
 */
async function descargar(): Promise<void> {
  if (props.modelo === null) {
    return
  }
  await downloads.descargar(
    props.modelo.key,
    bytesTotales.value,
    undefined,
    capabilities.espacio?.libreMb,
  )
}

/** Retry a failed download. */
async function reintentar(): Promise<void> {
  await descargar()
}

/** Close the download dialog. */
function cerrarDialog(): void {
  descargandoAhora.value = false
}

/** Remove the model from the device after confirmation. */
async function borrar(): Promise<void> {
  if (props.modelo === null) {
    return
  }
  await downloads.borrar(props.modelo.key)
  confirmandoBorrado.value = false
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <InlineNotice
      v-if="!compatible"
      tone="error"
      :message="motivo ?? 'This device cannot run the analysis in the browser.'"
    />

    <p
      v-if="!compatible"
      class="text-sm text-text-2"
    >
      On-device analysis is unavailable while the browser lacks WebGPU. The rest of the
      application will continue to work.
      <a
        class="text-enlace hover:underline"
        :href="DOCUMENTACION_WEBGPU"
        target="_blank"
        rel="noreferrer"
      >WebGPU documentation</a>
    </p>

    <template v-else-if="modelo !== null && status !== null && superaLimite">
      <p class="text-sm text-text-2">
        {{ modelo.name }} ({{ tamano }})
      </p>
      <InlineNotice
        tone="error"
        :message="`This model exceeds the ${TAMANO_MAXIMO_MODELO_MB} MB download limit. Choose a smaller one.`"
      />
    </template>

    <template v-else-if="modelo !== null && status !== null">
      <div class="flex items-center justify-between gap-3">
        <p class="text-sm text-text-2">
          {{ modelo.name }} ({{ tamano }})
        </p>

        <StatusBadge
          v-if="status.status === 'descargado'"
          text="Ready"
          tone="success"
        />
        <StatusBadge
          v-else-if="status.status === 'descargando'"
          text="Downloading"
          tone="info"
        />
        <StatusBadge
          v-else-if="status.status === 'error'"
          text="Error"
          tone="error"
        />
        <StatusBadge
          v-else
          text="Not downloaded"
          tone="neutro"
        />
      </div>

      <template v-if="status.status === 'descargando'">
        <ProgressBar
          :percentage="porcentaje"
          :label="`Download of ${modelo.name}`"
        />
        <p class="text-sm text-text">
          {{ Math.round(porcentaje) }}% ({{ descargado }} of {{ tamano }})
        </p>
        <p class="text-xs text-text-3">
          {{ restante }} remaining
        </p>
      </template>

      <p
        v-else-if="status.status === 'descargado'"
        class="text-sm text-text-2"
      >
        The model is stored on this device. You will not have to download it again,
        and the analysis works without a connection.
      </p>

      <p
        v-else-if="status.status === 'error'"
        class="text-sm text-error-text"
      >
        {{ status.error?.message }}
      </p>

      <p
        v-else
        class="text-sm text-text-2"
      >
        The model is not on this device. Downloading it uses {{ tamano }} of
        storage, and it only needs to be downloaded once.
      </p>

      <InlineNotice
        v-if="status.persistenciaDenegada && status.status !== 'descargando'"
        tone="warning"
        message="The browser did not confirm persistent storage. The model downloaded correctly; while it stays in the cache you can use it without downloading it again. The browser may delete it if it needs space or if you clear this site's data."
      />

      <div class="flex items-center gap-2">
        <Button
          v-if="status.status === 'descargado'"
          id="borrar-modelo"
          variante="fantasma"
          @click="confirmandoBorrado = true"
        >
          Remove the model
        </Button>

        <Button
          v-else-if="status.status !== 'descargando'"
          id="descargar-modelo"
          variante="secundario"
          @click="status.status === 'error' ? reintentar() : pedirDescarga()"
        >
          {{ status.status === 'error' ? 'Retry' : 'Download the model' }}
        </Button>
      </div>
    </template>

    <ModelDownloadDialog
      :open="descargandoAhora"
      :nombre-modelo="modelo?.name ?? ''"
      :bytes-totales="bytesTotales"
      :descargando="status?.status === 'descargando'"
      :progreso="
        status === null
          ? null
          : {
            porcentaje: status.porcentaje,
            bytesDescargados: status.bytesDescargados,
            bytesTotales: status.bytesTotales,
            segundosRestantes: status.segundosRestantes,
          }
      "
      :error="status?.error?.message ?? null"
      @close="cerrarDialog"
      @descargar="descargar"
      @reintentar="reintentar"
    />

    <Dialog
      :open="confirmandoBorrado"
      title="Remove the model from this device"
      @close="confirmandoBorrado = false"
    >
      <p class="text-sm text-text-2">
        The model weights on this device are deleted and the space they use is
        released. The next time the model is used it has to be downloaded again.
      </p>

      <template #acciones>
        <Button
          variante="secundario"
          @click="confirmandoBorrado = false"
        >
          Cancel
        </Button>
        <Button
          id="confirmar-borrar-modelo"
          variante="peligro"
          @click="borrar"
        >
          Remove the model
        </Button>
      </template>
    </Dialog>
  </div>
</template>
