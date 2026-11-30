<script setup lang="ts">
/**
 * Administracion de usuarios de la organizacion (HU-03).
 *
 * La pantalla es `/usuarios` y la protege `usuarios.gestionar`: el permiso
 * se comprueba en el caso de uso del backend, aqui solo decide que rutas se
 * ven (regla 2.2 de `AGENTS.md`).
 *
 * Lo que hace, y es todo lo que hace:
 *
 * 1. **Lista** los usuarios de la organizacion, con su rol y su estado.
 * 2. **Crea** un usuario. **La contrasena no se pide ni se devuelve**: la
 *    genera el servidor y la manda por correo (CA-02).
 * 3. **Cambia el rol** de un usuario, desde la misma fila.
 * 4. **Desactiva y reactiva** una cuenta.
 * 5. **Reenvia la credencial** cuando el correo no llega (SP-08).
 *
 * El listado trae el rol y el estado de cada miembro (capacidad 4 de la
 * HU-03). La organizacion **no** se cambia: la determina el actor, y por eso
 * el alta la lleva precargada y no se puede editar (SP-07, CE-02).
 */
import { computed, onMounted, ref } from 'vue'

import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import Dialogo from '@/components/Dialogo.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import FormularioUsuario from '@/components/FormularioUsuario.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import { useCatalogoStore } from '@/stores/catalogo'
import { useSesionStore } from '@/stores/sesion'
import { useUsuariosStore } from '@/stores/usuarios'
import type { DatosAlta, Usuario } from '@/stores/usuarios'

const usuarios = useUsuariosStore()
const catalogo = useCatalogoStore()
const sesion = useSesionStore()

onMounted(() => {
  void usuarios.cargar()
  void catalogo.cargar()
})

/** El aviso de la ultima accion. Vive en la pantalla: un error no es un toast. */
const aviso = ref<{ texto: string; tono: 'error' | 'alerta' | 'exito' } | null>(null)

/** El formulario de alta esta abierto. */
const altaAbierta = ref(false)
/** El alta esta en marcha. */
const altaEnCurso = ref(false)
/** El error de la ultima operacion de alta, para el formulario. */
const errorAlta = ref<{ codigo: string; mensaje: string } | null>(null)

/** El usuario al que se le va a desactivar, esperando confirmacion. */
const porDesactivar = ref<Usuario | null>(null)
/** El error de la ultima desactivacion, para el dialogo. */
const errorDesactivar = ref<string | null>(null)

/** El id del usuario con una accion en marcha. */
const enCurso = ref<string | null>(null)

/**
 * El rol que se eligio en una fila y todavia no se ha confirmado.
 *
 * Vive aparte del listado para que el selector muestre lo que la persona
 * eligio mientras la peticion viaja, y vuelva al rol anterior cuando la
 * operacion falla.
 */
const rolPropuesto = ref<Record<string, string>>({})

/** La organizacion del administrador: el usuario se crea en ella. */
const organizacionId = computed(() => sesion.perfil?.organizacion_id ?? '')

/** El nombre con el que se muestra a la persona. */
function nombreDe(usuario: Usuario): string {
  return usuario.display_name ?? `${usuario.nombres} ${usuario.apellido_1}`
}

/** Es la cuenta de quien esta en la pantalla. */
function esLaPropiaSesion(usuario: Usuario): boolean {
  return usuario.id === sesion.perfil?.id
}

/**
 * Los roles que se pueden asignar.
 *
 * El catalogo es la fuente: `GET /api/v1/roles` trae los roles con su
 * nombre. **Si no se puede leer** (el permiso del catalogo es
 * `organizacion.gestionar`, no `usuarios.gestionar`), se ofrecen los roles
 * que ya estan en uso en la organizacion: son los que se pueden asignar
 * sin inventar nada.
 */
const opcionesDeRol = computed(() => {
  if (catalogo.roles.length > 0) {
    return catalogo.roles.map((rol) => ({ valor: rol.clave, texto: rol.nombre }))
  }
  const enUso = new Set(usuarios.usuarios.map((usuario) => usuario.rol))
  const nombres: Record<string, string> = {
    admin: 'Administrator',
    analista: 'Analyst',
    auditor: 'Auditor',
  }
  return [...enUso].map((clave) => ({ valor: clave, texto: nombres[clave] ?? clave }))
})

function avisar(texto: string, tono: 'error' | 'alerta' | 'exito'): void {
  aviso.value = { texto: texto, tono: tono }
}

function abrirAlta(): void {
  errorAlta.value = null
  altaAbierta.value = true
}

function cerrarAlta(): void {
  altaAbierta.value = false
  errorAlta.value = null
}

/**
 * Da de alta un usuario.
 *
 * El caso de uso del backend crea la cuenta **antes** de enviar el correo
 * (SP-08): si el correo falla, la cuenta **si** quedo creada y la respuesta
 * es un 500 `notificacion_fallida`. Por eso ese caso cierra el formulario y
 * recarga el listado: el usuario existe y hay que reenviarle la credencial.
 */
async function crearUsuario(datos: DatosAlta): Promise<void> {
  errorAlta.value = null
  altaEnCurso.value = true
  const resultado = await usuarios.crear(datos)
  altaEnCurso.value = false

  if (resultado.ok) {
    cerrarAlta()
    avisar(resultado.mensaje, 'exito')
    await usuarios.cargar()
    return
  }

  if (resultado.codigo === 'notificacion_fallida') {
    cerrarAlta()
    avisar(resultado.mensaje, 'alerta')
    await usuarios.cargar()
    return
  }

  errorAlta.value = { codigo: resultado.codigo, mensaje: resultado.mensaje }
}

/**
 * Cambia el rol de un usuario.
 *
 * Si la operacion falla, la fila vuelve al rol que tenia: el selector no
 * puede dejar un rol que el servidor no acepto.
 */
async function cambiarRol(usuario: Usuario, rol: string): Promise<void> {
  if (rol === usuario.rol) {
    return
  }

  rolPropuesto.value = { ...rolPropuesto.value, [usuario.id]: rol }
  enCurso.value = usuario.id
  const resultado = await usuarios.cambiarRol(usuario.id, rol)
  enCurso.value = null

  const pendientes = { ...rolPropuesto.value }
  delete pendientes[usuario.id]
  rolPropuesto.value = pendientes

  if (!resultado.ok) {
    avisar(resultado.mensaje, 'error')
    return
  }

  if (resultado.usuario !== null) {
    usuarios.reemplazar(resultado.usuario)
  }
  avisar('The role was updated.', 'exito')
}

function pedirDesactivacion(usuario: Usuario): void {
  errorDesactivar.value = null
  porDesactivar.value = usuario
}

function cerrarDesactivacion(): void {
  porDesactivar.value = null
  errorDesactivar.value = null
}

/**
 * Desactiva la cuenta.
 *
 * La organizacion no puede quedar sin un administrador activo (SP-09): el
 * backend responde 422 y el dialogo muestra el motivo.
 */
async function confirmarDesactivacion(): Promise<void> {
  const usuario = porDesactivar.value
  if (usuario === null) {
    return
  }

  errorDesactivar.value = null
  enCurso.value = usuario.id
  const resultado = await usuarios.cambiarEstado(usuario.id, false)
  enCurso.value = null

  if (!resultado.ok) {
    errorDesactivar.value = resultado.mensaje
    return
  }

  cerrarDesactivacion()
  if (resultado.usuario !== null) {
    usuarios.reemplazar(resultado.usuario)
  }
  avisar('The account was deactivated.', 'exito')
}

/** Reactiva una cuenta. Desactivar no es borrar (CA-11). */
async function reactivar(usuario: Usuario): Promise<void> {
  enCurso.value = usuario.id
  const resultado = await usuarios.cambiarEstado(usuario.id, true)
  enCurso.value = null

  if (!resultado.ok) {
    avisar(resultado.mensaje, 'error')
    return
  }

  if (resultado.usuario !== null) {
    usuarios.reemplazar(resultado.usuario)
  }
  avisar('The account was reactivated.', 'exito')
}

/**
 * Reenvia la credencial temporal.
 *
 * Es el remedio de SP-08 y de SP-14. La credencial anterior deja de servir:
 * la nueva se manda por correo y el usuario tiene que cambiarla al entrar.
 */
async function reenviarCredencial(usuario: Usuario): Promise<void> {
  enCurso.value = usuario.id
  const resultado = await usuarios.reenviarCredencial(usuario.id)
  enCurso.value = null

  if (!resultado.ok) {
    avisar(
      resultado.mensaje,
      resultado.codigo === 'notificacion_fallida' ? 'alerta' : 'error',
    )
    return
  }

  if (resultado.usuario !== null) {
    usuarios.reemplazar(resultado.usuario)
  }
  avisar(resultado.mensaje, 'exito')
}
</script>

<template>
  <div>
    <header class="flex items-start justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Users
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Organization accounts, roles, and status.
        </p>
      </div>

      <Boton
        id="nuevo-usuario"
        variante="primario"
        :deshabilitado="organizacionId === ''"
        @click="abrirAlta"
      >
        New user
      </Boton>
    </header>

    <AvisoEnLinea
      v-if="usuarios.error !== null"
      class="mt-6"
      :mensaje="usuarios.error"
    />

    <AvisoEnLinea
      v-if="aviso !== null"
      class="mt-6"
      :mensaje="aviso.texto"
      :tono="aviso.tono"
    />

    <Cargando
      v-if="!usuarios.cargados && usuarios.error === null"
      class="mt-6"
    />

    <Panel
      v-if="usuarios.cargados"
      class="mt-6"
      titulo="Organization members"
    >
      <EstadoVacio
        v-if="usuarios.usuarios.length === 0"
        titulo="There are no users in the organization yet"
        texto="Use the 'New user' button to create the first account."
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Organization members, roles, and account status
        </caption>
        <thead>
          <tr>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Name
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Email
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Role
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Status
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Credential
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Actions
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="usuario in usuarios.usuarios"
            :key="usuario.id"
            class="border-b border-borde"
          >
            <th
              scope="row"
              class="px-2 py-1.5 text-left font-normal"
            >
              <span class="block font-semibold text-texto-2">
                {{ nombreDe(usuario) }}
              </span>
              <span
                v-if="esLaPropiaSesion(usuario)"
                class="block text-xs text-texto-3"
              >
                (you)
              </span>
            </th>

            <td class="px-2 py-1.5 text-texto-2">
              {{ usuario.correo }}
            </td>

            <td class="px-2 py-0">
              <CampoSeleccion
                :id="`rol-${usuario.id}`"
                :model-value="rolPropuesto[usuario.id] ?? usuario.rol"
                :etiqueta="`Role of ${nombreDe(usuario)}`"
                ocultar-etiqueta
                :opciones="opcionesDeRol"
                :deshabilitado="enCurso === usuario.id"
                @update:model-value="cambiarRol(usuario, $event)"
              />
            </td>

            <td class="px-2 py-1.5">
              <InsigniaEstado
                :texto="usuario.activo ? 'Active' : 'Inactive'"
                :tono="usuario.activo ? 'exito' : 'neutro'"
              />
            </td>

            <td class="px-2 py-1.5">
              <InsigniaEstado
                v-if="usuario.debe_cambiar_contrasena"
                texto="Change required"
                tono="alerta"
              />
              <span
                v-else
                class="text-texto-4"
              >
                —
              </span>
            </td>

            <td class="px-2 py-1.5">
              <div class="flex items-center gap-1">
                <Boton
                  :id="`reenviar-${usuario.id}`"
                  variante="fantasma"
                  :deshabilitado="enCurso === usuario.id"
                  @click="reenviarCredencial(usuario)"
                >
                  Resend credential
                </Boton>
                <Boton
                  :id="`${usuario.activo ? 'desactivar' : 'reactivar'}-${usuario.id}`"
                  variante="fantasma"
                  :deshabilitado="enCurso === usuario.id"
                  @click="usuario.activo ? pedirDesactivacion(usuario) : reactivar(usuario)"
                >
                  {{ usuario.activo ? 'Deactivate' : 'Reactivate' }}
                </Boton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </Panel>

    <Dialogo
      :abierto="altaAbierta"
      titulo="New user"
      @cerrar="cerrarAlta"
    >
      <FormularioUsuario
        v-if="altaAbierta"
        :organizacion-id="organizacionId"
        :opciones="opcionesDeRol"
        :enviando="altaEnCurso"
        :error="errorAlta"
        @crear="crearUsuario"
        @cancelar="cerrarAlta"
      />
    </Dialogo>

    <Dialogo
      :abierto="porDesactivar !== null"
      titulo="Deactivate the account"
      @cerrar="cerrarDesactivacion"
    >
      <p class="text-sm text-texto-2">
        {{ porDesactivar ? nombreDe(porDesactivar) : 'This user' }} will no longer
        be able to sign in. Their history is retained: their documents and
        analyses remain available.
      </p>

      <AvisoEnLinea
        v-if="errorDesactivar !== null"
        class="mt-3"
        :mensaje="errorDesactivar"
      />

      <template #acciones>
        <Boton
          variante="secundario"
          @click="cerrarDesactivacion"
        >
          Cancel
        </Boton>
        <Boton
          id="confirmar-desactivacion"
          variante="peligro"
          :deshabilitado="enCurso !== null"
          @click="confirmarDesactivacion"
        >
          Deactivate
        </Boton>
      </template>
    </Dialogo>
  </div>
</template>
