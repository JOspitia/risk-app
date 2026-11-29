<script setup lang="ts">
/**
 * Pantalla de acceso.
 *
 * Es una pantalla **publica**: no vive dentro del `AppShell` (seccion 9 de
 * `docs/ARQUITECTURA-FRONTEND.md`), asi que declara su propio `<main>` y su
 * propio relleno.
 *
 * La pantalla esta partida en dos columnas:
 *
 * - **Panel informativo** a la izquierda: dice que pasa con el documento. Son
 *   hechos verificados del proyecto (`docs/CONTEXTO.md` seccion 3), no copy de
 *   marketing.
 * - **Acceso** a la derecha: la marca, el titulo y el formulario.
 *
 * En una pantalla angosta el panel informativo **desaparece**: no hay ancho
 * para las dos columnas, y un bloque que se apila sin querer empuja el
 * formulario fuera de la vista.
 */
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Boton from '@/components/Boton.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import InterruptorTema from '@/components/InterruptorTema.vue'
import PanelAcceso from '@/components/PanelAcceso.vue'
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
  <main class="flex min-h-screen flex-col lg:flex-row">
    <!--
      El panel informativo es lo primero en el DOM, pero en una pantalla
      angosta se oculta: el orden de lectura no lo cambia.
    -->
    <div class="hidden lg:flex lg:w-[46%]">
      <PanelAcceso class="w-full" />
    </div>

    <!-- Columna de acceso -->
    <div class="flex flex-1 flex-col bg-fondo">
      <!-- Barra superior: marca a la izquierda, modo a la derecha -->
      <header class="flex items-center justify-between border-b border-borde px-6 py-3">
        <div class="flex items-baseline gap-3">
          <span class="text-base font-semibold text-texto">
            Risk-app
          </span>
          <span class="text-xs text-texto-4">
            Analisis privado de documentos
          </span>
        </div>

        <InterruptorTema />
      </header>

      <!--
        El formulario se alinea con el borde izquierdo de su columna y se
        centra en vertical. El ancho maximo es de 384 px: es la medida de la
        version anterior y no crece, porque un formulario de acceso mas ancho
        no aporta nada.

        El `max-w-sm` con `mx-auto` dentro de un contenedor con `justify-start`
        dejaria el formulario en el centro de la columna, con un hueco grande a
        su derecha. El contenedor va alineado a la izquierda.
      -->
      <div class="flex flex-1 items-center px-6 py-10 lg:px-10">
        <div class="w-full max-w-sm">
          <h1 class="text-xl font-semibold text-texto">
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

          <!--
            Aviso de privacidad, al pie del formulario: es la misma
            informacion del panel informativo, en el punto donde la persona
            decide si entra.
          -->
          <p class="mt-6 border-t border-borde pt-4 text-xs text-texto-4">
            El analisis ocurre en su equipo. El documento y su texto no salen a
            APIs de terceros.
          </p>
        </div>
      </div>
    </div>
  </main>
</template>
