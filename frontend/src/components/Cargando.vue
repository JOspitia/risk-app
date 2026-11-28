<template>
  <!--
    Estado de carga de un bloque.

    Texto "Cargando..." en `--color-texto-3` y una barra de 2 px. **Sin
    esqueleto animado**: en una tabla de 20 filas, un esqueleto que parpadea es
    ruido (seccion 12 de `docs/ARQUITECTURA-FRONTEND.md`).
  -->
  <div
    class="flex flex-col gap-2"
    role="status"
  >
    <p class="text-sm text-texto-3">
      Cargando...
    </p>
    <div class="h-0.5 w-full bg-primario" />
  </div>
</template>
