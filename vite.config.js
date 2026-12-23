import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
  base: process.env.GITHUB_ACTIONS ? '/D-rockin/' : '/',
  plugins: [react()],
  server: { host: '0.0.0.0', proxy: { '/api': 'http://localhost:8000', '/outputs': 'http://localhost:8000' } },
  build: { outDir: 'static', emptyOutDir: false }
});