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
  modelSizeInBytes,
  formatSize,
  formatRemainingTime,
} from '@/services/browserAnalysisEngine'
import { MAX_MODEL_SIZE_MB } from '@/services/capabilities'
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
const WEBGPU_DOCUMENTATION = 'https://developer.chrome.com/docs/web-platform/webgpu'

const props = defineProps<{
  /** The model in question. `null` when none is selected yet. */
  model: EngineModel | null
  /** Whether the device can run the model. */
  compatible: boolean
  /** Why the device is incompatible. */
  reason: string | null
}>()

const downloads = useDownloadsStore()
const capabilities = useCapabilitiesStore()

/** Whether the download consent dialog is open. */
const requestingDownload = ref(false)

/** Whether the removal confirmation dialog is open. */
const confirmingRemoval = ref(false)

/** Model status on this device. */
const status = computed(() =>
  props.model === null ? null : downloads.statusOf(props.model.key),
)

/** Model size in bytes. */
const totalBytes = computed(() =>
  props.model === null ? 0 : modelSizeInBytes(props.model.estimated_vram_mb),
)

/** Whether the model exceeds the strict download limit in HU-05. */
const exceedsLimit = computed(
  () => props.model !== null && props.model.estimated_vram_mb > MAX_MODEL_SIZE_MB,
)

/** Model size, formatted for display. */
const size = computed(() => formatSize(totalBytes.value))

/** Remaining time, formatted for display. */
const remaining = computed(() =>
  formatRemainingTime(status.value?.remainingSeconds ?? null),
)

/** Download percentage. */
const percentage = computed(() => status.value?.percentage ?? 0)

/** Downloaded bytes, formatted for display. */
const downloaded = computed(() =>
  formatSize(status.value?.downloadedBytes ?? 0),
)

/**
 * Check whether the model is in the cache.
 *
 * Repeat this check when the model changes: each model has its own copy on
 * the device.
 */
watch(
  () => props.model?.key,
  (key) => {
    if (key !== undefined) {
      void downloads.check(key)
    }
  },
  { immediate: true },
)

watch(
  () => status.value?.status,
  (newStatus) => {
    // A completed download must not leave the consent dialog open: that dialog
    // is only for confirmation, progress, or retry.
    if (newStatus === 'downloaded' && requestingDownload.value) {
      requestingDownload.value = false
    }
  },
)

/** Open the dialog to request consent for the download. */
function requestDownload(): void {
  requestingDownload.value = true
}

/**
 * Download the model.
 *
 * The dialog button calls this event handler, so the download (and the
 * request for persistent storage) starts here (CA-04).
 */
async function download(): Promise<void> {
  if (props.model === null) {
    return
  }
  await downloads.download(
    props.model.key,
    totalBytes.value,
    undefined,
    capabilities.space?.freeMb,
  )
}

/** Retry a failed download. */
async function retry(): Promise<void> {
  await download()
}

/** Close the download dialog. */
function closeDialog(): void {
  requestingDownload.value = false
}

/** Remove the model from the device after confirmation. */
async function remove(): Promise<void> {
  if (props.model === null) {
    return
  }
  await downloads.remove(props.model.key)
  confirmingRemoval.value = false
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <InlineNotice
      v-if="!compatible"
      tone="error"
      :message="reason ?? 'This device cannot run the analysis in the browser.'"
    />

    <p
      v-if="!compatible"
      class="text-sm text-text-2"
    >
      On-device analysis is unavailable while the browser lacks WebGPU. The rest of the
      application will continue to work.
      <a
        class="text-link hover:underline"
        :href="WEBGPU_DOCUMENTATION"
        target="_blank"
        rel="noreferrer"
      >WebGPU documentation</a>
    </p>

    <template v-else-if="model !== null && status !== null && exceedsLimit">
      <p class="text-sm text-text-2">
        {{ model.name }} ({{ size }})
      </p>
      <InlineNotice
        tone="error"
        :message="`This model exceeds the ${MAX_MODEL_SIZE_MB} MB download limit. Choose a smaller one.`"
      />
    </template>

    <template v-else-if="model !== null && status !== null">
      <div class="flex items-center justify-between gap-3">
        <p class="text-sm text-text-2">
          {{ model.name }} ({{ size }})
        </p>

        <StatusBadge
          v-if="status.status === 'downloaded'"
          text="Ready"
          tone="success"
        />
        <StatusBadge
          v-else-if="status.status === 'downloading'"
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
          tone="neutral"
        />
      </div>

      <template v-if="status.status === 'downloading'">
        <ProgressBar
          :percentage="percentage"
          :label="`Download of ${model.name}`"
        />
        <p class="text-sm text-text">
          {{ Math.round(percentage) }}% ({{ downloaded }} of {{ size }})
        </p>
        <p class="text-xs text-text-3">
          {{ remaining }} remaining
        </p>
      </template>

      <p
        v-else-if="status.status === 'downloaded'"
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
        The model is not on this device. Downloading it uses {{ size }} of
        storage, and it only needs to be downloaded once.
      </p>

      <InlineNotice
        v-if="status.persistenceDenied && status.status !== 'downloading'"
        tone="warning"
        message="The browser did not confirm persistent storage. The model downloaded correctly; while it stays in the cache you can use it without downloading it again. The browser may delete it if it needs space or if you clear this site's data."
      />

      <div class="flex items-center gap-2">
        <Button
          v-if="status.status === 'downloaded'"
          id="remove-model"
          variant="ghost"
          @click="confirmingRemoval = true"
        >
          Remove the model
        </Button>

        <Button
          v-else-if="status.status !== 'downloading'"
          id="download-model"
          variant="secondary"
          @click="status.status === 'error' ? retry() : requestDownload()"
        >
          {{ status.status === 'error' ? 'Retry' : 'Download the model' }}
        </Button>
      </div>
    </template>

    <ModelDownloadDialog
      :open="requestingDownload"
      :model-name="model?.name ?? ''"
      :total-bytes="totalBytes"
      :downloading="status?.status === 'downloading'"
      :progress="
        status === null
          ? null
          : {
            percentage: status.percentage,
            downloadedBytes: status.downloadedBytes,
            totalBytes: status.totalBytes,
            remainingSeconds: status.remainingSeconds,
          }
      "
      :error="status?.error?.message ?? null"
      @close="closeDialog"
      @download="download"
      @retry="retry"
    />

    <Dialog
      :open="confirmingRemoval"
      title="Remove the model from this device"
      @close="confirmingRemoval = false"
    >
      <p class="text-sm text-text-2">
        The model weights on this device are deleted and the space they use is
        released. The next time the model is used it has to be downloaded again.
      </p>

      <template #actions>
        <Button
          variant="secondary"
          @click="confirmingRemoval = false"
        >
          Cancel
        </Button>
        <Button
          id="confirm-remove-model"
          variant="danger"
          @click="remove"
        >
          Remove the model
        </Button>
      </template>
    </Dialog>
  </div>
</template>
