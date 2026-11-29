<script setup lang="ts">
/**
 * Pantalla de inicio.
 *
 * Hoy es la pantalla de la sesion: quien esta, con que rol y que puede
 * hacer. Los **permisos efectivos** se muestran aqui porque los puede pedir
 * cualquiera: no hace falta administrar la organizacion para conocer los
 * suyos (`GET /api/v1/permisos` no exige ningun permiso en particular).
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
  // La capacidad del equipo se comprueba **al entrar a la aplicacion**
  // (CA-01): la persona tiene que saber si su equipo puede con el trabajo
  // antes de comprometerse a un archivo.
  void capacidad.detectar()
})

/**
 * La documentacion de WebGPU para Chrome.
 *
 * El aviso de incompatibilidad tiene que llevar a la documentacion del
 * navegador (SP-08): quien ve "falta WebGPU" no sabe lo que es eso.
 */
const DOCUMENTACION_WEBGPU = 'https://developer.chrome.com/docs/web-platform/webgpu'

/**
 * El acceso a la matriz solo se muestra con el permiso.
 *
 * Un elemento sin permiso no se muestra: no se muestra deshabilitado (seccion
 * 9.2 de `docs/ARQUITECTURA-FRONTEND.md`).
 */
const puedeVerLaMatriz = computed(() =>
  permisos.tiene('organizacion.gestionar'),
)

async function salir(): Promise<void> {
  await sesion.cerrarSesion()
  await router.push({ name: 'login' })
}
</script>

<template>
  <main class="p-5">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        Risk-app
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Analisis privado de documentos.
      </p>
    </header>

    <section
      v-if="sesion.perfil"
      class="mt-6"
    >
      <h2 class="text-lg font-semibold text-texto">
        {{ sesion.perfil.display_name ?? sesion.perfil.nombres }}
      </h2>
      <p class="text-sm text-texto-3">
        Rol: {{ sesion.perfil.rol }}
      </p>
    </section>

    <Panel
      class="mt-6"
      titulo="Permisos de esta sesion"
    >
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

    <Panel
      class="mt-6"
      titulo="Este equipo"
    >
      <Cargando v-if="capacidad.detectando" />

      <template v-else-if="!capacidad.compatible">
        <AvisoEnLinea
          tono="error"
          :mensaje="
            capacidad.motivo ??
              'Este navegador no puede ejecutar el analisis en el equipo. Use Chrome o Edge en un computador de escritorio.'
          "
        />
        <p class="mt-2 text-sm text-texto-2">
          El analisis en el equipo queda bloqueado mientras el navegador no
          tenga WebGPU. El resto de la aplicacion sigue funcionando.
          <a
            class="text-enlace hover:underline"
            :href="DOCUMENTACION_WEBGPU"
            target="_blank"
            rel="noreferrer"
          >Documentacion de WebGPU</a>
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
          Disponible
        </dd>

        <dt class="text-sm text-texto-3">
          Memoria de grafica estimada
        </dt>
        <dd class="text-sm text-texto-2">
          {{ capacidad.vramEstimadaMb === null ? 'No la informa el navegador' : `${capacidad.vramEstimadaMb} MB` }}
        </dd>

        <dt class="text-sm text-texto-3">
          Espacio libre
        </dt>
        <dd class="text-sm text-texto-2">
          {{ capacidad.espacio === null ? 'No lo informa el navegador' : `${capacidad.espacio.libreMb} MB` }}
        </dd>
      </dl>
    </Panel>

    <nav
      v-if="puedeVerLaMatriz"
      class="mt-6"
      aria-label="Administracion de la organizacion"
    >
      <RouterLink
        class="text-enlace hover:underline"
        to="/organizacion"
      >
        Ver la matriz de roles y permisos
      </RouterLink>
    </nav>

    <div class="mt-6">
      <Boton
        id="salir"
        :deshabilitado="sesion.cargando"
        @click="salir"
      >
        Salir
      </Boton>
    </div>
  </main>
</template>
