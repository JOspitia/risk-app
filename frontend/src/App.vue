<script setup lang="ts">
/**
 * Root component.
 *
 * Shows the `AppShell` frame for authenticated routes. Public routes, such as
 * sign-in and password change, render without the shell.
 */
import { computed, onMounted, onUnmounted, watch } from 'vue'
import { useRoute } from 'vue-router'

import AppShell from '@/components/AppShell.vue'
import { useCapabilitiesStore } from '@/stores/capabilities'
import { syncPendingResults } from '@/services/analysisOutbox'
import { useSessionStore } from '@/stores/session'

const route = useRoute()
const session = useSessionStore()
const capabilities = useCapabilitiesStore()

onMounted(() => {
  void capabilities.detect()
  window.addEventListener('online', sincronizarResultadosPendientes)
  if (!import.meta.env.DEV && 'serviceWorker' in navigator) {
    void navigator.serviceWorker
      .register(`${import.meta.env.BASE_URL}service-worker.js`)
      .catch(() => undefined)
  }
})

onUnmounted(() => window.removeEventListener('online', sincronizarResultadosPendientes))

function sincronizarResultadosPendientes(): void {
  const userId = session.session?.user.id
  if (userId !== undefined) void syncPendingResults(userId)
}

watch(() => session.session?.user.id, sincronizarResultadosPendientes)

const mostrarShell = computed(() => {
  return (
    session.authenticated &&
    route.meta.public !== true &&
    route.name !== 'change-password'
  )
})
</script>

<template>
  <AppShell v-if="mostrarShell">
    <RouterView />
  </AppShell>
  <RouterView v-else />
</template>
