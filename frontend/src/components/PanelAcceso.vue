<script setup lang="ts">
/**
 * Panel informativo de la pantalla de acceso.
 *
 * La pantalla publica de acceso es la unica que ve quien todavia no entro, y
 * es la que tiene que decir **en que se esta metiendo** esa persona. Este
 * panel es lo que la diferencia de un formulario de acceso generico.
 *
 * El contenido son **hechos verificados del proyecto**, tomados de
 * `docs/CONTEXTO.md` seccion 3 (requisito critico de privacidad):
 *
 * 1. El ETL y el LLM corren en el navegador de la persona. El documento no se
 *    procesa en ningun servidor.
 * 2. El archivo original y su texto no se envian a APIs publicas de terceros.
 * 3. El archivo se archiva en almacenamiento privado bajo control del
 *    proyecto, con control de acceso por permisos y borrado a peticion.
 *
 * No hay copy de marketing, ni cifras, ni promesas: lo que dice es lo que el
 * sistema hace. La marca y el nombre del producto van aparte, en el
 * encabezado de la pantalla.
 *
 * Es un **panel informativo**, no un formulario: va con esquina recta y
 * borde de 1 pixel, como el resto de las superficies del sistema (seccion 3.2
 * de `docs/ARQUITECTURA-FRONTEND.md`).
 */
type Propiedad = {
  /** El icono, en SVG, de 20 px. */
  icono: 'equipo' | 'tercero' | 'archivo'
  /** Lo que afirma la propiedad. */
  titulo: string
  /** Por que importa. */
  detalle: string
}

const propiedades: Propiedad[] = [
  {
    icono: 'equipo',
    titulo: 'El analisis ocurre en su equipo',
    detalle:
      'La limpieza del texto y el modelo que lo interpreta se ejecutan en el navegador. El documento no se procesa en ningun servidor.',
  },
  {
    icono: 'tercero',
    titulo: 'Sin APIs de terceros',
    detalle:
      'Ni el archivo original ni su texto salen a ningun servicio externo. No hay envio a OpenAI, Anthropic ni Gemini.',
  },
  {
    icono: 'archivo',
    titulo: 'Archivo en almacenamiento privado',
    detalle:
      'El PDF se guarda en un almacen bajo control del proyecto, con acceso por permisos y borrado a peticion.',
  },
]
</script>

<template>
  <section
    class="flex h-full flex-col border-r border-borde bg-superficie px-10 py-10"
    aria-labelledby="panel-acceso-titulo"
  >
    <div>
      <h2
        id="panel-acceso-titulo"
        class="text-lg font-semibold text-texto"
      >
        Que pasa con su documento
      </h2>

      <ul class="mt-6 flex flex-col gap-5">
        <li
          v-for="propiedad in propiedades"
          :key="propiedad.titulo"
          class="flex gap-3"
        >
          <!-- Icono del analisis en el equipo -->
          <svg
            v-if="propiedad.icono === 'equipo'"
            class="h-5 w-5 shrink-0 text-primario-texto"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            aria-hidden="true"
          >
            <rect
              x="2"
              y="4"
              width="20"
              height="13"
              rx="1"
            />
            <path d="M8 21h8M12 17v4" />
            <path d="M6 8h5M6 12h9" />
          </svg>

          <!-- Icono de la ausencia de terceros -->
          <svg
            v-else-if="propiedad.icono === 'tercero'"
            class="h-5 w-5 shrink-0 text-primario-texto"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            aria-hidden="true"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <path d="M9 12l2 2 4-4" />
          </svg>

          <!-- Icono del archivo archivado -->
          <svg
            v-else
            class="h-5 w-5 shrink-0 text-primario-texto"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            aria-hidden="true"
          >
            <path d="M14 2H6v20h12V8l-4-6z" />
            <path d="M14 2v6h6" />
            <path d="M9 13h6" />
            <path d="M9 17h4" />
          </svg>

          <div>
            <p class="text-base font-semibold text-texto">
              {{ propiedad.titulo }}
            </p>
            <p class="mt-1 max-w-md text-sm text-texto-3">
              {{ propiedad.detalle }}
            </p>
          </div>
        </li>
      </ul>
    </div>

    <!--
      La escala del producto, que es un hecho del documento de contexto, no
      una promesa comercial.
    -->
    <p class="mt-auto border-t border-borde pt-4 text-xs text-texto-4">
      Pensado para equipos que analizan riesgo documental.
    </p>
  </section>
</template>
