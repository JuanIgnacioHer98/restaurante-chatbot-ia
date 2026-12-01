import { describe, expect, it } from 'vitest'
import { ALERGENOS, SIN_RESTRICCIONES, claveRestricciones, hayRestricciones, resumenRestricciones } from '../datos/restricciones.js'

describe('datos/restricciones', () => {
  it('tiene los 14 alérgenos de la UE, con las mismas claves que la API', () => {
    expect(ALERGENOS.map((a) => a.clave).sort()).toEqual(
      ['altramuces', 'apio', 'cacahuetes', 'crustaceos', 'frutos_de_cascara', 'gluten', 'huevos',
       'lacteos', 'moluscos', 'mostaza', 'pescado', 'sesamo', 'soja', 'sulfitos'])
  })
  it('hayRestricciones', () => {
    expect(hayRestricciones(SIN_RESTRICCIONES)).toBe(false)
    expect(hayRestricciones({ alergenos: ['gluten'], dieta: '', precio_max: null })).toBe(true)
    expect(hayRestricciones({ alergenos: [], dieta: 'vegano', precio_max: null })).toBe(true)
    expect(hayRestricciones({ alergenos: [], dieta: '', precio_max: 10 })).toBe(true)
  })
  it('resumenRestricciones se lee como una frase', () => {
    expect(resumenRestricciones(SIN_RESTRICCIONES)).toBe('ninguna')
    expect(resumenRestricciones({ alergenos: ['gluten', 'frutos_de_cascara'], dieta: '', precio_max: null })).toBe('sin gluten, frutos de cáscara')
    expect(resumenRestricciones({ alergenos: ['lacteos'], dieta: 'vegano', precio_max: 15 })).toMatch(/^sin lácteos · dieta vegana · hasta 15,00\s€$/)
  })
  it('claveRestricciones: igual para las mismas restricciones (da igual el orden), distinta si cambian', () => {
    const a = { alergenos: ['gluten', 'lacteos'], dieta: '', precio_max: null }
    expect(claveRestricciones({ ...a, alergenos: ['lacteos', 'gluten'] })).toBe(claveRestricciones(a))
    expect(claveRestricciones({ ...a, dieta: 'vegano' })).not.toBe(claveRestricciones(a))
    expect(claveRestricciones({ ...a, precio_max: 10 })).not.toBe(claveRestricciones(a))
    expect(claveRestricciones({ ...a, alergenos: ['gluten'] })).not.toBe(claveRestricciones(a))
  })
})
