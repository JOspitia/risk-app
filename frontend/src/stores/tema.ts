/**
 * El tema de la interfaz: oscuro o claro.
 *
 * `docs/ARQUITECTURA-FRONTEND.md` seccion 4.5.
 *
 * El modo **no sigue al sistema operativo**: es una decision del proyecto, no
 * una preferencia del equipo. La misma pantalla se ve igual para todo el
 * mundo, y quien quiera el claro lo pide de forma explicita.
 *
 * La preferencia se guarda en `localStorage` y **se aplica antes de pintar**,
 * para que no haya un destello del modo contrario al cargar. Por eso el store
 * tiene `aplicarAntesDePintar()`, que se llama desde `main.ts` antes de montar
 * la aplicacion.
 */

import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

/** Los dos modos. El oscuro es el predeterminado. */
export type Tema = 'oscuro' | 'claro'

/** Clave de la preferencia en `localStorage`. */
export const CLAVE_TEMA = 'risk-app.tema'

/** El modo que se usa cuando no hay preferencia guardada. */
export const TEMA_POR_DEFECTO: Tema = 'oscuro'

/**
 * Lee la preferencia guardada.
 *
 * Un valor guardado que no sea un modo valido se ignora: una clave de
 * `localStorage` la puede haber escrito cualquiera, y un modo desconocido
 * dejaria la interfaz sin fondo.
 */
export function leerTemaGuardado(): Tema | null {
  try {
    const guardado = window.localStorage.getItem(CLAVE_TEMA)
    return guardado === 'oscuro' || guardado === 'claro' ? guardado : null
  } catch {
    // Sin `localStorage` (modo privado de algunos navegadores), se usa el
    // predeterminado. No es un error que valga la pena mostrar.
    return null
  }
}

/** Escribe la preferencia. */
export function guardarTema(tema: Tema): void {
  try {
    window.localStorage.setItem(CLAVE_TEMA, tema)
  } catch {
    // Sin `localStorage`, el tema aplica en esta pestana y se pierde al
    // recargar. Es aceptable: la preferencia es una comodidad.
  }
}

export const useTemaStore = defineStore('tema', () => {
  const tema = ref<Tema>(TEMA_POR_DEFECTO)

  const oscuro = computed(() => tema.value === 'oscuro')

  /**
   * Pone el modo en el elemento `<html>`.
   *
   * El atributo `data-tema` es lo que lee `styles.css`. El atributo
   * `color-scheme` lo pone el CSS segun el modo, para que los controles
   * nativos del navegador se pinten como toca.
   */
  function aplicarAlDocumento(): void {
    document.documentElement.dataset['tema'] = tema.value
  }

  /**
   * Aplica el modo antes de montar la aplicacion.
   *
   * Se llama desde `main.ts`. Sin esto, la pagina se pinta con el modo
   * predeterminado y despues cambia: un destello de un fotograma.
   */
  function aplicarAntesDePintar(): void {
    const guardado = leerTemaGuardado()
    if (guardado !== null) {
      tema.value = guardado
    }
    aplicarAlDocumento()
  }

  /** Cambia el modo y lo guarda. */
  function alternar(): void {
    tema.value = oscuro.value ? 'claro' : 'oscuro'
    aplicarAlDocumento()
    guardarTema(tema.value)
  }

  /** Fija un modo concreto y lo guarda. */
  function establecer(nuevo: Tema): void {
    tema.value = nuevo
    aplicarAlDocumento()
    guardarTema(nuevo)
  }

  return {
    tema,
    oscuro,
    aplicarAlDocumento,
    aplicarAntesDePintar,
    alternar,
    establecer,
  }
})
