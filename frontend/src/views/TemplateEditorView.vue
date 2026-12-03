<script setup lang="ts">
/**
 * Extraction template editor (HU-11).
 *
 * The `/templates/:id` view is protected by `templates.edit`, which is
 * assigned to administrators. The backend use case checks the permission
 * (`AGENTS.md`, rule 2.2).
 *
 * The same view creates and edits. The creation path is `/templates/nueva`:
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
const CONSTRUCCIONES_NO_SOPORTADAS = [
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
const idTemplate = computed(() => {
  const valor = route.params['id']
  if (typeof valor === 'string') return valor
  if (Array.isArray(valor) && typeof valor[0] === 'string') return valor[0]
  return ''
})

/** Whether this is the template creation route. */
const esNueva = computed(() => idTemplate.value === NEW_TEMPLATE_ID)

/** Details of the template being edited. */
const plantilla = ref<TemplateDetails | null>(null)

/** Form values. */
const nombre = ref('')
const instruccion = ref('')
/** Schema text entered by the user. */
const esquemaTexto = ref('')

/** Field-level errors. */
const errorNombre = ref<string | null>(null)
const errorInstruccion = ref<string | null>(null)
const errorEsquema = ref<string | null>(null)

/** API error message, if the operation failed. Kept in the view. */
const error = ref<string | null>(null)
/** Success message from the last operation. */
const success = ref<string | null>(null)

/** Whether the view is loading template details. */
const cargando = ref(false)
/** Whether a save operation is in progress. */
const guardando = ref(false)

/** Whether the deactivation dialog is open. */
const confirmandoDesactivar = ref(false)
/** Version selected for deactivation. */
const versionADesactivar = ref<number | null>(null)

onMounted(() => {
  if (!esNueva.value) {
    void cargarTemplate()
  }
})

/** Label for the active version. */
const textoDeLaVersion = computed(() => {
  const version = plantilla.value?.version_activa ?? null
  return version === null ? 'No active version' : `Version ${version}`
})

/**
 * Whether the error belongs to the schema.
 *
 * The backend rejects a schema that uses an unsupported construct and names
 * it in the message (SP-03). Other errors appear in the view-level notice.
 */
function esErrorDeEsquema(fallo: ApiError): boolean {
  const texto = `${fallo.code} ${fallo.detail}`.toLowerCase()
  if (texto.includes('esquema')) {
    return true
  }
  return CONSTRUCCIONES_NO_SOPORTADAS.some((construct) =>
    construct === 'not'
      ? /\bnot\s*:/.test(texto)
      : texto.includes(construct.toLowerCase()),
  )
}

/**
 * Parse the schema entered by the user.
 *
 * The schema is sent to the backend as a **JSON object**. If the text is not
 * valid JSON or is not an object, show a field error and **do not call the
 * API** (SP-02).
 */
function leerEsquema(texto: string): Record<string, unknown> | null {
  let valor: unknown
  try {
    valor = JSON.parse(texto)
  } catch {
    return null
  }
  if (typeof valor !== 'object' || valor === null || Array.isArray(valor)) {
    return null
  }
  return valor as Record<string, unknown>
}

/** Load template details into the form. */
async function cargarTemplate(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    const detail = await getTemplate(idTemplate.value)
    if (detail === null) {
      error.value =
        'The API returned a template that cannot be displayed. Check the connection and try again.'
      return
    }
    plantilla.value = detail
    instruccion.value = detail.instruccion
    esquemaTexto.value = JSON.stringify(detail.esquema, null, 2)
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'The template could not be loaded. Check the connection and try again.'
  } finally {
    cargando.value = false
  }
}

/**
 * Save the template.
 *
 * On create, include the name. On edit, **omit the name** and create a new
 * version, leaving the previous one unchanged (CA-01).
 */
async function guardar(): Promise<void> {
  error.value = null
  success.value = null
  errorNombre.value = null
  errorInstruccion.value = null
  errorEsquema.value = null

  if (esNueva.value && nombre.value.trim() === '') {
    errorNombre.value = 'A template name is required.'
    return
  }
  if (instruccion.value.trim() === '') {
    errorInstruccion.value = 'An extraction instruction is required.'
    return
  }
  const esquema = leerEsquema(esquemaTexto.value)
  if (esquema === null) {
    errorEsquema.value =
      'The schema is not valid JSON. Correct it and save again.'
    return
  }

  guardando.value = true
  try {
    if (esNueva.value) {
      const creada = await createTemplate({
        nombre: nombre.value.trim(),
        instruccion: instruccion.value,
        esquema: esquema,
      })
      if (creada === null) {
        error.value =
          'The API returned a template that cannot be displayed. Please try again.'
        return
      }
      // The template has been created; the list displays it.
      await router.push({ name: 'templates' })
      return
    }

    const editada = await updateTemplate(idTemplate.value, {
      instruccion: instruccion.value,
      esquema: esquema,
    })
    if (editada === null) {
      error.value =
          'The API returned a template that cannot be displayed. Please try again.'
      return
    }
    success.value = `Version ${editada.version} saved. The previous version remains unchanged.`
    await cargarTemplate()
  } catch (fallo) {
    if (fallo instanceof ApiError && esErrorDeEsquema(fallo)) {
      // Schema errors belong on their field (section 12).
      errorEsquema.value = fallo.detail
      return
    }
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'The template could not be saved. Check the connection and try again.'
  } finally {
    guardando.value = false
  }
}

/** Activate an earlier version (7.4). */
async function activar(version: number): Promise<void> {
  guardando.value = true
  error.value = null
  success.value = null
  try {
    const activada = await activateTemplateVersion(idTemplate.value, version)
    if (activada === null) {
      error.value =
        'The API returned a template that cannot be displayed. Please try again.'
      return
    }
    success.value = `Version ${version} activated.`
    await cargarTemplate()
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'The version could not be activated. Check the connection and try again.'
  } finally {
    guardando.value = false
  }
}

/** Request confirmation before deactivating a version. */
function pedirDesactivacion(version: number): void {
  versionADesactivar.value = version
  confirmandoDesactivar.value = true
}

/**
 * Deactivate the version.
 *
 * The template will have no active version; new analyses return 422 until
 * one is activated (SP-12). Existing analyses remain available (CA-07).
 */
async function confirmarDesactivacion(): Promise<void> {
  const version = versionADesactivar.value
  if (version === null) {
    return
  }
  guardando.value = true
  error.value = null
  success.value = null
  try {
    const desactivada = await deactivateTemplateVersion(idTemplate.value, version)
    confirmandoDesactivar.value = false
    versionADesactivar.value = null
    if (desactivada === null) {
      error.value =
        'The API returned a template that cannot be displayed. Please try again.'
      return
    }
    success.value = `Version ${version} deactivated. The template has no active version until one is activated.`
    await cargarTemplate()
  } catch (fallo) {
    confirmandoDesactivar.value = false
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'The version could not be deactivated. Check the connection and try again.'
  } finally {
    guardando.value = false
  }
}
</script>

<template>
  <div>
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          {{ esNueva ? 'New template' : 'Edit template' }}
        </h1>
        <p class="mt-1 text-sm text-text-3">
          <template v-if="esNueva">
            The fields requested from the model and the extraction instruction.
          </template>
          <template v-else-if="plantilla !== null">
            {{ plantilla.nombre }} · {{ textoDeLaVersion }}
          </template>
        </p>
      </div>

      <!-- The only primary action on this screen. -->
      <Button
        id="guardar-plantilla"
        variante="primary"
        :disabled="guardando || cargando || (!esNueva && plantilla === null)"
        @click="guardar"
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
      v-if="cargando"
      class="mt-6"
    />

    <template v-else-if="esNueva || plantilla !== null">
      <Panel
        class="mt-6"
        title="Template definition"
      >
        <!--
          The name is entered only when creating a template. When editing, it
          identifies the template and cannot be changed (S2).
        -->
        <TextField
          v-if="esNueva"
          id="nombre"
          v-model="nombre"
          label="Name"
          :error="errorNombre"
          :disabled="guardando"
          help="Identifies the template within the organization."
        />

        <div
          v-else-if="plantilla !== null"
          class="flex flex-col gap-1"
        >
          <span class="text-sm font-semibold text-text-2">
            Name
          </span>
          <p class="text-base text-text">
            {{ plantilla.nombre }}
          </p>
          <p class="text-xs text-text-3">
            The name identifies the template and cannot be changed.
          </p>
        </div>

        <TextField
          id="instruccion"
          v-model="instruccion"
          class="mt-4"
          label="Instruction"
          :error="errorInstruccion"
          :disabled="guardando"
          help="Sent as is in the prompt. It is not concatenated with the document."
        />

        <TextAreaField
          id="esquema"
          v-model="esquemaTexto"
          class="mt-4"
          label="Schema (JSON)"
          :error="errorEsquema"
          :disabled="guardando"
          help="JSON Schema with the subset the engine supports: type, properties, required, items, enum and additionalProperties."
          placeholder="Write the schema in JSON"
        />
      </Panel>

      <Panel
        v-if="!esNueva && plantilla !== null"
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
              v-for="version in plantilla.versiones"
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
                  :text="version.activa ? 'Active' : 'Inactive'"
                  :tone="version.activa ? 'success' : 'neutro'"
                />
              </td>

              <td class="px-2 py-1.5 text-right tabular-nums text-text-2">
                {{ version.analisis }} analyses
              </td>

              <td class="px-2 py-1.5 text-right">
                <Button
                  v-if="!version.activa"
                  :id="`activar-version-${version.version}`"
                  variante="fantasma"
                  :disabled="guardando"
                  @click="activar(version.version)"
                >
                  Activate
                </Button>
                <Button
                  v-else
                  :id="`desactivar-version-${version.version}`"
                  variante="fantasma"
                  :disabled="guardando"
                  @click="pedirDesactivacion(version.version)"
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
      :open="confirmandoDesactivar"
      title="Deactivate the version"
      @close="confirmandoDesactivar = false"
    >
      <p class="text-sm text-text-2">
        The template will have no active version. New analyses will fail with
        422 until a version is activated. Analyses that already used the template
        will remain available.
      </p>

      <template #acciones>
        <Button
          variante="secundario"
          @click="confirmandoDesactivar = false"
        >
          Cancel
        </Button>
        <Button
          id="confirmar-desactivar"
          variante="peligro"
          :disabled="guardando"
          @click="confirmarDesactivacion"
        >
          Deactivate
        </Button>
      </template>
    </Dialog>
  </div>
</template>
