<script setup lang="ts">
/**
 * Componente raiz. Solo estructura: el contenido vive en las vistas.
 *
 * Lo unico que hace aca es **pedir la comprobacion de la capacidad del
 * equipo** al entrar a la aplicacion (CA-01, suposicion 8 de la HU-05): la
 * persona tiene que saber si su equipo puede con el trabajo **antes** de
 * comprometerse a un archivo.
 *
 * La comprobacion vive en una tienda, asi que no se repite: la pantalla de
 * inicio y la del motor ven el mismo resultado.
 */
import { onMounted } from 'vue'

import { useCapacidadStore } from '@/stores/capacidad'

const capacidad = useCapacidadStore()

onMounted(() => {
  void capacidad.detectar()
})
</script>

<template>
  <RouterView />
</template>
