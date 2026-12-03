<script setup lang="ts">
/**
 * Extraction template editor (HU-11).
 *
 * The `/templates/:id` view is protected by `templates.edit`, which is
 * assigned to administrators. The backend use case checks the permission
 * (`AGENTS.md`, rule 2.2).
 *
 * The same view creates and edits. The creation path is `/templates/new`:
 *
 * - **Creating**: enter a name. The name identifies the template within the
 *   organization (S2).
 * - **Editing**: show the name as text; it cannot be changed. Saving creates a
 *   **new version** and leaves the previous one unchanged (CA-01).
 *
 * The schema is entered as JSON (visual editing is out of scope). **Errors
 * appear on the field that caused them**: invalid JSON is not submitted, and
 * a backend 422 naming an unsupported construct appears on the schema field
 * (section 12 of `docs/FRONTEND-ARCHITECTURE.md`).
 *
 * Version history allows an earlier version to be activated (7.4) or the
 * active version to be deactivated. Deactivation requires confirmation: new
 * analyses return 422 until a version is activated (SP-12).
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import TextField from '@/components/TextField.vue'
import Loading from '@/components/Loading.vue'
import Dialog from '@/components/Dialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import {
  activateTemplateVersion,
  createTemplate,
  deactivateTemplateVersion,
  updateTemplate,
  NEW_TEMPLATE_ID,
  getTemplate,
  type TemplateDetails,
} from '@/services/templates'

/**
 * JSON Schema constructs not supported by the model.
 *
 * The backend rejects these on save (SP-03) and **names** the unsupported
 * construct. This list lets the view identify schema errors.
 */
const UNSUPPORTED_CONSTRUCTS = [
  'oneOf',
  'anyOf',
  'allOf',
  'not',
  'patternProperties',
  'dependentSchemas',
  'if/then/else',
]

const route = useRoute()
const router = useRouter()

/** Template identifier from the route. */
const templateId = computed(() => {
  const value = route.params['id']
  if (typeof value === 'string') return value
  if (Array.isArray(value) && typeof value[0] === 'string') return value[0]
  return ''
})

/** Whether this is the template creation route. */
const isNew = computed(() => templateId.value === NEW_TEMPLATE_ID)

/** Details of the template being edited. */
const template = ref<TemplateDetails | null>(null)

/** Form values. */
const name = ref('')
const instruction = ref('')
/** Schema text entered by the user. */
const schemaText = ref('')

/** Field-level errors. */
const nameError = ref<string | null>(null)
const instructionError = ref<string | null>(null)
const schemaError = ref<string | null>(null)

/** API error message, if the operation failed. Kept in the view. */
const error = ref<string | null>(null)
/** Success message from the last operation. */
const success = ref<string | null>(null)

/** Whether the view is loading template details. */
const loading = ref(false)
/** Whether a save operation is in progress. */
const saving = ref(false)

/** Whether the deactivation dialog is open. */
const confirmingDeactivation = ref(false)
/** Version selected for deactivation. */
const versionToDeactivate = ref<number | null>(null)

onMounted(() => {
  if (!isNew.value) {
    void loadTemplate()
  }
})

/** Label for the active version. */
const versionText = computed(() => {
  const version = template.value?.active_version ?? null
  return version === null ? 'No active version' : `Version ${version}`
})

/**
 * Whether the error belongs to the schema.
 *
 * The backend rejects a schema that uses an unsupported construct and names
 * it in the message (SP-03). Other errors appear in the view-level notice.
 */
function isSchemaError(failure: ApiError): boolean {
  const text = `${failure.code} ${failure.detail}`.toLowerCase()
  if (text.includes('schema')) {
    return true
  }
  return UNSUPPORTED_CONSTRUCTS.some((construct) =>
    construct === 'not'
      ? /\bnot\s*:/.test(text)
      : text.includes(construct.toLowerCase()),
  )
}

/**
 * Parse the schema entered by the user.
 *
 * The schema is sent to the backend as a **JSON object**. If the text is not
 * valid JSON or is not an object, show a field error and **do not call the
 * API** (SP-02).
 */
function parseSchema(text: string): Record<string, unknown> | null {
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    return null
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    return null
  }
  return value as Record<string, unknown>
}

/** Load template details into the form. */
async function loadTemplate(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const detail = await getTemplate(templateId.value)
    if (detail === null) {
      error.value =
        'The API returned a template that cannot be displayed. Check the connection and try again.'
      return
    }
    template.value = detail
    instruction.value = detail.instruction
    schemaText.value = JSON.stringify(detail.schema, null, 2)
  } catch (failure) {
    error.value =
      failure instanceof Error
        ? failure.message
        : 'The template could not be loaded. Check the connection and try again.'
  } finally {
    loading.value = false
  }
}

/**
 * Save the template.
 *
 * On create, include the name. On edit, **omit the name** and create a new
 * version, leaving the previous one unchanged (CA-01).
 */
async function save(): Promise<void> {
  error.value = null
  success.value = null
  nameError.value = null
  instructionError.value = null
  schemaError.value = null

  if (isNew.value && name.value.trim() === '') {
    nameError.value = 'A template name is required.'
    return
  }
  if (instruction.value.trim() === '') {
    instructionError.value = 'An extraction instruction is required.'
    return
  }
  const schema = parseSchema(schemaText.value)
  if (schema === null) {
    schemaError.value =
      'The schema is not valid JSON. Correct it and save again.'
    return
  }

  saving.value = true
  try {
    if (isNew.value) {
      const created = await createTemplate({
        name: name.value.trim(),
        instruction: instruction.value,
        schema: schema,
      })
      if (created === null) {
        error.value =
          'The API returned a template that cannot be displayed. Please try again.'
        return
      }
      // The template has been created; the list displays it.
      await router.push({ name: 'templates' })
      return
    }

    const edited = await updateTemplate(templateId.value, {
      instruction: instruction.value,
      schema: schema,
    })
    if (edited === null) {
      error.value =
          'The API returned a template that cannot be displayed. Please try again.'
      return
    }
    success.value = `Version ${edited.version} saved. The previous version remains unchanged.`
    await loadTemplate()
  } catch (failure) {
    if (failure instanceof ApiError && isSchemaError(failure)) {
      // Schema errors belong on their field (section 12).
      schemaError.value = failure.detail
      return
    }
    error.value =
      failure instanceof Error
        ? failure.message
        : 'The template could not be saved. Check the connection and try again.'
  } finally {
    saving.value = false
  }
}

/** Activate an earlier version (7.4). */
async function activate(version: number): Promise<void> {
  saving.value = true
  error.value = null
  success.value = null
  try {
    const activated = await activateTemplateVersion(templateId.value, version)
    if (activated === null) {
      error.value =
        'The API returned a template that cannot be displayed. Please try again.'
      return
    }
    success.value = `Version ${version} activated.`
    await loadTemplate()
  } catch (failure) {
    error.value =
      failure instanceof Error
        ? failure.message
        : 'The version could not be activated. Check the connection and try again.'
  } finally {
    saving.value = false
  }
}

/** Request confirmation before deactivating a version. */
function requestDeactivation(version: number): void {
  versionToDeactivate.value = version
  confirmingDeactivation.value = true
}

/**
 * Deactivate the version.
 *
 * The template will have no active version; new analyses return 422 until
 * one is activated (SP-12). Existing analyses remain available (CA-07).
 */
async function confirmDeactivation(): Promise<void> {
  const version = versionToDeactivate.value
  if (version === null) {
    return
  }
  saving.value = true
  error.value = null
  success.value = null
  try {
    const deactivated = await deactivateTemplateVersion(templateId.value, version)
    confirmingDeactivation.value = false
    versionToDeactivate.value = null
    if (deactivated === null) {
      error.value =
        'The API returned a template that cannot be displayed. Please try again.'
      return
    }
    success.value = `Version ${version} deactivated. The template has no active version until one is activated.`
    await loadTemplate()
  } catch (failure) {
    confirmingDeactivation.value = false
    error.value =
      failure instanceof Error
        ? failure.message
        : 'The version could not be deactivated. Check the connection and try again.'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          {{ isNew ? 'New template' : 'Edit template' }}
        </h1>
        <p class="mt-1 text-sm text-text-3">
          <template v-if="isNew">
            The fields requested from the model and the extraction instruction.
          </template>
          <template v-else-if="template !== null">
            {{ template.name }} · {{ versionText }}
          </template>
        </p>
      </div>

      <!-- The only primary action on this screen. -->
      <Button
        id="save-template"
        variant="primary"
        :disabled="saving || loading || (!isNew && template === null)"
        @click="save"
      >
        Save
      </Button>
    </header>

    <InlineNotice
      v-if="error !== null"
      class="mt-6"
      :message="error"
    />

    <InlineNotice
      v-if="success !== null"
      class="mt-6"
      :message="success"
      tone="success"
    />

    <Loading
      v-if="loading"
      class="mt-6"
    />

    <template v-else-if="isNew || template !== null">
      <Panel
        class="mt-6"
        title="Template definition"
      >
        <!--
          The name is entered only when creating a template. When editing, it
          identifies the template and cannot be changed (S2).
        -->
        <TextField
          v-if="isNew"
          id="name"
          v-model="name"
          label="Name"
          :error="nameError"
          :disabled="saving"
          help="Identifies the template within the organization."
        />

        <div
          v-else-if="template !== null"
          class="flex flex-col gap-1"
        >
          <span class="text-sm font-semibold text-text-2">
            Name
          </span>
          <p class="text-base text-text">
            {{ template.name }}
          </p>
          <p class="text-xs text-text-3">
            The name identifies the template and cannot be changed.
          </p>
        </div>

        <TextField
          id="instruction"
          v-model="instruction"
          class="mt-4"
          label="Instruction"
          :error="instructionError"
          :disabled="saving"
          help="Sent as is in the prompt. It is not concatenated with the document."
        />

        <TextAreaField
          id="schema"
          v-model="schemaText"
          class="mt-4"
          label="Schema (JSON)"
          :error="schemaError"
          :disabled="saving"
          help="JSON Schema with the subset the engine supports: type, properties, required, items, enum and additionalProperties."
          placeholder="Write the schema in JSON"
        />
      </Panel>

      <Panel
        v-if="!isNew && template !== null"
        class="mt-4"
        title="Version history"
      >
        <table class="w-full border-collapse text-sm">
          <caption class="sr-only">
            Template versions, their status, and how many analyses used each one
          </caption>
          <thead>
            <tr>
              <th
                scope="col"
                class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
              >
                <span class="text-xs uppercase tracking-wide text-text-3">
                  Version
                </span>
              </th>
              <th
                scope="col"
                class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
              >
                <span class="text-xs uppercase tracking-wide text-text-3">
                  Status
                </span>
              </th>
              <th
                scope="col"
                class="border-b border-border bg-surface-2 px-2 py-1.5 text-right"
              >
                <span class="text-xs uppercase tracking-wide text-text-3">
                  Analyses
                </span>
              </th>
              <th
                scope="col"
                class="border-b border-border bg-surface-2 px-2 py-1.5 text-right"
              >
                <span class="text-xs uppercase tracking-wide text-text-3">
                  Actions
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="version in template.versions"
              :key="version.version"
              class="border-b border-border"
            >
              <th
                scope="row"
                class="px-2 py-1.5 text-left font-mono font-normal text-text"
              >
                Version {{ version.version }}
              </th>

              <td class="px-2 py-1.5">
                <StatusBadge
                  :text="version.active ? 'Active' : 'Inactive'"
                  :tone="version.active ? 'success' : 'neutral'"
                />
              </td>

              <td class="px-2 py-1.5 text-right tabular-nums text-text-2">
                {{ version.analyses }} analyses
              </td>

              <td class="px-2 py-1.5 text-right">
                <Button
                  v-if="!version.active"
                  :id="`activate-version-${version.version}`"
                  variant="ghost"
                  :disabled="saving"
                  @click="activate(version.version)"
                >
                  Activate
                </Button>
                <Button
                  v-else
                  :id="`deactivate-version-${version.version}`"
                  variant="ghost"
                  :disabled="saving"
                  @click="requestDeactivation(version.version)"
                >
                  Deactivate
                </Button>
              </td>
            </tr>
          </tbody>
        </table>
      </Panel>
    </template>

    <Dialog
      :open="confirmingDeactivation"
      title="Deactivate the version"
      @close="confirmingDeactivation = false"
    >
      <p class="text-sm text-text-2">
        The template will have no active version. New analyses will fail with
        422 until a version is activated. Analyses that already used the template
        will remain available.
      </p>

      <template #actions>
        <Button
          variant="secondary"
          @click="confirmingDeactivation = false"
        >
          Cancel
        </Button>
        <Button
          id="confirm-deactivate"
          variant="danger"
          :disabled="saving"
          @click="confirmDeactivation"
        >
          Deactivate
        </Button>
      </template>
    </Dialog>
  </div>
</template>
