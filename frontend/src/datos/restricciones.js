import { euros } from './formato.js'

// Los 14 alérgenos de declaración obligatoria en la UE. "clave" es el nombre que usa la API.
export const ALERGENOS = [
  { clave: 'gluten', etiqueta: 'Gluten' },
  { clave: 'crustaceos', etiqueta: 'Crustáceos' },
  { clave: 'huevos', etiqueta: 'Huevos' },
  { clave: 'pescado', etiqueta: 'Pescado' },
  { clave: 'cacahuetes', etiqueta: 'Cacahuetes' },
  { clave: 'soja', etiqueta: 'Soja' },
  { clave: 'lacteos', etiqueta: 'Lácteos' },
  { clave: 'frutos_de_cascara', etiqueta: 'Frutos de cáscara' },
  { clave: 'apio', etiqueta: 'Apio' },
  { clave: 'mostaza', etiqueta: 'Mostaza' },
  { clave: 'sesamo', etiqueta: 'Sésamo' },
  { clave: 'sulfitos', etiqueta: 'Sulfitos' },
  { clave: 'altramuces', etiqueta: 'Altramuces' },
  { clave: 'moluscos', etiqueta: 'Moluscos' },
]

export const DIETAS = [
  { valor: '', etiqueta: 'Sin dieta especial' },
  { valor: 'vegetariano', etiqueta: 'Vegetariana' },
  { valor: 'vegano', etiqueta: 'Vegana' },
]

// Las restricciones tienen la misma forma que espera la API: POST /sesiones y GET /carta.
export const SIN_RESTRICCIONES = { alergenos: [], dieta: '', precio_max: null }

const NOMBRE_ALERGENO = Object.fromEntries(ALERGENOS.map((a) => [a.clave, a.etiqueta.toLowerCase()]))
const NOMBRE_DIETA = { vegetariano: 'dieta vegetariana', vegano: 'dieta vegana' }

export function hayRestricciones(restricciones) {
  return (
    restricciones.alergenos.length > 0 || restricciones.dieta !== '' || restricciones.precio_max !== null
  )
}

// "sin gluten, lácteos · dieta vegana · hasta 15,00 €"  (o "ninguna")
export function resumenRestricciones(restricciones) {
  const partes = []
  if (restricciones.alergenos.length > 0) {
    partes.push('sin ' + restricciones.alergenos.map((a) => NOMBRE_ALERGENO[a] ?? a).join(', '))
  }
  if (restricciones.dieta) partes.push(NOMBRE_DIETA[restricciones.dieta] ?? restricciones.dieta)
  if (restricciones.precio_max !== null) partes.push(`hasta ${euros.format(restricciones.precio_max)}`)
  return partes.length > 0 ? partes.join(' · ') : 'ninguna'
}

// Un texto que cambia si y solo si cambian las restricciones (da igual el orden de los alérgenos).
// App lo usa como "key" para reiniciar la carta y el chat cuando el cliente las cambia.
export function claveRestricciones(restricciones) {
  return JSON.stringify({
    alergenos: [...restricciones.alergenos].sort(),
    dieta: restricciones.dieta,
    precio_max: restricciones.precio_max,
  })
}
