<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import Boton from '@/components/Boton.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import { useSesionStore } from '@/stores/sesion'

const sesion = useSesionStore()
const router = useRouter()

const nueva = ref('')
const repeticion = ref('')
const mensaje = ref<string | null>(null)
const aviso = ref<string | null>(null)

async function enviar(): Promise<void> {
  mensaje.value = null
  aviso.value = null

  if (nueva.value.length === 0) {
    mensaje.value = 'Enter the new password'
    return
  }
  if (nueva.value !== repeticion.value) {
    mensaje.value = 'The passwords do not match'
    return
  }

  const resultado = await sesion.cambiarContrasena(nueva.value)
  if (!resultado.ok) {
    mensaje.value = resultado.mensaje
    return
  }
  if (resultado.aviso !== null) {
    aviso.value = resultado.aviso
  }
  await router.push('/')
}
</script>

<template>
  <main class="flex min-h-screen items-start justify-center px-6 py-16">
    <div class="w-full max-w-sm">
      <h1 class="text-xl font-semibold text-texto">
        Change the password
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        The credential is temporary. Choose a new password to continue.
      </p>

      <form
        class="mt-6 flex flex-col gap-4"
        @submit.prevent="enviar"
      >
        <CampoTexto
          id="nueva"
          v-model="nueva"
          etiqueta="New password"
          tipo="password"
          autocomplete="new-password"
          :requerido="true"
        />

        <CampoTexto
          id="repeticion"
          v-model="repeticion"
          etiqueta="Repeat the password"
          tipo="password"
          autocomplete="new-password"
          :requerido="true"
        />

        <p
          v-if="mensaje"
          class="border-l-3 border-error bg-error-tenue px-3 py-2 text-sm text-error-texto"
          role="alert"
        >
          {{ mensaje }}
        </p>

        <p
          v-if="aviso"
          class="border-l-3 border-alerta bg-alerta-tenue px-3 py-2 text-sm text-alerta-texto"
          role="status"
        >
          {{ aviso }}
        </p>

        <Boton
          id="guardar"
          type="submit"
          variante="primario"
          :deshabilitado="sesion.cargando"
          class="w-full"
        >
          {{ sesion.cargando ? 'Guardando...' : 'Save the password' }}
        </Boton>
      </form>
    </div>
  </main>
</template>
