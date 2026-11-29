<script setup lang="ts">
/**
 * Detalle de un documento: estado, bloques y analisis. Llega con la HU.
 *
 * Es una pantalla **pendiente**: la implementa la HU correspondiente. Por
 * ahora deja la estructura y la tipografia del sistema de diseno, para que
 * no se vea rota mientras tanto (seccion 11 del mapa de pantallas).
 *
 * Lo que si tiene es la entrada al analisis (HU-07): el boton lleva a la
 * pantalla que dispara el pipeline en el navegador.
 */
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Boton from '@/components/Boton.vue'
import { encolarDocumento } from '@/services/colaAnalisis'

const route = useRoute()
const router = useRouter()

/** El documento que se muestra: lo dice la ruta. */
const documentoId = computed(() => {
  const valor = route.params['id']
  if (Array.isArray(valor)) return valor[0] ?? ''
  return valor ?? ''
})

/** Lanza el analisis del documento (HU-07). */
function analizar(): void {
  void router.push({ name: 'documento-analisis', params: { id: documentoId.value } })
}

function encolarAnalisis(): void {
  const cola = encolarDocumento(documentoId.value)
  if (cola[0] === documentoId.value) analizar()
}
</script>

<template>
  <div>
    <header class="flex items-start justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Detalle del documento
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          El estado del analisis y sus resultados.
        </p>
      </div>

      <Boton
        id="analizar-desde-detalle"
        variante="primario"
        @click="analizar"
      >
        Analizar documento
      </Boton>
      <Boton
        id="encolar-analisis"
        variante="secundario"
        @click="encolarAnalisis"
      >
        Encolar análisis
      </Boton>
    </header>
  </div>
</template>
