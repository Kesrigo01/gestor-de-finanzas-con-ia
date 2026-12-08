import js from '@eslint/js';
import reactHooks from 'eslint-plugin-react-hooks';
import globals from 'globals';
import tseslint from 'typescript-eslint';

const prohibidos = [
  ['JSXAttribute[name.name="dangerouslySetInnerHTML"]', 'dangerouslySetInnerHTML está prohibido.'],
  ['AssignmentExpression[left.property.name="innerHTML"]', 'innerHTML está prohibido.'],
  ['AssignmentExpression[left.property.name="outerHTML"]', 'outerHTML está prohibido.'],
  ['CallExpression[callee.name="eval"]', 'eval está prohibido.'],
  ['NewExpression[callee.name="Function"]', 'new Function está prohibido.'],
  ['CallExpression[callee.name="parseFloat"]', 'parseFloat no se usa con dinero.'],
  ['CallExpression[callee.property.name="toFixed"]', 'toFixed no se usa con dinero.'],
  ['Literal[value=/popLayout/]', 'AnimatePresence popLayout inyecta <style>: prohibido.'],
  ['Literal[value=/^https?:\\/\\//]', 'URL externa: prohibida (CSP default-src self).'],
].map(([selector, message]) => ({ selector, message }));

export default tseslint.config(
  { ignores: ['dist', 'node_modules', 'coverage', 'src/api/esquema.gen.ts'] },
  js.configs.recommended,
  ...tseslint.configs.strict,
  {
    files: ['**/*.{ts,tsx}'],
    languageOptions: { globals: { ...globals.browser } },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'no-restricted-syntax': ['error', ...prohibidos],
    },
  },
  {
    files: ['public/**/*.js'],
    languageOptions: { sourceType: 'script', globals: { ...globals.browser } },
  },
  {
    files: ['vite.config.ts', 'vite.muestra.config.ts', 'presupuesto-tamano.ts', 'eslint.config.js', 'scripts/**/*.mjs'],
    languageOptions: { globals: { ...globals.node } },
  },
  {
    // Las pruebas pueden nombrar lo prohibido para comprobarlo.
    files: ['**/*.test.{ts,tsx}', 'presupuesto-tamano.ts'],
    rules: { 'no-restricted-syntax': 'off' },
  },
);
