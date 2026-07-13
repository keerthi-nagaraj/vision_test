import { defineConfig } from 'vite'
import { sveltekit } from '@sveltejs/kit/vite'

export default defineConfig({
  plugins: [sveltekit()],
  server: {
    proxy: {
      '/mcp': {
        target: 'http://localhost:8000',
        changeOrigin: true
      }
    }
  }
})
