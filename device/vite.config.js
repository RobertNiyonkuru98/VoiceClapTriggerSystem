import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  base: './',
  // the tokens, font and icons live in ../design
  server: { host: '127.0.0.1', port: 5174, fs: { allow: ['..'] } },
  preview: { host: '127.0.0.1', port: 5174 },
})
