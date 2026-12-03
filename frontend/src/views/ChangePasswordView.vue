<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import Button from '@/components/Button.vue'
import TextField from '@/components/TextField.vue'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const router = useRouter()

const newPassword = ref('')
const confirmPassword = ref('')
const message = ref<string | null>(null)
const notice = ref<string | null>(null)

async function submit(): Promise<void> {
  message.value = null
  notice.value = null

  if (newPassword.value.length === 0) {
    message.value = 'Enter the new password'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    message.value = 'The passwords do not match'
    return
  }

  const result = await session.changePassword(newPassword.value)
  if (!result.ok) {
    message.value = result.message
    return
  }
  if (result.notice !== null) {
    notice.value = result.notice
  }
  await router.push('/')
}
</script>

<template>
  <main class="flex min-h-screen items-start justify-center px-6 py-16">
    <div class="w-full max-w-sm">
      <h1 class="text-xl font-semibold text-text">
        Change the password
      </h1>
      <p class="mt-1 text-sm text-text-3">
        The credential is temporary. Choose a new password to continue.
      </p>

      <form
        class="mt-6 flex flex-col gap-4"
        @submit.prevent="submit"
      >
        <TextField
          id="new-password"
          v-model="newPassword"
          label="New password"
          type="password"
          autocomplete="new-password"
          :required="true"
        />

        <TextField
          id="confirm-password"
          v-model="confirmPassword"
          label="Repeat the password"
          type="password"
          autocomplete="new-password"
          :required="true"
        />

        <p
          v-if="message"
          class="border-l-3 border-error bg-error-subtle px-3 py-2 text-sm text-error-text"
          role="alert"
        >
          {{ message }}
        </p>

        <p
          v-if="notice"
          class="border-l-3 border-warning bg-warning-subtle px-3 py-2 text-sm text-warning-text"
          role="status"
        >
          {{ notice }}
        </p>

        <Button
          id="save-password"
          type="submit"
          variante="primary"
          :disabled="session.loading"
          class="w-full"
        >
          {{ session.loading ? 'Saving…' : 'Save the password' }}
        </Button>
      </form>
    </div>
  </main>
</template>
