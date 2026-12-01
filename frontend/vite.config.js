import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Configuración de las pruebas (Vitest)
  test: {
    environment: 'jsdom', // un navegador simulado, para poder dibujar los componentes
    setupFiles: './src/pruebas/preparar.js',
    include: ['src/**/*.test.{js,jsx}'],
  },
})
