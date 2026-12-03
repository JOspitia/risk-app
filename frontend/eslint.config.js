import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import globals from 'globals'
import tseslint from 'typescript-eslint'

/*
 * ESLint in flat format (the only one ESLint 10 accepts).
 *
 * Rules that are not listed are off on purpose: a linter that reports errors
 * nobody is going to fix is a linter nobody runs.
 */
export default [
  {
    ignores: ['dist/**', 'node_modules/**', 'coverage/**', 'src/api/types.ts'],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  ...pluginVue.configs['flat/recommended'],
  {
    // `.vue` files carry TypeScript in `<script setup>`, and the Vue parser
    // does not understand it: without this, any `.vue` with annotations fails
    // the analysis with a syntax error.
    files: ['**/*.vue'],
    languageOptions: {
      parserOptions: {
        parser: tseslint.parser,
      },
    },
  },
  {
    languageOptions: {
      globals: {
        ...globals.browser,
        ...globals.node,
      },
    },
    rules: {
      // Vue 3 no longer needs the multi-word rule: the SFC gives context.
      'vue/multi-word-component-names': 'off',
      // The Vue template uses `any` frequently: `vue-tsc` already checks types.
      '@typescript-eslint/no-explicit-any': 'warn',
      '@typescript-eslint/no-unused-vars': [
        'error',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_' },
      ],
    },
  },
]
