<script setup lang="ts">
/**
 * Listado de documentos. Llega con la HU de consulta de resultados.
 *
 * Es una pantalla **pendiente**: la implementa la HU correspondiente. Por
 * ahora deja la estructura y la tipografia del sistema de diseno, para que
 * no se vea rota mientras tanto (seccion 11 del mapa de pantallas).
 *
 * Lo que si es de HU-06 es la **entrada a la carga**: el boton lleva a
 * `/documentos/nuevo`, que es la pantalla de HU-06. Solo se muestra con el
 * permiso `documentos.analizar`, que es lo que exige esa ruta: un boton
 * que no abre no puede ofrecerse.
 */
import { computed, onMounted } from 'vue'

import EstadoVacio from '@/components/EstadoVacio.vue'
import { usePermisosStore } from '@/stores/permisos'

const permisos = usePermisosStore()

onMounted(() => {
  // Los permisos son de la sesion y se consultan una vez. Sin esto, quien
  // entra directo a esta pantalla tendria la lista vacia y el boton no se
  // mostraria nunca.
  void permisos.cargar()
})

const puedeAnalizar = computed(() => permisos.tiene('documentos.analizar'))

/**
 * El texto no promete lo que la persona no puede hacer: sin el permiso de
 * analizar, la carga no existe para ella.
 */
const textoEstadoVacio = computed(() =>
  puedeAnalizar.value
    ? 'Puede cargar un PDF: se valida en el navegador y se archiva en el almacenamiento privado de la organizacion. El documento queda registrado desde el momento de la carga.'
    : 'Cargar un documento en esta organizacion requiere el permiso documentos.analizar.',
)
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Documentos
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Los documentos analizados de la organizacion.
        </p>
      </div>
      <RouterLink
        v-if="puedeAnalizar"
        to="/documentos/nuevo"
        class="inline-flex h-8 items-center border border-transparent bg-primario px-3 text-sm font-medium text-white hover:bg-primario-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primario"
      >
        Cargar documento
      </RouterLink>
    </header>

    <EstadoVacio
      titulo="El listado de documentos todavia no esta disponible"
      :texto="textoEstadoVacio"
    />
  </div>
</template>
