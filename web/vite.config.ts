import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === 'build' ? '/ArchBoard/app/' : '/',
  build: {
    outDir: '../docs/app',
    emptyOutDir: true,
    sourcemap: false,
  },
}));
