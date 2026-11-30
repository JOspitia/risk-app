<script setup lang="ts">
/**
 * Pantalla de inicio.
 *
 * Muestra la sesion activa (quien esta, con que rol y organizacion),
 * los accesos directos a los modulos autorizados y los permisos efectivos
 * de la sesion (`GET /api/v1/permisos` no exige ningun permiso en particular).
 */
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import Panel from '@/components/Panel.vue'
import { useCapacidadStore } from '@/stores/capacidad'
import { usePermisosStore } from '@/stores/permisos'
import { useSesionStore } from '@/stores/sesion'

const sesion = useSesionStore()
const permisos = usePermisosStore()
const capacidad = useCapacidadStore()
const router = useRouter()

onMounted(() => {
  void permisos.cargar()
  // La capacidad se comprueba al entrar para informar antes de elegir un archivo.
  void capacidad.detectar()
})

const puedeVerMotor = computed(() => permisos.tiene('configuracion.ver'))
const puedeVerMatriz = computed(() => permisos.tiene('organizacion.gestionar'))
const puedeVerUsuarios = computed(() => permisos.tiene('usuarios.gestionar'))
const puedeVerTrabajos = computed(() => permisos.tiene('documentos.ver'))
const DOCUMENTACION_WEBGPU = 'https://developer.chrome.com/docs/web-platform/webgpu'

async function salir(): Promise<void> {
  await sesion.cerrarSesion()
  await router.push({ name: 'login' })
}
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Risk-app
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Private document analysis.
      </p>
    </header>

    <!-- Datos del perfil autenticado -->
    <section
      v-if="sesion.perfil"
      class="border border-borde bg-superficie p-4"
    >
      <div class="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 class="text-lg font-semibold text-texto">
            {{ sesion.perfil.display_name ?? sesion.perfil.nombres }}
          </h2>
          <p class="mt-0.5 text-sm text-texto-3">
            Role: <span class="font-mono text-texto-2">{{ sesion.perfil.rol }}</span>
          </p>
        </div>
        <span class="border border-borde bg-superficie-2 px-2.5 py-1 font-mono text-xs text-texto-3">
          Active session
        </span>
      </div>
    </section>

    <!-- Módulos implementados disponibles -->
    <Panel titulo="System modules">
      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <!-- Documentos -->
        <RouterLink
          to="/documentos"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">
              Documents
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              List and manage analyzed PDF documents.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Open documents -&gt;
          </span>
        </RouterLink>

        <RouterLink
          v-if="puedeVerTrabajos"
          to="/trabajos"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">Analysis jobs</h3>
            <p class="mt-1 text-sm text-texto-3">
              Check the progress and the activities of your analyses.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">View jobs -&gt;</span>
        </RouterLink>

        <!-- Configuración del motor -->
        <RouterLink
          v-if="puedeVerMotor"
          to="/motor"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">
              Model configuration
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              LLM engine parameters, context window and derived block size.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Configure model -&gt;
          </span>
        </RouterLink>

        <!-- Matriz de roles y permisos -->
        <RouterLink
          v-if="puedeVerMatriz"
          to="/organizacion"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">
              Permission matrix
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              Manage the team's role and permission matrix.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            View organization -&gt;
          </span>
        </RouterLink>

        <!-- Gestión de usuarios -->
        <RouterLink
          v-if="puedeVerUsuarios"
          to="/usuarios"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">
              Users
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              Create and manage the organization's user accounts.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Manage users -&gt;
          </span>
        </RouterLink>
      </div>
    </Panel>

    <!-- Permisos efectivos de la sesión -->
    <Panel titulo="Permissions of this session">
      <AvisoEnLinea
        v-if="permisos.error !== null"
        :mensaje="permisos.error"
      />

      <Cargando
        v-else-if="permisos.cargando || !permisos.cargados"
      />

      <EstadoVacio
        v-else-if="permisos.permisos.length === 0"
        titulo="This session has no granted permissions"
        texto="An organization administrator can grant them in the role matrix."
      />

      <ul
        v-else
        class="flex flex-wrap gap-x-4 gap-y-1"
      >
        <li
          v-for="permiso in permisos.permisos"
          :key="permiso"
          class="font-mono text-sm text-texto-2"
        >
          {{ permiso }}
        </li>
      </ul>
    </Panel>

    <Panel titulo="This device">
      <Cargando v-if="capacidad.detectando" />

      <template v-else-if="!capacidad.compatible">
        <AvisoEnLinea
          tono="error"
          :mensaje="
            capacidad.motivo ??
              'This browser cannot run the analysis on this device. Use Chrome or Edge on a desktop computer.'
          "
        />
        <p class="mt-2 text-sm text-texto-2">
          On-device analysis stays blocked while the browser lacks WebGPU. The rest
          of the application keeps working.
          <a
            class="text-enlace hover:underline"
            :href="DOCUMENTACION_WEBGPU"
            target="_blank"
            rel="noreferrer"
          >WebGPU documentation</a>
        </p>
      </template>

      <dl
        v-else
        class="grid gap-x-6 gap-y-1 sm:grid-cols-2"
      >
        <dt class="text-sm text-texto-3">
          WebGPU
        </dt>
        <dd class="text-sm text-texto-2">
          Available
        </dd>

        <dt class="text-sm text-texto-3">
          Estimated graphics memory
        </dt>
        <dd class="text-sm text-texto-2">
          {{ capacidad.vramEstimadaMb === null ? 'Not reported by the browser' : `${capacidad.vramEstimadaMb} MB` }}
        </dd>

        <dt class="text-sm text-texto-3">
          Free space
        </dt>
        <dd class="text-sm text-texto-2">
          {{ capacidad.espacio === null ? 'Not reported by the browser' : `${capacidad.espacio.libreMb} MB` }}
        </dd>
      </dl>
    </Panel>

    <!-- Salir de la sesión -->
    <div>
      <Boton
        id="salir"
        :deshabilitado="sesion.cargando"
        @click="salir"
      >
        Log out
      </Boton>
    </div>
  </div>
</template>
