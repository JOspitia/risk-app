<script setup lang="ts">
/**
 * Sign-in screen.
 *
 * This is a **public** screen outside `AppShell` (section 9 of
 * `docs/FRONTEND-ARCHITECTURE.md`), so it declares its own `<main>` and
 * page padding.
 *
 * The screen is split into two columns:
 *
 * - **Information panel** on the left: explains what happens to the document.
 *   These are verified project facts (`docs/PRODUCT-CONTEXT.md`, section 3),
 *   not marketing copy.
 * - **Sign-in form** on the right: the brand, title, and form.
 *
 * On narrow screens the information panel **disappears**: there is not enough
 * width for both columns, and stacking the panel would push the form out of view.
 */
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import Button from '@/components/Button.vue'
import TextField from '@/components/TextField.vue'
import ThemeToggle from '@/components/ThemeToggle.vue'
import SignInPanel from '@/components/SignInPanel.vue'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()
const route = useRoute()

const email = ref('')
const password = ref('')
const message = ref<string | null>(null)

async function submit(): Promise<void> {
  message.value = null
  const result = await session.signIn(email.value, password.value)
  if (!result.ok) {
    message.value = result.message
    return
  }
  const redirectTarget = route.query['redirect']
  await router.push(typeof redirectTarget === 'string' ? redirectTarget : '/')
}
</script>

<template>
  <main class="flex min-h-screen flex-col lg:flex-row">
    <!--
      The information panel comes first in the DOM, but is hidden on narrow
      screens; its reading order remains unchanged.
    -->
    <div class="hidden lg:flex lg:w-[46%]">
      <SignInPanel class="w-full" />
    </div>

    <!-- Sign-in column -->
    <div class="flex flex-1 flex-col bg-background">
      <!-- Top bar: brand on the left, theme toggle on the right -->
      <header class="flex items-center justify-between border-b border-border px-6 py-3">
        <div class="flex items-baseline gap-3">
          <span class="text-base font-semibold text-text">
            Vulnerabilities
          </span>
          <span class="text-xs text-text-4">
            Private document analysis
          </span>
        </div>

        <ThemeToggle />
      </header>

      <!--
        The form is left-aligned within its column and vertically centered.
        Its maximum width is 384 px, matching the previous version; a wider
        sign-in form would not help.

        Using `mx-auto` with `max-w-sm` inside a `justify-start` container
        would center the form in the column and leave a large gap to its right.
        The container is left-aligned.
      -->
      <div class="flex flex-1 items-center px-6 py-10 lg:px-10">
        <div class="w-full max-w-sm">
          <h1 class="text-xl font-semibold text-text">
            Sign in
          </h1>
          <p class="mt-1 text-sm text-text-3">
            Private document analysis.
          </p>

          <form
            class="mt-6 flex flex-col gap-4"
            @submit.prevent="submit"
          >
            <TextField
              id="email"
              v-model="email"
              label="Email"
              type="email"
              autocomplete="username"
              :required="true"
            />

            <TextField
              id="password"
              v-model="password"
              label="Password"
              type="password"
              autocomplete="current-password"
              :required="true"
            />

            <p
              v-if="message"
              class="border-l-3 border-error bg-error-subtle px-3 py-2 text-sm text-error-text"
              role="alert"
            >
              {{ message }}
            </p>

            <Button
              id="sign-in"
              type="submit"
              variant="primary"
              :disabled="session.loading"
              class="w-full"
            >
              {{ session.loading ? 'Signing in...' : 'Sign in' }}
            </Button>
          </form>

          <!--
            Privacy notice at the bottom of the form: it repeats the information
            panel where the person decides whether to sign in.
          -->
          <p class="mt-6 border-t border-border pt-4 text-xs text-text-4">
            Analysis runs on your device. Your document and its text are never sent to third-party APIs.
          </p>
        </div>
      </div>
    </div>
  </main>
</template>
