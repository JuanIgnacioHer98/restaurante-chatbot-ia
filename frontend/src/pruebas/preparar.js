// Se ejecuta antes de cada archivo de pruebas.
import '@testing-library/jest-dom/vitest' // añade comprobaciones como toBeVisible() o toHaveFocus()
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Vitest no limpia solo el DOM entre pruebas (Jest sí): lo hacemos nosotros.
afterEach(() => cleanup())
