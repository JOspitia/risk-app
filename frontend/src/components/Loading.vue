<template>
  <!--
    Loading state for a content block.

    "Loading..." text in `--color-text-3` and a 2.5 px bar. **No animated
    skeletons**: in a 20-row table, a flashing skeleton is noise (section 12 of
    `docs/FRONTEND-ARCHITECTURE.md`).
  -->
  <div
    class="flex flex-col gap-2"
    role="status"
  >
    <p class="text-sm text-text-3">
      Loading...
    </p>
    <div class="h-0.5 w-full bg-primary" />
  </div>
</template>
