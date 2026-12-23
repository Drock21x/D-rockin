import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
  // GitHub Pages hosts the site under /D-rockin/. Android and Render use the root path.
  base: process.env.GITHUB_PAGES === 'true' ? '/D-rockin/' : '/',
  plugins: [react()],
  server: { host: '0.0.0.0', proxy: { '/api': 'http://localhost:8000', '/outputs': 'http://localhost:8000' } },
  build: { outDir: 'static', emptyOutDir: false }
});