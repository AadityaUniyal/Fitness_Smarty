import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import path from 'node:path';

export default defineConfig({
  plugins: [react() as any], // vite and vitest ship different plugin types
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    // UI tests on a busy laptop can take several seconds; the 5 s default made them fail at random.
    testTimeout: 15_000,
  },
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
});
