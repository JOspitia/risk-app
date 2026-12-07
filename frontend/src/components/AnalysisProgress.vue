<script setup lang="ts">
/**
 * The analysis progress view (HU-08).
 *
 * Section 10 of `docs/FRONTEND-ARCHITECTURE.md`: the live progress of an
 * analysis — the status of the attempt, the bar, the activity list with its
 * pages, and the number of inference requests the document needs.
 *
 * **The progress belongs to the process, not to the reader**: it is a
 * reading surface with the status of the attempt and what it is doing. The
 * document text is never drawn here.
 */
import ProgressBar from '@/components/ProgressBar.vue'

withDefaults(
  defineProps<{
    /** The status of the attempt, in plain words. */
    status: string
    /** The time the attempt has taken. */
    elapsedTime: string
    /** The progress of the attempt, from 0 to 100. */
    percentage: number
    /** What the pipeline is doing right now. */
    description: string
    /** The activities of the attempt. */
    activities?: Array<{ message: string; startPage: number | null; endPage: number | null }>
    /** The number of inference requests the document needs. */
    totalChunks?: number
  }>(),
  {
    activities: () => [],
    totalChunks: 0,
  },
)
</script>

<template>
  <div>
    <p
      class="mb-2 text-sm text-text-2"
      role="status"
    >
      Status: {{ status }} · Elapsed time: {{ elapsedTime }}
    </p>

    <ProgressBar
      :percentage="percentage"
      label="Analysis progress"
    />

    <p
      class="mt-2 text-sm text-text-2"
      role="status"
    >
      {{ description }}
    </p>

    <ol
      v-if="activities.length > 0"
      class="mt-3 space-y-1 border-t border-border pt-3 text-xs text-text-3"
      aria-label="Job activity"
    >
      <li
        v-for="(activity, index) in activities"
        :key="index"
      >
        {{ activity.message }}<span v-if="activity.startPage !== null"> · pages {{ activity.startPage }}-{{ activity.endPage }}</span>
      </li>
    </ol>

    <p
      v-if="totalChunks > 0"
      class="mt-1 text-xs text-text-3"
    >
      Analysis requires {{ totalChunks }} inference requests.
    </p>
  </div>
</template>
