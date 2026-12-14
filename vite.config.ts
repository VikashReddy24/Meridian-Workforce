import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import fs from 'fs';
import path from 'path';
import {defineConfig} from 'vite';

export default defineConfig(({mode}) => {
  const isDev = mode === 'development';
  const djangoDevTarget = process.env.VITE_DJANGO_URL || 'http://127.0.0.1:8000';

  return {
    plugins: [
      react(),
      tailwindcss(),
      // Copies src/assets into dist/ so root-relative URLs like
      // "/src/assets/images/..." still resolve in production builds. Do not remove.
      {
        name: 'copy-unbundled-src-assets',
        apply: 'build',
        closeBundle(error?: Error): void {
          if (error) {
            return;
          }
          const distDir = path.resolve(__dirname, 'dist');
          const srcAssets = path.resolve(__dirname, 'src/assets');
          const distAssets = path.resolve(distDir, 'src/assets');
          if (fs.existsSync(distDir) && fs.existsSync(srcAssets)) {
            fs.cpSync(srcAssets, distAssets, {recursive: true, force: true});
          }
        },
      },
    ],
    resolve: {
      alias: {
        '@': path.resolve(__dirname, '.'),
      },
    },
    server: {
      allowedHosts: ['meridian-workforce-enterprise.ai.studio', '.run.app'],
      // HMR is disabled in AI Studio via DISABLE_HMR env var.
      // Do not modify—file watching is disabled to prevent flickering during agent edits.
      hmr: process.env.DISABLE_HMR !== 'true',
      // Disable file watching when DISABLE_HMR is true to save CPU during agent edits.
      watch: process.env.DISABLE_HMR === 'true' ? null : {},
      // Dev-only proxy when VITE_API_BASE_URL is blank and Django runs locally on :8000.
      // Production builds use VITE_API_BASE_URL directly with zero Vite proxy dependency.
      proxy: isDev
        ? {
            '/api': {
              target: djangoDevTarget,
              changeOrigin: !/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/i.test(djangoDevTarget),
            },
            '/media': {
              target: djangoDevTarget,
              changeOrigin: !/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/i.test(djangoDevTarget),
            },
            '/reports/export': {
              target: djangoDevTarget,
              changeOrigin: !/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/i.test(djangoDevTarget),
            },
          }
        : undefined,
    },
  };
});
