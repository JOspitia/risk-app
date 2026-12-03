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
 * The fields requested from the model are entered in a **guided form**: one row
 * per field, with a name, a type, a description, and whether it is required.
 * The form generates the JSON Schema the API expects; the payload does not
 * change (`{name, instruction, schema}`).
 *
 * An **advanced mode** shows that JSON. While it is open, the raw text is the
 * source of truth: leaving it keeps whatever was written, and returning to the
 * guided form parses it back into rows. A schema the guided form cannot
 * represent keeps the advanced mode open and reports why on the schema field.
 *
 * **Errors appear on the field that caused them**: invalid JSON is not
 * submitted, and a backend 422 naming an unsupported construct appears on the
 * schema field (section 12 of `docs/FRONTEND-ARCHITECTURE.md`).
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
import EmptyState from '@/components/EmptyState.vue'
import TextAreaField from '@/components/TextAreaField.vue'
import TextField from '@/components/TextField.vue'
import SelectField from '@/components/SelectField.vue'
import Loading from '@/components/Loading.vue'
import Dialog from '@/components/Dialog.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import { humanizeKey } from '@/shared/labels'
import {
  MAX_TEMPLATE_FIELDS,
  MAX_TEMPLATE_INSTRUCTION_LENGTH,
  MAX_TEMPLATE_NAME_LENGTH,
  TEMPLATE_FIELD_TYPE_OPTIONS,
  createTemplateField,
  fieldsToSchemaText,
  schemaTextToFields,
  validateTemplateFields,
  type TemplateField,
} from '@/shared/templateFields'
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

/** How the fields are entered. */
type EditorMode = 'guided' | 'advanced'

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
/** Schema text. It is what gets sent; the guided form regenerates it on edit. */
const schemaText = ref('')
/** Rows of the guided form. */
const fields = ref<TemplateField[]>([])
/** Whether the guided form or the raw JSON is shown. */
const mode = ref<EditorMode>('guided')

/** Field-level errors. */
const nameError = ref<string | null>(null)
const instructionError = ref<string | null>(null)
const schemaError = ref<string | null>(null)
/** Error for the list of fields, shown under the rows. */
const fieldsError = ref<string | null>(null)
/** Whether the per-row errors are shown. They appear on the first save attempt. */
const showFieldErrors = ref(false)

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
    return
  }
  // A new template starts with no fields; the schema text is the one the
  // guided form generates from that empty list.
  schemaText.value = fieldsToSchemaText(fields.value)
})

/** Label for the active version. */
const versionText = computed(() => {
  const version = template.value?.active_version ?? null
  return version === null ? 'No active version' : `Version ${version}`
})

/** Errors of the field names, by row. */
const keyErrors = computed(() => validateTemplateFields(fields.value).keyErrors)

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

/** Regenerate the schema text from the rows of the guided form. */
function regenerateSchema(): void {
  schemaText.value = fieldsToSchemaText(fields.value)
}

/** Replace the rows of the guided form and clear their errors. */
function setFields(next: TemplateField[]): void {
  fields.value = next
  fieldsError.value = null
  showFieldErrors.value = false
}

/** Show the raw JSON. The text is kept as it is. */
function openAdvanced(): void {
  schemaError.value = null
  mode.value = 'advanced'
}

/**
 * Return to the guided form, parsing the JSON that is on screen.
 *
 * A schema the guided form cannot represent keeps the advanced mode open and
 * says why on the schema field.
 */
function openGuided(): void {
  const parsed = schemaTextToFields(schemaText.value)
  if (!parsed.ok) {
    schemaError.value = parsed.error
    return
  }
  setFields(parsed.fields)
  schemaError.value = null
  mode.value = 'guided'
}

/** Apply a change to one row and regenerate the schema. */
function patchField(index: number, patch: Partial<TemplateField>): void {
  const field = fields.value[index]
  if (field === undefined) {
    return
  }
  Object.assign(field, patch)
  regenerateSchema()
}

/** Change the machine key of a row. */
function updateKey(index: number, value: string): void {
  patchField(index, { key: value })
}

/** Change the type of a row. */
function updateType(index: number, value: string): void {
  const type = TEMPLATE_FIELD_TYPE_OPTIONS.find((option) => option.value === value)?.value
  if (type === undefined) {
    return
  }
  patchField(index, { type: type })
}

/** Change the description of a row. */
function updateDescription(index: number, value: string): void {
  patchField(index, { description: value })
}

/** Change whether a row is required. */
function updateRequired(index: number, event: Event): void {
  const target = event.target
  if (!(target instanceof HTMLInputElement)) {
    return
  }
  patchField(index, { required: target.checked })
}

/** Add a row, up to the limit the backend applies. */
function addField(): void {
  if (fields.value.length >= MAX_TEMPLATE_FIELDS) {
    fieldsError.value = `A template can define at most ${MAX_TEMPLATE_FIELDS} fields. Remove a field to add another.`
    return
  }
  fieldsError.value = null
  fields.value.push(createTemplateField())
  regenerateSchema()
}

/** Remove a row. */
function removeField(index: number): void {
  fields.value.splice(index, 1)
  fieldsError.value = null
  regenerateSchema()
}

/** The error of the name of one row, once the errors are shown. */
function keyError(index: number): string | null {
  if (!showFieldErrors.value) {
    return null
  }
  return keyErrors.value[index] ?? null
}

/** The help of the name of one row: the label the reader will see. */
function keyHelp(key: string): string {
  const trimmed = key.trim()
  if (trimmed === '') {
    return 'Use lowercase words separated by underscores.'
  }
  return `Shown to the reader as: ${humanizeKey(trimmed)}`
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
    // A schema the guided form cannot represent opens in advanced mode: rows
    // that could not hold it would rewrite it.
    const parsed = schemaTextToFields(schemaText.value)
    if (parsed.ok) {
      setFields(parsed.fields)
      mode.value = 'guided'
      schemaError.value = null
    } else {
      mode.value = 'advanced'
    }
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
  fieldsError.value = null

  if (isNew.value) {
    if (name.value.trim() === '') {
      nameError.value = 'A template name is required.'
      return
    }
    if (name.value.trim().length > MAX_TEMPLATE_NAME_LENGTH) {
      nameError.value = `A template name cannot exceed ${MAX_TEMPLATE_NAME_LENGTH} characters.`
      return
    }
  }
  if (instruction.value.trim() === '') {
    instructionError.value = 'An extraction instruction is required.'
    return
  }
  if (instruction.value.length > MAX_TEMPLATE_INSTRUCTION_LENGTH) {
    instructionError.value = `The instruction cannot exceed ${MAX_TEMPLATE_INSTRUCTION_LENGTH} characters.`
    return
  }

  if (mode.value === 'guided') {
    showFieldErrors.value = true
    const validation = validateTemplateFields(fields.value)
    if (validation.error !== null) {
      fieldsError.value = validation.error
      return
    }
    if (Object.keys(validation.keyErrors).length > 0) {
      return
    }
    // The text on screen is the one the rows describe.
    regenerateSchema()
  }

  const schema = parseSchema(schemaText.value)
  if (schema === null) {
    if (mode.value === 'guided') {
      fieldsError.value =
        'The generated schema is not valid JSON. Switch to advanced mode to correct it.'
    } else {
      schemaError.value = 'The schema is not valid JSON. Correct it and save again.'
    }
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
      if (mode.value === 'guided') {
        fieldsError.value = failure.detail
      } else {
        schemaError.value = failure.detail
      }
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
          The guided form is the default. The advanced mode shows the JSON it
          generates, and is the source of truth while it is open.
        -->
        <template #actions>
          <div class="flex items-center gap-2">
            <Button
              id="mode-guided"
              :variant="mode === 'guided' ? 'secondary' : 'ghost'"
              :disabled="saving"
              :aria-pressed="mode === 'guided'"
              @click="openGuided"
            >
              Guided form
            </Button>
            <Button
              id="mode-advanced"
              :variant="mode === 'advanced' ? 'secondary' : 'ghost'"
              :disabled="saving"
              :aria-pressed="mode === 'advanced'"
              @click="openAdvanced"
            >
              Advanced (JSON)
            </Button>
          </div>
        </template>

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

        <div
          v-if="mode === 'guided'"
          class="mt-4"
        >
          <h3 class="text-base font-semibold text-text-2">
            Fields requested from the model
          </h3>
          <p class="mt-1 text-xs text-text-3">
            Each field is extracted from the document. A field that is not required can be left empty.
          </p>

          <EmptyState
            v-if="fields.length === 0"
            class="mt-2"
            title="No fields yet"
            text="Add the fields the model has to extract. A template without fields extracts nothing."
          >
            <Button
              id="add-first-field"
              variant="secondary"
              :disabled="saving"
              @click="addField"
            >
              Add the first field
            </Button>
          </EmptyState>

          <ul
            v-else
            class="mt-2 flex flex-col gap-3"
          >
            <li
              v-for="(field, index) in fields"
              :key="index"
              class="border border-border p-3"
            >
              <div class="grid gap-3 sm:grid-cols-2">
                <TextField
                  :id="`field-key-${index}`"
                  :model-value="field.key"
                  label="Field name"
                  :error="keyError(index)"
                  :disabled="saving"
                  :help="keyHelp(field.key)"
                  @update:model-value="updateKey(index, $event)"
                />

                <SelectField
                  :id="`field-type-${index}`"
                  :model-value="field.type"
                  label="Type"
                  :options="TEMPLATE_FIELD_TYPE_OPTIONS"
                  :disabled="saving"
                  @update:model-value="updateType(index, $event)"
                />
              </div>

              <TextField
                :id="`field-description-${index}`"
                class="mt-3"
                :model-value="field.description"
                label="Description"
                :disabled="saving"
                help="What the model has to extract for this field."
                @update:model-value="updateDescription(index, $event)"
              />

              <div class="mt-3 flex items-center justify-between gap-4">
                <label
                  class="flex items-center gap-2 text-sm text-text-2"
                  :for="`field-required-${index}`"
                >
                  <input
                    :id="`field-required-${index}`"
                    type="checkbox"
                    class="h-4 w-4 border border-control-border accent-primary"
                    :checked="field.required"
                    :disabled="saving"
                    @change="updateRequired(index, $event)"
                  >
                  Required
                </label>

                <Button
                  :id="`remove-field-${index}`"
                  variant="ghost"
                  :disabled="saving"
                  @click="removeField(index)"
                >
                  Remove
                </Button>
              </div>
            </li>
          </ul>

          <p
            v-if="fieldsError !== null"
            id="fields-error"
            class="mt-2 text-xs text-error-text"
            role="alert"
          >
            {{ fieldsError }}
          </p>

          <Button
            v-if="fields.length > 0"
            id="add-field"
            class="mt-3"
            variant="secondary"
            :disabled="saving"
            @click="addField"
          >
            Add field
          </Button>
        </div>

        <TextAreaField
          v-else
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
