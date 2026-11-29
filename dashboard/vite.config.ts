import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173 },
  test: {
    // npm run coverage fails under these floors. Raise them when the tests cover more; do not lower them.
    coverage: {
      provider: 'v8',
      include: ['src/**'],
      exclude: ['src/**/*.test.*', 'src/test/**'],
      reporter: ['text-summary', 'text'],
      thresholds: { lines: 49, statements: 47, functions: 40, branches: 37 },
    },
  },
});
