<script setup lang="ts">
/**
 * Componente raiz.
 *
 * Muestra el marco de la aplicacion (`AppShell`) para las rutas autenticadas.
 * Las rutas publicas (como login) y de cambio de credencial se muestran sin shell
 * (seccion 9 de `docs/ARQUITECTURA-FRONTEND.md`).
 */
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'

import AppShell from '@/components/AppShell.vue'
import { useCapacidadStore } from '@/stores/capacidad'
import { useSesionStore } from '@/stores/sesion'

const route = useRoute()
const sesion = useSesionStore()
const capacidad = useCapacidadStore()

onMounted(() => {
  void capacidad.detectar()
})

const mostrarShell = computed(() => {
  return (
    sesion.autenticado &&
    route.meta.publico !== true &&
    route.name !== 'cambiar-contrasena'
  )
})
</script>

<template>
  <AppShell v-if="mostrarShell">
    <RouterView />
  </AppShell>
  <RouterView v-else />
</template>
