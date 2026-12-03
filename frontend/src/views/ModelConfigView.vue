<script setup lang="ts">
/**
 * AI engine configuration (HU-04).
 *
 * The `/model` screen is protected by `model_configuration.view`. The backend
 * use case checks the permission; this view only controls which paths are shown
 * (AGENTS.md rule 2.2).
 *
 * Lo que hace, y es todo lo que hace:
 *
 * 1. **Shows the effective configuration**: the active model, its analysis
 *    parameters, and the source of each value (CA-01).
 * 2. **Lets users change the model** and warns when it may not fit the device
 *    (CA-07, SP-03).
 * 3. **Shows the derived chunk size** and its rationale. Chunk size is
 *    calculated, not entered (CA-02).
 * 4. **Adjusts temperature, context window, and overlap** (capability 6).
 * 5. **Detects device capability and suggests a model** without applying it;
 *    the user decides (CA-06, EC-04).
 * 6. **Saves** personal or organization configuration. Organization scope
 *    requires `model_configuration.edit` (SP-01).
 *
 * The displayed chunk size is a **preview**: the backend calculates the value
 * it saves. Both use the same formula (`SKILL.md` 10.2.3).
 */
import { computed, onMounted, ref } from 'vue'

import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import SelectField from '@/components/SelectField.vue'
import Slider from '@/components/Slider.vue'
import Dialog from '@/components/Dialog.vue'
import ModelOnDevice from '@/components/ModelOnDevice.vue'
import Panel from '@/components/Panel.vue'
import {
  advertenciaDeMemoria,
  sugerirModelo,
  TAMANO_MAXIMO_MODELO_MB,
} from '@/services/capabilities'
import { getChunkSizeReason, pagesPerChunk } from '@/services/chunkSize'
import { useCapabilitiesStore } from '@/stores/capabilities'
import { useModelStore, type ConfigurationScope, type EngineModel } from '@/stores/model'
import { usePermissionsStore } from '@/stores/permissions'

const modelStore = useModelStore()
const permissions = usePermissionsStore()
const capabilities = useCapabilitiesStore()

/** The scope being edited. */
const ambito = ref<ConfigurationScope>('usuario')

/** Form values. Chunk size is not included because it is derived. */
const selectedModel = ref('')
const ventana = ref(4096)
const solapamiento = ref(1)
const temperatura = ref(0.1)

/** Device capability. Detection never throws; failures are reported. */
const capabilitiesEquipo = computed(() => capabilities.capabilities)

/** Notice for the last action. Errors stay on the screen instead of using toasts. */
const aviso = ref<{ texto: string; tono: 'error' | 'warning' | 'success' } | null>(null)

/** Whether a save is in progress. */
const guardando = ref(false)

/** Whether the deletion dialog is open. */
const confirmandoBorrado = ref(false)

/** Whether the organization-save confirmation dialog is open. */
const confirmandoGuardado = ref(false)
const confirmandoProveedorExterno = ref(false)

onMounted(() => {
  void (async () => {
    await modelStore.cargar()
    aplicar(modelStore.configuracion)
    await capabilities.detect()
  })()
})

/** Scopes the user can edit. */
const opcionesDeAmbito = computed(() => {
  const options = [{ value: 'usuario', text: 'My configuration' }]
  if (permissions.has('model_configuration.edit')) {
    options.push({ value: 'organizacion', text: 'Organization policy' })
  }
  return options
})

/** The selected model, or `null` if it is no longer in the catalog (SP-08). */
const modeloActual = computed<EngineModel | null>(
  () => modelStore.modelos.find((unModelo) => unModelo.key === selectedModel.value) ?? null,
)

/** Downloadable options; keep the current model visible even if it exceeds the limit. */
const opcionesDeModelo = computed(() =>
  modelStore.modelos
    .filter(
        (unModelo) =>
        unModelo.estimated_vram_mb <= TAMANO_MAXIMO_MODELO_MB ||
        unModelo.key === selectedModel.value,
    )
    .map((unModelo) => ({
      value: unModelo.key,
      text:
        unModelo.estimated_vram_mb > TAMANO_MAXIMO_MODELO_MB
          ? `${unModelo.name} (exceeds the ${TAMANO_MAXIMO_MODELO_MB} MB limit)`
          : unModelo.name,
    })),
)

const modeloSuperaLimite = computed(
  () =>
    modeloActual.value !== null &&
    modeloActual.value.estimated_vram_mb > TAMANO_MAXIMO_MODELO_MB,
)

/** Maximum window: the model's context window. */
const maximoVentana = computed(() => modeloActual.value?.context_window ?? 4096)

/** Pages per chunk for the selected context window. */
const paginas = computed(() => pagesPerChunk(ventana.value))

/** Explanation for the derived chunk size (capability 5). */
const motivo = computed(() => getChunkSizeReason(ventana.value))

/** Overlap must be smaller than the chunk size. */
const maximoSolapamiento = computed(() => Math.max(0, paginas.value - 1))

/** The largest model the device can run, when it can be determined. */
const sugerencia = computed(() =>
  sugerirModelo(modelStore.modelos, capabilities.estimatedVramMb),
)

/** Warning when the selected model may not fit the device (CA-07). */
const advertenciaMemoria = computed(() =>
  modeloActual.value === null
    ? null
    : advertenciaDeMemoria(modeloActual.value, capabilities.estimatedVramMb),
)

/** Whether the saved model is no longer in the catalog (SP-08). */
const modeloNoDisponible = computed(
  () => selectedModel.value !== '' && modeloActual.value === null,
)

/** Whether the model uses thinking mode, which slows extraction (assumption 6). */
const modeloPensador = computed(() => modeloActual.value?.thinking_mode === true)

/** A model absent from the catalog cannot be saved. */
const puedeGuardar = computed(
  () =>
    selectedModel.value !== '' &&
    modeloActual.value !== null &&
    !modeloSuperaLimite.value &&
    !guardando.value,
)

/** Populate the form from a configuration. */
function aplicar(configuracion: typeof modelStore.configuracion): void {
  if (configuracion === null) {
    return
  }
  selectedModel.value = configuracion.model
  ventana.value = configuracion.context_window
  solapamiento.value = configuracion.overlap_pages
  temperatura.value = configuracion.temperature
}

/**
 * Select a model.
 *
 * When the model changes, reset the context window to that model's window:
 * the window **belongs** to the model (HU-04 assumption 4).
 */
function elegirModelo(nuevo: string): void {
  const elegido = modelStore.modelos.find((unModelo) => unModelo.key === nuevo)
  if (elegido !== undefined && elegido.estimated_vram_mb > TAMANO_MAXIMO_MODELO_MB) {
    aviso.value = {
      texto: `The model exceeds the ${TAMANO_MAXIMO_MODELO_MB} MB download limit. Choose a smaller model.`, tono: 'error',
    }
    return
  }

  selectedModel.value = nuevo
  if (elegido !== undefined) {
    ventana.value = elegido.context_window
  }
}

/** Change scope. Load organization scope from the server. */
async function cambiarAmbito(nuevo: string): Promise<void> {
  if (nuevo !== 'organizacion') {
    ambito.value = 'usuario'
    aplicar(modelStore.configuracion)
    return
  }

  ambito.value = 'organizacion'
  await modelStore.cargarDeOrganizacion()
  aplicar(modelStore.configuracionDeOrganizacion)
}

async function confirmarProveedorExterno(): Promise<void> {
  confirmandoProveedorExterno.value = false
  if (ambito.value === 'organizacion') {
    confirmandoGuardado.value = true
    return
  }
  await ejecutarGuardado()
}

/**
 * Save the configuration for the scope being edited.
 *
 * In **organization** scope, the change affects the whole team, so ask for
 * confirmation before saving (HU-04, 7.3).
 */
async function guardar(): Promise<void> {
  if (modeloActual.value?.provider === 'deepseek') {
    confirmandoProveedorExterno.value = true
    return
  }
  if (ambito.value === 'organizacion') {
    confirmandoGuardado.value = true
    return
  }
  await ejecutarGuardado()
}

/** Persist the configuration. */
async function ejecutarGuardado(): Promise<void> {
  guardando.value = true
  const resultado = await modelStore.guardar({
    ambito: ambito.value,
    modelo: selectedModel.value,
    ventana_contexto: ventana.value,
    overlap_paginas: solapamiento.value,
    temperatura: temperatura.value,
  })
  guardando.value = false
  confirmandoGuardado.value = false

  if (!resultado.ok) {
    aviso.value = { texto: resultado.message, tono: 'error' }
    return
  }

  aviso.value = { texto: resultado.message, tono: 'success' }
  aplicar(
    ambito.value === 'organizacion'
      ? modelStore.configuracionDeOrganizacion
      : modelStore.configuracion,
  )
}

/**
 * Delete the personal configuration.
 *
 * Deletion is explicit: the organization configuration applies again (CA-04).
 */
async function borrarPersonal(): Promise<void> {
  const resultado = await modelStore.borrarPersonal()
  confirmandoBorrado.value = false

  if (!resultado.ok) {
    aviso.value = { texto: resultado.message, tono: 'error' }
    return
  }

  aviso.value = { texto: resultado.message, tono: 'success' }
  aplicar(modelStore.configuracion)
}

/** Format the context window in tokens. */
function formatoTokens(valor: number): string {
  return `${valor} tokens`
}

/** Format overlap in pages. */
function formatoPaginas(valor: number): string {
  return `${valor} ${valor === 1 ? 'page' : 'pages'}`
}

/** Format temperature to two decimal places. */
function formatoTemperatura(valor: number): string {
  return valor.toFixed(2)
}
</script>

<template>
  <div>
    <header class="flex items-start justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Engine configuration
        </h1>
        <p class="mt-1 text-sm text-text-3">
          The model used for analysis and its parameters.
        </p>
      </div>

      <div class="flex items-end gap-2">
        <SelectField
          id="ambito"
          label="Configuration scope"
          ocultar-etiqueta
          v-model="ambito"
          :options="opcionesDeAmbito"
          :disabled="guardando"
          @update:model-value="cambiarAmbito"
        />

        <Button
          id="guardar-configuracion"
          variante="primary"
          :disabled="!puedeGuardar"
          @click="guardar"
        >
          Save
        </Button>
      </div>
    </header>

    <InlineNotice
      v-if="modelStore.error !== null"
      class="mt-6"
      :message="modelStore.error"
    />

    <InlineNotice
      v-if="aviso !== null"
      class="mt-6"
      :message="aviso.texto"
      :tone="aviso.tono"
    />

    <Loading
      v-if="!modelStore.cargados && modelStore.error === null"
      class="mt-6"
    />

    <template v-if="modelStore.cargados">
      <Panel
        class="mt-6"
        title="Engine model"
      >
        <SelectField
          id="modelo"
          label="Model"
          v-model="selectedModel"
          :options="opcionesDeModelo"
          :disabled="guardando"
          @update:model-value="elegirModelo"
        />

        <InlineNotice
          v-if="modeloActual?.provider === 'deepseek'"
          class="mt-3"
          tone="warning"
          message="Cloud inference sends document text to DeepSeek. Use synthetic or non-confidential documents only. This temporary local-test model is not private."
        />

        <p
          v-if="modeloActual !== null && modeloActual.note != null"
          class="mt-2 text-xs text-text-3"
        >
          {{ modeloActual.note }}
        </p>

        <InlineNotice
          v-if="modeloPensador"
          class="mt-3"
          tone="warning"
          message="Thinking mode: this model generates reasoning tokens that consume context and slow extraction. For structured extraction, Phi-4 mini and Llama 3.2 3B are recommended."
        />

        <InlineNotice
          v-if="modeloNoDisponible"
          class="mt-3"
          tone="error"
          message="The saved model is no longer in the catalog. The configuration is still valid to read, but it can no longer be saved with it."
        />

        <InlineNotice
          v-if="modeloSuperaLimite"
          class="mt-3"
          tone="error"
          :message="`The saved model exceeds the ${TAMANO_MAXIMO_MODELO_MB} MB download limit. Choose a smaller one to save another configuration.`"
        />

        <InlineNotice
          v-if="advertenciaMemoria !== null"
          class="mt-3"
          tone="warning"
          :message="advertenciaMemoria"
        />

        <div
          v-if="sugerencia !== null && sugerencia.key !== selectedModel"
          class="mt-3 border-t border-border pt-3"
        >
          <p class="text-sm text-text-2">
            For this device, the largest model that fits is
            {{ sugerencia.name }} ({{ sugerencia.estimated_vram_mb }} MB estimated VRAM).
          </p>
          <Button
            id="usar-sugerido"
            variante="fantasma"
            class="mt-1"
            @click="elegirModelo(sugerencia.key)"
          >
            Use this model
          </Button>
        </div>

        <p
          v-if="capabilitiesEquipo !== null && capabilitiesEquipo.motivo !== null"
          class="mt-3 text-xs text-text-3"
        >
          {{ capabilitiesEquipo.motivo }}
        </p>
      </Panel>

      <Panel
        class="mt-4"
        title="Model on this device"
      >
        <ModelOnDevice
          v-if="modeloActual?.provider !== 'deepseek'"
          :modelo="modeloActual"
          :compatible="capabilities.compatible"
          :motivo="capabilities.reason"
        />

        <p
          v-if="modeloActual === null"
          class="text-sm text-text-2"
        >
          No model is available to prepare on this device. Choose one from the
          catalog.
        </p>
      </Panel>

      <Panel
        class="mt-4"
        title="Parameters"
      >
        <div class="grid gap-4 lg:grid-cols-3">
          <Slider
            id="ventana-contexto"
            v-model="ventana"
            label="Context window"
            :min="2048"
            :max="maximoVentana"
            :step="128"
            :formato-valor="formatoTokens"
            :disabled="guardando"
            help="It is the model's context window. Lowering it makes the chunk smaller."
          />

          <Slider
            id="solapamiento"
            v-model="solapamiento"
            label="Overlap between blocks"
            :min="0"
            :max="maximoSolapamiento"
            :step="1"
            :formato-valor="formatoPaginas"
            :disabled="guardando"
            help="Pages repeated between consecutive chunks. With zero overlap, information at a chunk boundary can be lost."
          />

          <Slider
            id="temperatura"
            v-model="temperatura"
            label="Temperature"
            :min="0"
            :max="1"
            :step="0.05"
            :formato-valor="formatoTemperatura"
            :disabled="guardando"
            help="Keep it low for risk analysis: the model extracts; it does not invent."
          />
        </div>

        <div class="mt-4 border-t border-border pt-3">
          <p class="text-sm font-semibold text-text-2">
            Block size
          </p>
          <p class="font-mono text-sm tabular-nums text-text">
            {{ paginas }} {{ paginas === 1 ? 'page per chunk' : 'pages per chunk' }}
          </p>
          <p class="mt-1 text-xs text-text-3">
            {{ motivo }}
          </p>
        </div>

        <div class="mt-4 border-t border-border pt-3">
          <Button
            id="borrar-configuracion"
            variante="fantasma"
            :disabled="guardando || ambito !== 'usuario'"
            @click="confirmandoBorrado = true"
          >
            Remove my configuration
          </Button>
        </div>
      </Panel>
    </template>

    <Dialog
      :open="confirmandoGuardado"
      title="Change the device configuration"
      @close="confirmandoGuardado = false"
    >
      <p class="text-sm text-text-2">
        This change affects everyone in the organization: their analyses will
        use these values. People with a personal configuration will continue to
        use their own.
      </p>

      <template #acciones>
        <Button
          variante="secundario"
          @click="confirmandoGuardado = false"
        >
          Cancel
        </Button>
        <Button
          id="confirmar-guardado"
          variante="primary"
          :disabled="guardando"
          @click="ejecutarGuardado"
        >
          Save for the organization
        </Button>
      </template>
    </Dialog>

    <Dialog
      :open="confirmandoProveedorExterno"
      title="Send document text to DeepSeek?"
      @close="confirmandoProveedorExterno = false"
    >
      <p class="text-sm text-text-2">
        DeepSeek is a public external service. The text extracted from each document block will be sent outside this project. Continue only with synthetic or non-confidential data.
      </p>
      <template #acciones>
        <Button
          variante="secundario"
          @click="confirmandoProveedorExterno = false"
        >
          Cancel
        </Button>
        <Button
          variante="peligro"
          @click="confirmarProveedorExterno"
        >
          I understand; enable DeepSeek
        </Button>
      </template>
    </Dialog>

    <Dialog
      :open="confirmandoBorrado"
      title="Remove the personal configuration"
      @close="confirmandoBorrado = false"
    >
      <p class="text-sm text-text-2">
        This removes the personal configuration. If the organization has one,
        it will apply again; otherwise, the system defaults will be used.
      </p>

      <template #acciones>
        <Button
          variante="secundario"
          @click="confirmandoBorrado = false"
        >
          Cancel
        </Button>
        <Button
          id="confirmar-borrado"
          variante="peligro"
          @click="borrarPersonal"
        >
          Remove
        </Button>
      </template>
    </Dialog>
  </div>
</template>
