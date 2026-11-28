import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { router } from './router'
import { useTemaStore } from './stores/tema'
import './styles.css'

const app = createApp(App)

// Pinia antes que el router: el router usa guardas que leen el store de sesion.
const pinia = createPinia()
app.use(pinia)

// El modo se aplica **antes de montar**, para que no haya un destello del
// modo contrario al cargar. Se lee del almacenador y se pone en el atributo
// `data-tema` del elemento `<html>`.
useTemaStore(pinia).aplicarAntesDePintar()

app.use(router)

app.mount('#app')
