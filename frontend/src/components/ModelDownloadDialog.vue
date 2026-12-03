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
  formatSize,
  formatRemainingTime,
  estimatedSeconds,
  ESTIMATED_DOWNLOAD_SPEED_MB_S,
  type DownloadProgress,
} from '@/services/browserAnalysisEngine'

const props = withDefaults(
  defineProps<{
    /** Whether the dialog is open. */
    open?: boolean
    /** Name of the model to download. */
    modelName: string
    /** Total expected download size in bytes. */
    totalBytes: number
    /** Whether the download is in progress. */
    downloading?: boolean
    /** Download progress, if available. */
    progress?: DownloadProgress | null
    /** Most recent error message, if any. */
    error?: string | null
  }>(),
  {
    open: false,
    downloading: false,
    progress: null,
    error: null,
  },
)

const emit = defineEmits<{
  close: []
  download: []
  retry: []
}>()

/** Download size, formatted for display. */
const size = computed(() => formatSize(props.totalBytes))

/** Estimated minutes at the assumed download speed. */
const estimatedMinutes = computed(() => Math.max(1, Math.round(estimatedSeconds(props.totalBytes) / 60)))

/** Percentage of the current download. */
const percentage = computed(() => props.progress?.percentage ?? 0)

/** Downloaded bytes, formatted for display. */
const downloaded = computed(() => formatSize(props.progress?.downloadedBytes ?? 0))

/** Remaining time, formatted for display. */
const remaining = computed(() => formatRemainingTime(props.progress?.remainingSeconds ?? null))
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

    <template v-else-if="downloading">
      <p class="text-sm text-text-2">
        Downloading {{ modelName }}...
      </p>

      <div class="mt-3">
        <ProgressBar
          :percentage="percentage"
          :label="`Download of ${modelName}`"
        />
      </div>

      <p class="mt-2 text-sm text-text">
        {{ Math.round(percentage) }}% ({{ downloaded }} of {{ size }})
      </p>
      <p class="text-xs text-text-3">
        {{ remaining }} remaining
      </p>
    </template>

    <template v-else>
      <p class="text-sm text-text-2">
        To analyze on this device, the browser needs to download the model
        {{ modelName }} ({{ size }}).
      </p>
      <p class="mt-2 text-sm text-text-2">
        The model is downloaded once and stays on this device. Analysis runs
        locally; when a document is saved, its PDF is archived in private project
        storage. Document text is not sent to public AI services.
      </p>
      <p class="mt-2 text-xs text-text-3">
        At a speed of {{ ESTIMATED_DOWNLOAD_SPEED_MB_S }} MB/s, it will take about
        {{ estimatedMinutes }} minutes.
      </p>
    </template>

    <template #actions>
      <Button
        variant="secondary"
        @click="emit('close')"
      >
        {{ downloading ? 'Close' : 'Cancel' }}
      </Button>

      <Button
        v-if="error !== null"
        id="retry-download"
        variant="primary"
        @click="emit('retry')"
      >
        Retry
      </Button>

      <Button
        v-else-if="!downloading"
        id="confirm-download"
        variant="primary"
        @click="emit('download')"
      >
        Download the model
      </Button>
    </template>
  </Dialog>
</template>
