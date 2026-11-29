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
import { usePermisosStore } from '@/stores/permisos'
import { useSesionStore } from '@/stores/sesion'

const sesion = useSesionStore()
const permisos = usePermisosStore()
const router = useRouter()

onMounted(() => {
  void permisos.cargar()
})

const puedeVerMotor = computed(() => permisos.tiene('configuracion.ver'))
const puedeVerMatriz = computed(() => permisos.tiene('organizacion.gestionar'))
const puedeVerUsuarios = computed(() => permisos.tiene('usuarios.gestionar'))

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
        Analisis privado de documentos.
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
            Rol: <span class="font-mono text-texto-2">{{ sesion.perfil.rol }}</span>
          </p>
        </div>
        <span class="border border-borde bg-superficie-2 px-2.5 py-1 font-mono text-xs text-texto-3">
          Sesión activa
        </span>
      </div>
    </section>

    <!-- Módulos implementados disponibles -->
    <Panel titulo="Módulos del sistema">
      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <!-- Documentos -->
        <RouterLink
          to="/documentos"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">
              Documentos
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              Listado y gestión de documentos PDF analizados.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Abrir documentos &rarr;
          </span>
        </RouterLink>

        <!-- Configuración del motor -->
        <RouterLink
          v-if="puedeVerMotor"
          to="/motor"
          class="flex flex-col justify-between border border-borde bg-superficie-2 p-4 transition-colors hover:border-borde-control hover:bg-superficie-3"
        >
          <div>
            <h3 class="text-base font-semibold text-texto">
              Configuración del motor
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              Parámetros del motor LLM, ventana de contexto y bloque derivado.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Configurar motor &rarr;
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
              Matriz de permisos
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              Administración de la matriz de roles y permisos del equipo.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Ver organización &rarr;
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
              Usuarios
            </h3>
            <p class="mt-1 text-sm text-texto-3">
              Alta y gestión de cuentas de usuario de la organización.
            </p>
          </div>
          <span class="mt-4 text-xs font-medium text-enlace">
            Administrar usuarios &rarr;
          </span>
        </RouterLink>
      </div>
    </Panel>

    <!-- Permisos efectivos de la sesión -->
    <Panel titulo="Permisos de esta sesion">
      <AvisoEnLinea
        v-if="permisos.error !== null"
        :mensaje="permisos.error"
      />

      <Cargando
        v-else-if="permisos.cargando || !permisos.cargados"
      />

      <EstadoVacio
        v-else-if="permisos.permisos.length === 0"
        titulo="Esta sesion no tiene permisos concedidos"
        texto="Un administrador de la organizacion puede concederlos en la matriz de roles."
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

    <!-- Salir de la sesión -->
    <div>
      <Boton
        id="salir"
        :deshabilitado="sesion.cargando"
        @click="salir"
      >
        Salir
      </Boton>
    </div>
  </div>
</template>
