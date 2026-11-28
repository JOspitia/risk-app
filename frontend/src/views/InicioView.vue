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
import { usePermisosStore } from '@/stores/permisos'
import { useSesionStore } from '@/stores/sesion'

const sesion = useSesionStore()
const permisos = usePermisosStore()
const router = useRouter()

onMounted(() => {
  void permisos.cargar()
})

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
