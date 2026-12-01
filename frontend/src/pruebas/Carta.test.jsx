import { StrictMode } from 'react'
import { render, screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Carta from '../componentes/Carta.jsx'

const base = { alergenos: [], alergenos_texto: [], vegetariano: false, vegano: false,
  sin_gluten: false, picante: 0, tiempo_preparacion_min: 15, porcion: 'media', personas: 1,
  ingredientes: [], ideal_para: [] }
const PLATOS = [
  { ...base, id: 'ent-04', nombre: 'Provoleta a la parrilla', categoria: 'entrante', precio: 9.5,
    descripcion: 'Queso gratinado.', alergenos: ['lacteos'], alergenos_texto: ['lácteos'],
    vegetariano: true, sin_gluten: true, porcion: 'para compartir' },
  { ...base, id: 'par-06', nombre: 'Parrillada para dos personas', categoria: 'parrilla', precio: 46,
    descripcion: 'Surtido de la parrilla.', alergenos: ['sulfitos'], alergenos_texto: ['sulfitos'],
    sin_gluten: true, picante: 1 },
  { ...base, id: 'veg-01', nombre: 'Berenjenas asadas', categoria: 'vegetariano', precio: 10.5,
    descripcion: 'Con tomate.', vegetariano: true, vegano: true, sin_gluten: true },
  { ...base, id: 'pos-03', nombre: 'Sorbete de limón', categoria: 'postre', precio: 4.5,
    descripcion: 'Fresco.', vegetariano: true, vegano: true, sin_gluten: true },
]
const ok = (platos = PLATOS) => ({ ok: true, status: 200, json: async () => ({ total: platos.length, platos }) })

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('Carta (API simulada)', () => {
  it('muestra «Cargando» y luego las tarjetas', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok()))
    render(<Carta />)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando la carta')
    expect(await screen.findAllByRole('article')).toHaveLength(4)
    expect(screen.queryByRole('status')).toBeNull()
    expect(fetch).toHaveBeenCalledWith('http://localhost:8000/carta', expect.anything())
  })

  it('formatea el precio en euros, con coma', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok()))
    render(<Carta />)
    const tarjeta = (await screen.findByRole('heading', { name: 'Parrillada para dos personas' })).closest('article')
    expect(tarjeta).toHaveTextContent(/46,00\s€/)
  })

  it('muestra las etiquetas y los alérgenos de cada plato', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok()))
    render(<Carta />)
    const prov = (await screen.findByRole('heading', { name: 'Provoleta a la parrilla' })).closest('article')
    expect(within(prov).getByText('Vegetariano')).toBeInTheDocument()
    expect(within(prov).getByText('Sin gluten')).toBeInTheDocument()
    expect(prov).toHaveTextContent('Alérgenos: lácteos')
    const parr = screen.getByRole('heading', { name: 'Parrillada para dos personas' }).closest('article')
    expect(within(parr).getByText('Picante suave')).toBeInTheDocument()
    const sorbete = screen.getByRole('heading', { name: 'Sorbete de limón' }).closest('article')
    expect(within(sorbete).getByText('Vegano')).toBeInTheDocument()
    expect(within(sorbete).queryByText('Vegetariano')).toBeNull()    // vegano no repite vegetariano
    expect(sorbete).toHaveTextContent('Alérgenos: ninguno')
  })

  it('filtra por categoría y actualiza el recuento', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok()))
    const usuario = userEvent.setup()
    render(<Carta />)
    await screen.findAllByRole('article')
    expect(screen.getByText('4 platos')).toBeInTheDocument()
    const botonPostres = screen.getByRole('button', { name: 'Postres' })
    await usuario.click(botonPostres)
    expect(botonPostres).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Todas' })).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getAllByRole('article')).toHaveLength(1)
    expect(screen.getByText('1 plato')).toBeInTheDocument()
    await usuario.click(screen.getByRole('button', { name: 'Todas' }))
    expect(screen.getAllByRole('article')).toHaveLength(4)
  })

  it('los botones de filtro salen en el orden de la carta, sin repetirse', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(ok()))
    render(<Carta />)
    await screen.findAllByRole('article')
    const grupo = screen.getByRole('group', { name: 'Filtrar por tipo de plato' })
    expect(within(grupo).getAllByRole('button').map((b) => b.textContent))
      .toEqual(['Todas', 'Entrantes', 'Parrilla', 'Vegetariano', 'Postres'])
  })

  it('si la API no responde muestra un error y permite reintentar', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const fallo = vi.fn().mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValue(ok())
    vi.stubGlobal('fetch', fallo)
    const usuario = userEvent.setup()
    render(<Carta />)
    expect(await screen.findByRole('alert')).toHaveTextContent('No hemos podido cargar la carta')
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findAllByRole('article')).toHaveLength(4)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(fallo).toHaveBeenCalledTimes(2)
  })

  it('un error HTTP (500) también se trata como fallo', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({}) }))
    render(<Carta />)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })

  it('en StrictMode (doble efecto) cancela la primera petición sin mostrar error', async () => {
    const consola = vi.spyOn(console, 'error').mockImplementation(() => {})
    const llamadas = []
    vi.stubGlobal('fetch', vi.fn((url, { signal }) => new Promise((resolve, reject) => {
      llamadas.push(signal)
      signal.addEventListener('abort', () => reject(new DOMException('cancelada', 'AbortError')))
      setTimeout(() => resolve(ok()), 5)
    })))
    render(<StrictMode><Carta /></StrictMode>)
    expect(await screen.findAllByRole('article')).toHaveLength(4)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(llamadas.length).toBe(2)
    expect(llamadas[0].aborted).toBe(true)
    expect(llamadas[1].aborted).toBe(false)
    // La cancelación NO es un fallo: no debe haberse registrado ningún error en ningún momento.
    expect(consola).not.toHaveBeenCalled()
  })

  it('no pide la carta de nuevo al desmontar y cancela la petición pendiente', async () => {
    let senal
    vi.stubGlobal('fetch', vi.fn((url, { signal }) => { senal = signal; return new Promise(() => {}) }))
    const { unmount } = render(<Carta />)
    await waitFor(() => expect(senal).toBeDefined())
    unmount()
    expect(senal.aborted).toBe(true)
  })
})
