import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  base: '/',
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules')) {
            return 'vendor-react';
          }
          if (id.includes('/pages/LandingPage')) {
            return 'page-landing';
          }
          if (
            id.includes('/pages/PublicBracketPage') ||
            id.includes('/components/VisualBracket') ||
            id.includes('/components/PlayerHoverCard')
          ) {
            return 'page-bracket';
          }
          if (
            id.includes('/pages/DashboardPage') ||
            id.includes('/components/MatchManager') ||
            id.includes('/components/DiscordPreview') ||
            id.includes('/components/GuildSettingsPanel')
          ) {
            return 'page-dashboard';
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8090',
        changeOrigin: true,
      },
    },
  },
});
