import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { router } from './router'
import { useThemeStore } from './stores/theme'
import './styles.css'

const app = createApp(App)

// Install Pinia before the router: route guards read the session store.
const pinia = createPinia()
app.use(pinia)

// Apply the theme **before mounting** to avoid flashing the wrong theme on
// load. Read it from storage and set the `data-theme` attribute on `<html>`.
useThemeStore(pinia).applyThemeBeforePaint()

app.use(router)

app.mount('#app')
