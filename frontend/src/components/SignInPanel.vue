<script setup lang="ts">
/**
 * Informational panel on the sign-in screen.
 *
 * The public sign-in screen is the only screen users see before signing in,
 * so it must explain **what they are signing into**. This panel distinguishes
 * it from a generic sign-in form.
 *
 * The content consists of **verified project facts**, taken from section 3
 * of `docs/PRODUCT-CONTEXT.md` (the critical privacy requirement):
 *
 * 1. ETL and the LLM run in the user's browser. The document is not processed
 *    on any server.
 * 2. The original file and its text are not sent to public third-party APIs.
 * 3. The file is archived in project-controlled private storage, with
 *    permission-based access control and deletion on request.
 *
 * There is no marketing copy, statistics, or promises: the panel describes
 * what the system does. The brand and product name appear separately in the
 * screen header.
 *
 * This is an **informational panel**, not a form: it has square corners and a
 * 1 px border, like the other surfaces in the design system (section 3.2 of
 * `docs/FRONTEND-ARCHITECTURE.md`).
 */
type Propiedad = {
    /** 20 px SVG icon. */
  icono: 'equipo' | 'tercero' | 'archivo'
    /** Statement made by this property. */
  titulo: string
    /** Why it matters. */
  detail: string
}

const propiedades: Propiedad[] = [
  {
    icono: 'equipo',
    titulo: 'Analysis runs on your device',
    detail:
      'Text processing and the model run in your browser. The document is not processed on a server.',
  },
  {
    icono: 'tercero',
    titulo: 'No third-party APIs',
    detail:
      'Neither the original file nor its text is sent to an external service. No data is sent to OpenAI, Anthropic, or Gemini.',
  },
  {
    icono: 'archivo',
    titulo: 'File stored privately',
    detail:
      'The PDF is stored in project-controlled storage, protected by permissions and deleted on request.',
  },
]
</script>

<template>
  <section
    class="flex h-full flex-col border-r border-border bg-surface px-10 py-10"
    aria-labelledby="panel-acceso-titulo"
  >
    <div>
      <h2
        id="panel-acceso-titulo"
        class="text-lg font-semibold text-text"
      >
        What happens to your document
      </h2>

      <ul class="mt-6 flex flex-col gap-5">
        <li
          v-for="propiedad in propiedades"
          :key="propiedad.titulo"
          class="flex gap-3"
        >
          <!-- On-device analysis icon -->
          <svg
            v-if="propiedad.icono === 'equipo'"
            class="h-5 w-5 shrink-0 text-primary-text"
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

          <!-- No third-party services icon -->
          <svg
            v-else-if="propiedad.icono === 'tercero'"
            class="h-5 w-5 shrink-0 text-primary-text"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            aria-hidden="true"
          >
            <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
            <path d="M9 12l2 2 4-4" />
          </svg>

          <!-- Archived file icon -->
          <svg
            v-else
            class="h-5 w-5 shrink-0 text-primary-text"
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
            <p class="text-base font-semibold text-text">
              {{ propiedad.titulo }}
            </p>
            <p class="mt-1 max-w-md text-sm text-text-3">
              {{ propiedad.detail }}
            </p>
          </div>
        </li>
      </ul>
    </div>

    <!--
      Product scale, a fact from the context document rather than a marketing
      promise.
    -->
    <p class="mt-auto border-t border-border pt-4 text-xs text-text-4">
      Built for teams analyzing documents.
    </p>
  </section>
</template>
