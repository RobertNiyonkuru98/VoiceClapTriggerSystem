import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Tokens, font and icons are shared with the home device in ../design.
  server: { fs: { allow: ['.', '../design'] } },
})
