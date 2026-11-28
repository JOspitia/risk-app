<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Boton from '@/components/Boton.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import InterruptorTema from '@/components/InterruptorTema.vue'
import { useSesionStore } from '@/stores/sesion'

const sesion = useSesionStore()
const router = useRouter()
const route = useRoute()

const correo = ref('')
const contrasena = ref('')
const mensaje = ref<string | null>(null)

async function enviar(): Promise<void> {
  mensaje.value = null
  const resultado = await sesion.iniciarSesion(correo.value, contrasena.value)
  if (!resultado.ok) {
    mensaje.value = resultado.mensaje
    return
  }
  const destino = route.query['redireccion']
  await router.push(typeof destino === 'string' ? destino : '/')
}
</script>

<template>
  <main class="flex min-h-screen items-start justify-center px-6 py-16">
    <div class="w-full max-w-sm">
      <div class="flex justify-end">
        <InterruptorTema />
      </div>

      <h1 class="mt-6 text-xl font-semibold text-texto">
        Iniciar sesion
      </h1>
      <p class="mt-1 text-sm text-texto-3">
        Analisis privado de documentos.
      </p>

      <form
        class="mt-6 flex flex-col gap-4"
        @submit.prevent="enviar"
      >
        <CampoTexto
          id="correo"
          v-model="correo"
          etiqueta="Correo"
          tipo="email"
          autocomplete="username"
          :requerido="true"
        />

        <CampoTexto
          id="contrasena"
          v-model="contrasena"
          etiqueta="Contrasena"
          tipo="password"
          autocomplete="current-password"
          :requerido="true"
        />

        <p
          v-if="mensaje"
          class="border-l-3 border-error bg-error-tenue px-3 py-2 text-sm text-error-texto"
          role="alert"
        >
          {{ mensaje }}
        </p>

        <Boton
          id="entrar"
          type="submit"
          variante="primario"
          :deshabilitado="sesion.cargando"
          class="w-full"
        >
          {{ sesion.cargando ? 'Entrando...' : 'Entrar' }}
        </Boton>
      </form>
    </div>
  </main>
</template>
