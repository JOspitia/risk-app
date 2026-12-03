<script setup lang="ts">
/**
 * Extraction template list (HU-11).
 *
 * La pantalla es `/templates` y la protege `templates.ver`: lo tienen los
 * three roles. The backend use case checks the permission; this view decides
 * which buttons are shown (`AGENTS.md`, rule 2.2).
 *
 * Lo que muestra:
 *
 * 1. **Visible templates**: organization and system templates, each with its
 *    version and active status (7.1).
 * 2. **Template organization** (EC-02): system templates have a clear label;
 *    organization templates do not, because they belong to the current user.
 * 3. **Editable templates**: system templates cannot be edited in the UI
 *    (SP-07), and editing requires `templates.edit`.
 *
 * The view implements all three required states: loading, empty, and error
 * (section 12 of `docs/FRONTEND-ARCHITECTURE.md`).
 */
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import {
  NEW_TEMPLATE_ID,
  listTemplates,
  type Template,
} from '@/services/templates'
import { usePermissionsStore } from '@/stores/permissions'

const permissions = usePermissionsStore()

/** Las templates visibles. */
const templates = ref<Template[]>([])
/** Whether the view is loading the list. */
const cargando = ref(true)
/** API error message, if the request failed. Kept in the view. */
const error = ref<string | null>(null)

onMounted(() => {
  // Permissions belong to the session and are loaded once on entry.
  void permissions.load()
  void cargarTemplates()
})

/** Pide el listdo de templates. */
async function cargarTemplates(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    templates.value = await listTemplates()
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'Could not load templates. Check your connection and try again.'
  } finally {
    cargando.value = false
  }
}

/** Crear y editar una plantilla necesita `templates.editar`. */
const puedeEditar = computed(() => permissions.has('templates.edit'))

/**
 * A template is editable when it belongs to the organization.
 *
 * System templates are visible to everyone but can only be changed by a
 * system administrator; they are not editable in the UI (SP-07).
 */
function sePuedeEditar(plantilla: Template): boolean {
  return puedeEditar.value && !plantilla.isSystemTemplate
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Templates
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Fields requested from the model and the extraction instructions.
        </p>
      </div>

      <!--
        The view has one primary action. It is hidden without edit permission:
        the interface must not promise an action the person cannot perform.
        hacer.
      -->
      <RouterLink
        v-if="puedeEditar"
        :to="`/templates/${NEW_TEMPLATE_ID}`"
        class="inline-flex h-8 items-center border border-transparent bg-primary px-3 text-sm font-medium text-white hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
      >
        Create template
      </RouterLink>
    </header>

    <InlineNotice
      v-if="error !== null"
      class="mt-6"
      :message="error"
    />

    <Button
      v-if="error !== null"
      id="reintentar-listdo"
      class="mt-3"
      variante="secundario"
      @click="cargarTemplates"
    >
      Retry
    </Button>

    <Loading
      v-if="cargando"
      class="mt-6"
    />

    <Panel
      v-else-if="error === null"
      class="mt-6"
      title="Available templates"
    >
      <EmptyState
        v-if="templates.length === 0"
        title="No templates yet"
        text="There are no extraction templates in this organization. With edit permission, you can create the first one."
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Available templates, their source, version, and status
        </caption>
        <thead>
          <tr>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Template
              </span>
            </th>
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
                Actions
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="plantilla in templates"
            :key="plantilla.plantilla_id"
            class="border-b border-border"
          >
            <th
              scope="row"
              class="px-2 py-1.5 text-left font-normal"
            >
              <span class="font-semibold text-text-2">
                {{ plantilla.nombre }}
              </span>
              <!--
                System templates have a label (EC-02); organization templates
                do not, because they belong to the current organization.
              -->
              <StatusBadge
                v-if="plantilla.isSystemTemplate"
                class="ml-2"
                text="System"
                tone="neutro"
              />
            </th>

            <td class="px-2 py-1.5 font-mono text-text-2">
              {{ plantilla.version }}
            </td>

            <td class="px-2 py-1.5">
              <StatusBadge
                :text="plantilla.activa ? 'Active' : 'Inactive'"
                :tone="plantilla.activa ? 'success' : 'neutro'"
              />
            </td>

            <td class="px-2 py-1.5 text-right">
              <RouterLink
                v-if="sePuedeEditar(plantilla)"
                :to="`/templates/${plantilla.plantilla_id}`"
                class="text-sm text-enlace hover:text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
              >
                Edit
              </RouterLink>
            </td>
          </tr>
        </tbody>
      </table>
    </Panel>
  </div>
</template>
