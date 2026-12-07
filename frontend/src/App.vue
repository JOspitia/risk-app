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
import WebGpuNotice from '@/components/WebGpuNotice.vue'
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

/**
 * The routes that state the WebGPU requirement themselves.
 *
 * The analysis screen explains the requirement in the context of the
 * analysis, so the global notice does not repeat it there.
 */
const rutasDeAnalisis = ['document-analysis', 'document-reanalysis']

/** The global capability surface: the requirement is stated on every screen. */
const mostrarAvisoGlobal = computed(() => !rutasDeAnalisis.includes(String(route.name)))
</script>

<template>
  <AppShell v-if="mostrarShell">
    <div>
      <WebGpuNotice
        v-if="mostrarAvisoGlobal"
        class="mb-4"
      />
      <RouterView />
    </div>
  </AppShell>
  <RouterView v-else />
</template>
