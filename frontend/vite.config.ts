import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
  },
  worker: {
    // The LLM engine and pdf.js live in a Web Worker. The "es" format is the
    // one that supports WebGPU with the WebAssembly modules of Vite 8.
    format: 'es',
  },
  build: {
    // The LLM engine bundle is huge and is downloaded separately. Vite splits
    // it so the application loads fast and the weights arrive when the user
    // asks to analyze.
    //
    // Rolldown (Vite 8) only accepts `manualChunks` as a function: the object
    // form was removed in this version.
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('@mlc-ai/web-llm')) return 'llm'
          if (id.includes('pdfjs-dist')) return 'pdf'
          return undefined
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
  },
})
