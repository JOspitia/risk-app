<script setup lang="ts">
/**
 * Formulario del alta de un usuario (HU-03 7.1).
 *
 * Pide los datos basicos de la persona, el rol y la organizacion. **No pide
 * contrasena**: la genera el servidor con un generador criptografico y la
 * manda por correo (CA-02 y CA-03). El administrador nunca la escribe ni la
 * ve.
 *
 * Los errores de validacion van **en el campo**, no arriba (seccion 12 de
 * `docs/ARQUITECTURA-FRONTEND.md`): el error del correo duplicado es del
 * campo del correo, y el de la operacion es de la operacion.
 */
import { computed, ref } from 'vue'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import CampoTexto from '@/components/CampoTexto.vue'
import type { DatosAlta } from '@/stores/usuarios'

/**
 * El patron de correo del backend (`adapters/http/schemas/usuarios.py`).
 *
 * Es el mismo: la validacion del navegador y la del servidor tienen que
 * decir lo mismo, o la persona descubre el error tarde.
 */
const PATRON_CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

const props = defineProps<{
  /** La organizacion del administrador: el usuario se crea en ella. */
  organizacionId: string
  /** Los roles del catalogo, como opciones del selector. */
  opciones: { valor: string; texto: string }[]
  /** La accion esta en marcha: el boton no se puede volver a pulsar. */
  enviando: boolean
  /** El error de la API, si la accion fallo. */
  error: { codigo: string; mensaje: string } | null
}>()

const emit = defineEmits<{
  crear: [datos: DatosAlta]
  cancelar: []
}>()

const nombres = ref('')
const apellido_1 = ref('')
const apellido_2 = ref('')
const correo = ref('')
const rol = ref('')

/** Los errores de validacion, por campo. */
const errores = ref<Record<string, string>>({})

/** El error de la API que corresponde al campo del correo. */
const errorDelCorreo = computed(() =>
  props.error !== null && props.error.codigo === 'correo_duplicado'
    ? props.error.mensaje
    : null,
)

/** El error de la API que corresponde al campo del rol. */
const errorDelRol = computed(() =>
  props.error !== null && props.error.codigo === 'rol_desconocido'
    ? props.error.mensaje
    : null,
)

/** El error de la API que no corresponde a un campo concreto. */
const errorGeneral = computed(() => {
  if (props.error === null) {
    return null
  }
  if (props.error.codigo === 'correo_duplicado' || props.error.codigo === 'rol_desconocido') {
    return null
  }
  return props.error.mensaje
})

function validar(): boolean {
  const nuevos: Record<string, string> = {}

  if (nombres.value.trim() === '') {
    nuevos['nombres'] = 'Escribe los nombres'
  }
  if (apellido_1.value.trim() === '') {
    nuevos['apellido_1'] = 'Escribe el primer apellido'
  }
  if (correo.value.trim() === '') {
    nuevos['correo'] = 'Escribe el correo'
  } else if (!PATRON_CORREO.test(correo.value.trim())) {
    nuevos['correo'] = 'El correo no tiene un formato valido'
  }
  if (rol.value === '') {
    nuevos['rol'] = 'Elige el rol'
  }

  errores.value = nuevos
  return Object.keys(nuevos).length === 0
}

function enviar(): void {
  if (!validar()) {
    return
  }
  emit('crear', {
    nombres: nombres.value.trim(),
    apellido_1: apellido_1.value.trim(),
    apellido_2: apellido_2.value.trim(),
    correo: correo.value.trim(),
    rol: rol.value,
    organizacion_id: props.organizacionId,
  })
}
</script>

<template>
  <form
    class="flex flex-col gap-4"
    @submit.prevent="enviar"
  >
    <AvisoEnLinea
      v-if="errorGeneral !== null"
      :mensaje="errorGeneral"
    />

    <div class="grid grid-cols-2 gap-4">
      <CampoTexto
        id="nombres"
        v-model="nombres"
        etiqueta="Nombres"
        autocomplete="off"
        :requerido="true"
        :error="errores['nombres'] ?? null"
      />

      <CampoTexto
        id="apellido_1"
        v-model="apellido_1"
        etiqueta="Apellido 1"
        autocomplete="off"
        :requerido="true"
        :error="errores['apellido_1'] ?? null"
      />

      <CampoTexto
        id="apellido_2"
        v-model="apellido_2"
        etiqueta="Apellido 2"
        autocomplete="off"
        :error="errores['apellido_2'] ?? null"
      />

      <CampoTexto
        id="correo"
        v-model="correo"
        etiqueta="Correo"
        tipo="email"
        autocomplete="off"
        :requerido="true"
        :error="errores['correo'] ?? errorDelCorreo"
      />

      <CampoSeleccion
        id="rol"
        v-model="rol"
        etiqueta="Rol"
        :opciones="opciones"
        placeholder="Elige el rol"
        :requerido="true"
        :error="errores['rol'] ?? errorDelRol"
      />

      <CampoTexto
        id="organizacion"
        :model-value="organizacionId"
        etiqueta="Organizacion"
        ayuda="El usuario se crea en la organizacion del administrador."
        :deshabilitado="true"
      />
    </div>

    <p class="text-xs text-texto-3">
      La contrasena la genera el sistema y se envia al correo de la persona.
      Nadie mas la ve.
    </p>

    <div class="flex items-center justify-end gap-2">
      <Boton
        type="button"
        variante="secundario"
        @click="emit('cancelar')"
      >
        Cancelar
      </Boton>

      <Boton
        id="crear-usuario"
        type="submit"
        variante="primario"
        :deshabilitado="enviando"
      >
        {{ enviando ? 'Creando...' : 'Crear usuario' }}
      </Boton>
    </div>
  </form>
</template>
