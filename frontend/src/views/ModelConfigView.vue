<script setup lang="ts">
/**
 * AI engine configuration (HU-04).
 *
 * The `/model` screen is protected by `model_configuration.view`. The backend
 * use case checks the permission; this view only controls which paths are shown
 * (AGENTS.md rule 2.2).
 *
 * What it does, and all it does:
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
  memoryWarning,
  suggestModel,
  MAX_MODEL_SIZE_MB,
} from '@/services/capabilities'
import { getChunkSizeReason, pagesPerChunk } from '@/services/chunkSize'
import { useCapabilitiesStore } from '@/stores/capabilities'
import { useModelStore, type ConfigurationScope, type EngineModel } from '@/stores/model'
import { usePermissionsStore } from '@/stores/permissions'

const modelStore = useModelStore()
const permissions = usePermissionsStore()
const capabilities = useCapabilitiesStore()

/** The scope being edited. */
const scope = ref<ConfigurationScope>('user')

/** Form values. Chunk size is not included because it is derived. */
const selectedModel = ref('')
const contextWindow = ref(4096)
const overlap = ref(1)
const temperature = ref(0.1)

/** Device capability. Detection never throws; failures are reported. */
const deviceCapabilities = computed(() => capabilities.capabilities)

/** Notice for the last action. Errors stay on the screen instead of using toasts. */
const notice = ref<{ text: string; tone: 'error' | 'warning' | 'success' } | null>(null)

/** Whether a save is in progress. */
const saving = ref(false)

/** Whether the deletion dialog is open. */
const confirmingRemoval = ref(false)

/** Whether the organization-save confirmation dialog is open. */
const confirmingSave = ref(false)
const confirmingExternalProvider = ref(false)

onMounted(() => {
  void (async () => {
    await modelStore.load()
    apply(modelStore.configuration)
    await capabilities.detect()
  })()
})

/** Scopes the user can edit. */
const scopeOptions = computed(() => {
  const options = [{ value: 'user', text: 'My configuration' }]
  if (permissions.has('model_configuration.edit')) {
    options.push({ value: 'organization', text: 'Organization policy' })
  }
  return options
})

/** The selected model, or `null` if it is no longer in the catalog (SP-08). */
const currentModel = computed<EngineModel | null>(
  () => modelStore.models.find((aModel: EngineModel) => aModel.key === selectedModel.value) ?? null,
)

/** Downloadable options; keep the current model visible even if it exceeds the limit. */
const modelOptions = computed(() =>
  modelStore.models
    .filter(
        (aModel: EngineModel) =>
        aModel.estimated_vram_mb <= MAX_MODEL_SIZE_MB ||
        aModel.key === selectedModel.value,
    )
    .map((aModel: EngineModel) => ({
      value: aModel.key,
      text:
        aModel.estimated_vram_mb > MAX_MODEL_SIZE_MB
          ? `${aModel.name} (exceeds the ${MAX_MODEL_SIZE_MB} MB limit)`
          : aModel.name,
    })),
)

const modelExceedsLimit = computed(
  () =>
    currentModel.value !== null &&
    currentModel.value.estimated_vram_mb > MAX_MODEL_SIZE_MB,
)

/** Maximum window: the model's context window. */
const maxContextWindow = computed(() => currentModel.value?.context_window ?? 4096)

/** Pages per chunk for the selected context window. */
const pages = computed(() => pagesPerChunk(contextWindow.value))

/** Explanation for the derived chunk size (capability 5). */
const chunkSizeReason = computed(() => getChunkSizeReason(contextWindow.value))

/** Overlap must be smaller than the chunk size. */
const maxOverlap = computed(() => Math.max(0, pages.value - 1))

/** The largest model the device can run, when it can be determined. */
const suggestion = computed(() =>
  suggestModel(modelStore.models, capabilities.estimatedVramMb),
)

/** Warning when the selected model may not fit the device (CA-07). */
const memoryWarningText = computed(() =>
  currentModel.value === null
    ? null
    : memoryWarning(currentModel.value, capabilities.estimatedVramMb),
)

/** Whether the saved model is no longer in the catalog (SP-08). */
const modelUnavailable = computed(
  () => selectedModel.value !== '' && currentModel.value === null,
)

/** Whether the model uses thinking mode, which slows extraction (assumption 6). */
const thinkingModel = computed(() => currentModel.value?.thinking_mode === true)

/** A model absent from the catalog cannot be saved. */
const canSave = computed(
  () =>
    selectedModel.value !== '' &&
    currentModel.value !== null &&
    !modelExceedsLimit.value &&
    !saving.value,
)

/** Populate the form from a configuration. */
function apply(configuration: typeof modelStore.configuration): void {
  if (configuration === null) {
    return
  }
  selectedModel.value = configuration.model
  contextWindow.value = configuration.context_window
  overlap.value = configuration.overlap_pages
  temperature.value = configuration.temperature
}

/**
 * Select a model.
 *
 * When the model changes, reset the context window to that model's window:
 * the window **belongs** to the model (HU-04 assumption 4).
 */
function selectModel(next: string): void {
  const chosen = modelStore.models.find((aModel: EngineModel) => aModel.key === next)
  if (chosen !== undefined && chosen.estimated_vram_mb > MAX_MODEL_SIZE_MB) {
    notice.value = {
      text: `The model exceeds the ${MAX_MODEL_SIZE_MB} MB download limit. Choose a smaller model.`, tone: 'error',
    }
    return
  }

  selectedModel.value = next
  if (chosen !== undefined) {
    contextWindow.value = chosen.context_window
  }
}

/** Change scope. Load organization scope from the server. */
async function changeScope(next: string): Promise<void> {
  if (next !== 'organization') {
    scope.value = 'user'
    apply(modelStore.configuration)
    return
  }

  scope.value = 'organization'
  await modelStore.loadOrganization()
  apply(modelStore.organizationConfiguration)
}

async function confirmExternalProvider(): Promise<void> {
  confirmingExternalProvider.value = false
  if (scope.value === 'organization') {
    confirmingSave.value = true
    return
  }
  await runSave()
}

/**
 * Save the configuration for the scope being edited.
 *
 * In **organization** scope, the change affects the whole team, so ask for
 * confirmation before saving (HU-04, 7.3).
 */
async function save(): Promise<void> {
  if (currentModel.value?.provider === 'deepseek') {
    confirmingExternalProvider.value = true
    return
  }
  if (scope.value === 'organization') {
    confirmingSave.value = true
    return
  }
  await runSave()
}

/** Persist the configuration. */
async function runSave(): Promise<void> {
  saving.value = true
  const result = await modelStore.save({
    scope: scope.value,
    model: selectedModel.value,
    context_window: contextWindow.value,
    overlap_pages: overlap.value,
    temperature: temperature.value,
  })
  saving.value = false
  confirmingSave.value = false

  if (!result.ok) {
    notice.value = { text: result.message, tone: 'error' }
    return
  }

  notice.value = { text: result.message, tone: 'success' }
  apply(
    scope.value === 'organization'
      ? modelStore.organizationConfiguration
      : modelStore.configuration,
  )
}

/**
 * Delete the personal configuration.
 *
 * Deletion is explicit: the organization configuration applies again (CA-04).
 */
async function deletePersonal(): Promise<void> {
  const result = await modelStore.deletePersonal()
  confirmingRemoval.value = false

  if (!result.ok) {
    notice.value = { text: result.message, tone: 'error' }
    return
  }

  notice.value = { text: result.message, tone: 'success' }
  apply(modelStore.configuration)
}

/** Format the context window in tokens. */
function formatTokens(value: number): string {
  return `${value} tokens`
}

/** Format overlap in pages. */
function formatPages(value: number): string {
  return `${value} ${value === 1 ? 'page' : 'pages'}`
}

/** Format temperature to two decimal places. */
function formatTemperature(value: number): string {
  return value.toFixed(2)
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
          id="scope"
          label="Configuration scope"
          hide-label
          v-model="scope"
          :options="scopeOptions"
          :disabled="saving"
          @update:model-value="changeScope"
        />

        <Button
          id="save-configuration"
          variant="primary"
          :disabled="!canSave"
          @click="save"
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
      v-if="notice !== null"
      class="mt-6"
      :message="notice.text"
      :tone="notice.tone"
    />

    <Loading
      v-if="!modelStore.loaded && modelStore.error === null"
      class="mt-6"
    />

    <template v-if="modelStore.loaded">
      <Panel
        class="mt-6"
        title="Engine model"
      >
        <SelectField
          id="model"
          label="Model"
          v-model="selectedModel"
          :options="modelOptions"
          :disabled="saving"
          @update:model-value="selectModel"
        />

        <InlineNotice
          v-if="currentModel?.provider === 'deepseek'"
          class="mt-3"
          tone="warning"
          message="Cloud inference sends document text to DeepSeek. Use synthetic or non-confidential documents only. This temporary local-test model is not private."
        />

        <p
          v-if="currentModel !== null && currentModel.note != null"
          class="mt-2 text-xs text-text-3"
        >
          {{ currentModel.note }}
        </p>

        <InlineNotice
          v-if="thinkingModel"
          class="mt-3"
          tone="warning"
          message="Thinking mode: this model generates reasoning tokens that consume context and slow extraction. For structured extraction, Phi-4 mini and Llama 3.2 3B are recommended."
        />

        <InlineNotice
          v-if="modelUnavailable"
          class="mt-3"
          tone="error"
          message="The saved model is no longer in the catalog. The configuration is still valid to read, but it can no longer be saved with it."
        />

        <InlineNotice
          v-if="modelExceedsLimit"
          class="mt-3"
          tone="error"
          :message="`The saved model exceeds the ${MAX_MODEL_SIZE_MB} MB download limit. Choose a smaller one to save another configuration.`"
        />

        <InlineNotice
          v-if="memoryWarningText !== null"
          class="mt-3"
          tone="warning"
          :message="memoryWarningText"
        />

        <div
          v-if="suggestion !== null && suggestion.key !== selectedModel"
          class="mt-3 border-t border-border pt-3"
        >
          <p class="text-sm text-text-2">
            For this device, the largest model that fits is
            {{ suggestion.name }} ({{ suggestion.estimated_vram_mb }} MB estimated VRAM).
          </p>
          <Button
            id="use-suggested"
            variant="ghost"
            class="mt-1"
            @click="selectModel(suggestion.key)"
          >
            Use this model
          </Button>
        </div>

        <p
          v-if="deviceCapabilities !== null && deviceCapabilities.reason !== null"
          class="mt-3 text-xs text-text-3"
        >
          {{ deviceCapabilities.reason }}
        </p>
      </Panel>

      <Panel
        class="mt-4"
        title="Model on this device"
      >
        <ModelOnDevice
          v-if="currentModel?.provider !== 'deepseek'"
          :model="currentModel"
          :compatible="capabilities.compatible"
          :reason="capabilities.reason"
        />

        <p
          v-if="currentModel === null"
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
            id="context-window"
            v-model="contextWindow"
            label="Context window"
            :min="2048"
            :max="maxContextWindow"
            :step="128"
            :format-value="formatTokens"
            :disabled="saving"
            help="It is the model's context window. Lowering it makes the chunk smaller."
          />

          <Slider
            id="overlap"
            v-model="overlap"
            label="Overlap between blocks"
            :min="0"
            :max="maxOverlap"
            :step="1"
            :format-value="formatPages"
            :disabled="saving"
            help="Pages repeated between consecutive chunks. With zero overlap, information at a chunk boundary can be lost."
          />

          <Slider
            id="temperature"
            v-model="temperature"
            label="Temperature"
            :min="0"
            :max="1"
            :step="0.05"
            :format-value="formatTemperature"
            :disabled="saving"
            help="Keep it low for risk analysis: the model extracts; it does not invent."
          />
        </div>

        <div class="mt-4 border-t border-border pt-3">
          <p class="text-sm font-semibold text-text-2">
            Block size
          </p>
          <p class="font-mono text-sm tabular-nums text-text">
            {{ pages }} {{ pages === 1 ? 'page per chunk' : 'pages per chunk' }}
          </p>
          <p class="mt-1 text-xs text-text-3">
            {{ chunkSizeReason }}
          </p>
        </div>

        <div class="mt-4 border-t border-border pt-3">
          <Button
            id="remove-configuration"
            variant="ghost"
            :disabled="saving || scope !== 'user'"
            @click="confirmingRemoval = true"
          >
            Remove my configuration
          </Button>
        </div>
      </Panel>
    </template>

    <Dialog
      :open="confirmingSave"
      title="Change the device configuration"
      @close="confirmingSave = false"
    >
      <p class="text-sm text-text-2">
        This change affects everyone in the organization: their analyses will
        use these values. People with a personal configuration will continue to
        use their own.
      </p>

      <template #actions>
        <Button
          variant="secondary"
          @click="confirmingSave = false"
        >
          Cancel
        </Button>
        <Button
          id="confirm-save"
          variant="primary"
          :disabled="saving"
          @click="runSave"
        >
          Save for the organization
        </Button>
      </template>
    </Dialog>

    <Dialog
      :open="confirmingExternalProvider"
      title="Send document text to DeepSeek?"
      @close="confirmingExternalProvider = false"
    >
      <p class="text-sm text-text-2">
        DeepSeek is a public external service. The text extracted from each document block will be sent outside this project. Continue only with synthetic or non-confidential data.
      </p>
      <template #actions>
        <Button
          variant="secondary"
          @click="confirmingExternalProvider = false"
        >
          Cancel
        </Button>
        <Button
          variant="danger"
          @click="confirmExternalProvider"
        >
          I understand; enable DeepSeek
        </Button>
      </template>
    </Dialog>

    <Dialog
      :open="confirmingRemoval"
      title="Remove the personal configuration"
      @close="confirmingRemoval = false"
    >
      <p class="text-sm text-text-2">
        This removes the personal configuration. If the organization has one,
        it will apply again; otherwise, the system defaults will be used.
      </p>

      <template #actions>
        <Button
          variant="secondary"
          @click="confirmingRemoval = false"
        >
          Cancel
        </Button>
        <Button
          id="confirm-removal"
          variant="danger"
          @click="deletePersonal"
        >
          Remove
        </Button>
      </template>
    </Dialog>
  </div>
</template>
