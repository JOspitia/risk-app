<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref } from 'vue'

import Button from '@/components/Button.vue'
import InlineNotice from '@/components/InlineNotice.vue'
import Loading from '@/components/Loading.vue'
import Pagination from '@/components/Pagination.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import {
  createSavedRiskView,
  listSavedRiskViews,
  updateSavedRiskView,
  type SavedRiskViewFilters,
} from '@/services/savedRiskViews'

const props = defineProps<{ filters: SavedRiskViewFilters; scopeSignal: AbortSignal }>()
const emit = defineEmits<{ apply: [filters: SavedRiskViewFilters] }>()

// Discard both responses and errors from requests that outlive the scope
// or the screen. The parent also keys this component by account and organization.
const controller = new AbortController()
const signal = AbortSignal.any([controller.signal, props.scopeSignal])
onScopeDispose(() => controller.abort())

const views = ref<Awaited<ReturnType<typeof listSavedRiskViews>>>()
const selectedId = ref('')
const name = ref('')
const loading = ref(false)
const saving = ref(false)
const failedPage = ref<number | null>(null)
const saveError = ref('')
const confirmation = ref('')
const busy = computed(() => loading.value || saving.value)
const selected = computed(() => views.value?.items.find(({ id }) => id === selectedId.value))
const options = computed(() => views.value?.items.map(({ id, name }) => ({ value: id, text: name })) ?? [])

async function load(page = 1): Promise<void> {
  if (loading.value || signal.aborted) return
  loading.value = true
  failedPage.value = null
  try {
    const result = await listSavedRiskViews(page, signal)
    if (signal.aborted) return
    views.value = result
    if (!selected.value) selectedId.value = ''
  } catch {
    if (!signal.aborted) failedPage.value = page
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

onMounted(() => void load())

function open(): void {
  if (selected.value && !signal.aborted) emit('apply', selected.value.filters)
}

async function save(update: boolean): Promise<void> {
  const target = update ? selected.value : undefined
  const viewName = update ? target?.name : name.value.trim()
  if (!viewName || busy.value || signal.aborted) return
  const body = { name: viewName, filters: { ...props.filters } }
  saving.value = true
  saveError.value = ''
  confirmation.value = ''
  try {
    if (target) {
      const updated = await updateSavedRiskView(target.id, body, signal)
      if (signal.aborted || !views.value) return
      views.value.items = views.value.items.map((view) => view.id === updated.id ? updated : view)
      confirmation.value = 'Saved view updated.'
    } else {
      await createSavedRiskView(body, signal)
      if (signal.aborted) return
      name.value = ''
      confirmation.value = 'Saved view created.'
      await load(views.value?.page)
    }
  } catch {
    if (!signal.aborted) saveError.value = update ? 'Could not update the saved view.' : 'Could not create the saved view.'
  } finally {
    if (!signal.aborted) saving.value = false
  }
}
</script>

<template>
  <section
    aria-labelledby="saved-risk-views-heading"
    class="space-y-3 border border-border bg-surface p-4"
  >
    <h2
      id="saved-risk-views-heading"
      class="font-semibold text-text"
    >
      Personal saved views
    </h2>
    <p class="text-sm text-text-3">
      Save the current report search, finding search, and finding status. Changing filters does not update a saved view.
    </p>
    <Loading v-if="loading" />
    <div
      v-if="failedPage !== null"
      class="flex flex-wrap items-center gap-2"
    >
      <InlineNotice message="Could not load saved views." />
      <Button
        variant="secondary"
        :disabled="busy"
        @click="load(failedPage)"
      >
        Retry
      </Button>
    </div>
    <p
      v-if="!loading && views?.total === 0"
      class="text-sm text-text-3"
    >
      No saved views yet.
    </p>
    <fieldset
      class="space-y-3"
      :disabled="busy"
    >
      <div class="flex flex-wrap items-end gap-2">
        <SelectField
          id="saved-risk-view"
          v-model="selectedId"
          label="Saved view"
          placeholder="Choose a saved view"
          :options="options"
          :disabled="options.length === 0"
        />
        <Button
          variant="secondary"
          :disabled="!selected"
          @click="open"
        >
          Open view
        </Button>
        <Button
          variant="secondary"
          :disabled="!selected"
          @click="save(true)"
        >
          Update selected view
        </Button>
      </div>
      <Pagination
        v-if="views && views.total > views.size"
        :page="views.page"
        :total="views.total"
        :size="views.size"
        @change="load"
      />
      <form
        class="flex flex-wrap items-end gap-2"
        @submit.prevent="save(false)"
      >
        <TextField
          id="saved-view-name"
          v-model="name"
          label="New view name"
          required
        />
        <Button
          type="submit"
          variant="secondary"
          :disabled="!name.trim()"
        >
          Save as new view
        </Button>
      </form>
    </fieldset>
    <p
      v-if="saving"
      class="text-sm text-text-3"
      role="status"
    >
      Saving…
    </p>
    <InlineNotice
      v-if="saveError"
      :message="saveError"
    />
    <InlineNotice
      v-if="confirmation"
      :message="confirmation"
      tone="success"
    />
  </section>
</template>
