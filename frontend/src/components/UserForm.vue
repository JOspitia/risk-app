<script setup lang="ts">
/** User creation form (HU-03, section 7.1). */
import { computed, ref } from 'vue'

import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import SelectField from '@/components/SelectField.vue'
import TextField from '@/components/TextField.vue'
import type { NewUserData } from '@/stores/users'

/**
 * Match the backend pattern in `adapters/http/schemas/users.py` so client
 * and server validation do not produce different results.
 */
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

const props = defineProps<{
  /** Organization where the new user will be created. */
  organizationId: string
  /** Available roles for the selector. */
  roles: { value: string; label: string }[]
  /** Whether submission is in progress. */
  submitting: boolean
  /** API error for the most recent submission. */
  apiError: { code: string; message: string } | null
}>()

const emit = defineEmits<{
  create: [data: NewUserData]
  cancel: []
}>()

const firstName = ref('')
const lastName = ref('')
const secondLastName = ref('')
const email = ref('')
const role = ref('')

/** Field-level validation errors. */
const validationErrors = ref<Record<string, string>>({})

/** API error associated with the email field. */
const emailApiError = computed(() =>
  props.apiError !== null && props.apiError.code === 'duplicate_email'
    ? props.apiError.message
    : null,
)

/** API error associated with the role field. */
const roleApiError = computed(() =>
  props.apiError !== null && props.apiError.code === 'unknown_role'
    ? props.apiError.message
    : null,
)

/** API error that does not belong to a specific field. */
const generalApiError = computed(() => {
  if (props.apiError === null) {
    return null
  }
  if (props.apiError.code === 'duplicate_email' || props.apiError.code === 'unknown_role') {
    return null
  }
  return props.apiError.message
})

function validate(): boolean {
  const errors: Record<string, string> = {}

  if (firstName.value.trim() === '') {
    errors['first_name'] = 'Enter the names'
  }
  if (lastName.value.trim() === '') {
    errors['last_name'] = 'Enter the first surname'
  }
  if (email.value.trim() === '') {
    errors['email'] = 'Enter the email'
  } else if (!EMAIL_PATTERN.test(email.value.trim())) {
    errors['email'] = 'The email is not valid'
  }
  if (role.value === '') {
    errors['role'] = 'Choose the role'
  }

  validationErrors.value = errors
  return Object.keys(errors).length === 0
}

function submit(): void {
  if (!validate()) {
    return
  }
  emit('create', {
    first_name: firstName.value.trim(),
    last_name: lastName.value.trim(),
    second_last_name: secondLastName.value.trim(),
    email: email.value.trim(),
    role: role.value,
    organization_id: props.organizationId,
  })
}
</script>

<template>
  <form
    class="flex flex-col gap-4"
    @submit.prevent="submit"
  >
    <InlineNotice
      v-if="generalApiError !== null"
      :message="generalApiError"
    />

    <div class="grid grid-cols-2 gap-4">
      <TextField
        id="first-name"
        v-model="firstName"
        label="First name(s)"
        autocomplete="off"
        :required="true"
        :error="validationErrors['first_name'] ?? null"
      />

      <TextField
        id="last-name"
        v-model="lastName"
        label="Last name"
        autocomplete="off"
        :required="true"
        :error="validationErrors['last_name'] ?? null"
      />

      <TextField
        id="second-last-name"
        v-model="secondLastName"
        label="Second last name"
        autocomplete="off"
        :error="validationErrors['second_last_name'] ?? null"
      />

      <TextField
        id="email"
        v-model="email"
        label="Email"
        type="email"
        autocomplete="off"
        :required="true"
        :error="validationErrors['email'] ?? emailApiError"
      />

      <SelectField
        id="role"
        v-model="role"
        label="Role"
        :options="roles.map(({ value, label }) => ({ value, text: label }))"
        placeholder="Choose the role"
        :required="true"
        :error="validationErrors['role'] ?? roleApiError"
      />

      <TextField
        id="organization"
        :model-value="organizationId"
        label="Organization"
        help="The user is created in the administrator's organization."
        :disabled="true"
      />
    </div>

    <p class="text-xs text-text-3">
      The system generates the password and sends it to the person's email.
      Nobody else sees it.
    </p>

    <div class="flex items-center justify-end gap-2">
      <Button
        type="button"
        variante="secundario"
        @click="emit('cancel')"
      >
        Cancel
      </Button>

      <Button
        id="create-user"
        type="submit"
        variante="primary"
        :disabled="submitting"
      >
        {{ submitting ? 'Creating…' : 'Create user' }}
      </Button>
    </div>
  </form>
</template>
