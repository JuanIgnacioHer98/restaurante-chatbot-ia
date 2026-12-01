// PRUEBAS DE INTEGRACIÓN: la web real contra la API real (sin simular ninguna respuesta).
//
// Detectan lo que las pruebas con API simulada no pueden: que la web y el backend sigan
// "entendiéndose" (nombres de campos, filtros, errores). Si cambias la API y olvidas
// la web, fallan aquí.
//
// Necesitan el servidor de pruebas encendido, y se saltan solas si no lo está:
//   Terminal 1 (raíz del proyecto):   python scripts/servidor_de_pruebas.py
//   Terminal 2 (carpeta frontend):    $env:API_REAL=1; npm test        (PowerShell)
//                                      API_REAL=1 npm test              (Linux / Mac)
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'

// Estas pruebas hablan con un servidor de verdad y encadenan varios mensajes: en un equipo
// lento o en un runner de CI cargado pueden pasar de los 5 segundos que Vitest da por defecto.
vi.setConfig({ testTimeout: 30_000 })

const API = 'http://localhost:8000'
const ESPERA = { timeout: 8000 }
const REAL = process.env.API_REAL === '1'

const marcar = (nombre) => screen.getByRole('checkbox', { name: nombre })
const aplicar = (usuario) => usuario.click(screen.getByRole('button', { name: 'Aplicar restricciones' }))
const abrirChat = (usuario) => usuario.click(screen.getByRole('button', { name: 'Preguntar al asistente' }))
const campo = () => screen.getByLabelText('Escribe tu mensaje')
const registro = () => screen.getByRole('log', { name: 'Conversación' })
const enviar = (usuario, texto) => usuario.type(campo(), `${texto}{Enter}`)
const esperarTarjetas = (n) =>
  vi.waitFor(() => expect(screen.queryAllByRole('article')).toHaveLength(n), ESPERA)
// La verdad la dice el propio backend: se le pregunta directamente cuántos platos hay.
const totalSegunApi = async (consulta) => (await (await fetch(`${API}/carta${consulta}`)).json()).total

afterEach(() => {
  vi.restoreAllMocks()
  window.history.replaceState(null, '', '/')
})

describe.skipIf(!REAL)('Web + API reales', () => {
  it('la carta se filtra de verdad: sin gluten no queda ningún plato con gluten', async () => {
    const usuario = userEvent.setup()
    render(<App />)
    await esperarTarjetas(await totalSegunApi(''))

    await usuario.click(marcar('Gluten'))
    await aplicar(usuario)
    const esperados = await totalSegunApi('?alergenos=gluten')
    expect(esperados).toBeGreaterThan(0)
    expect(esperados).toBeLessThan(await totalSegunApi(''))
    await esperarTarjetas(esperados)
    for (const tarjeta of screen.getAllByRole('article')) {
      expect(tarjeta.textContent).not.toMatch(/Alérgenos:[^·]*gluten/i)
    }
    expect(screen.getByText(/Mostrando solo los platos compatibles/)).toHaveTextContent('(sin gluten)')
  })

  it('dieta y precio también filtran, y «Quitar todas» devuelve la carta completa', async () => {
    const usuario = userEvent.setup()
    render(<App />)
    await esperarTarjetas(await totalSegunApi(''))

    await usuario.click(screen.getByRole('radio', { name: 'Vegana' }))
    await usuario.type(screen.getByLabelText('Precio máximo por plato (€)'), '6')
    await aplicar(usuario)
    await esperarTarjetas(await totalSegunApi('?dieta=vegano&precio_max=6'))
    for (const tarjeta of screen.getAllByRole('article')) {
      expect(within(tarjeta).getByText('Vegano')).toBeInTheDocument()
      const precio = tarjeta.querySelector('.plato__precio').textContent.replace(/[^\d,]/g, '').replace(',', '.')
      expect(Number(precio)).toBeLessThanOrEqual(6)
    }

    await usuario.click(screen.getByRole('button', { name: 'Quitar todas' }))
    await esperarTarjetas(await totalSegunApi(''))
  })

  it('el chat responde sin modelo: horario, listado de una categoría y ficha de un plato', async () => {
    const usuario = userEvent.setup()
    render(<App />)
    await abrirChat(usuario)

    await enviar(usuario, '¿Qué horario tenéis?')
    await screen.findByText(/Estamos abiertos todos los días de 13:00 a 16:00/, {}, ESPERA)

    await enviar(usuario, '¿Qué pastas tenéis?')
    await screen.findByText(/Las pastas que tenemos/, {}, ESPERA)
    const lista = (await screen.findAllByRole('list', { name: 'Platos mencionados' }))[0]
    const platos = [...lista.querySelectorAll(':scope > li')]
    expect(platos).toHaveLength(3)
    expect(platos[0]).toHaveTextContent('Ñoquis de patata con salsa de tomate')
    expect(platos[0]).toHaveTextContent(/11,50\s€/)
    expect(platos[0]).toHaveTextContent('Alérgenos: gluten, huevos')   // con tildes, tal como las manda la API

    await enviar(usuario, '¿Qué incluye la parrillada para dos personas?')
    await screen.findByText(/Ingredientes: chorizo de cerdo/, {}, ESPERA)
    expect(registro()).toHaveTextContent('Alérgenos: sulfitos')
  })

  it('el chat respeta las restricciones: pastas excluidas, postres filtrados y aviso en la ficha', async () => {
    const usuario = userEvent.setup()
    render(<App />)
    await usuario.click(marcar('Gluten'))
    await aplicar(usuario)
    await abrirChat(usuario)
    expect(screen.getByRole('dialog')).toHaveTextContent('Restricciones: sin gluten')

    await enviar(usuario, '¿Qué pastas tenéis?')
    await screen.findByText(/Las pastas no son compatibles con tus restricciones \(contienen gluten\)/, {}, ESPERA)
    expect(registro().textContent).not.toMatch(/Las pastas que tenemos/)

    await enviar(usuario, '¿Qué postres hay?')
    await screen.findByText(/Los postres que tenemos/, {}, ESPERA)
    const lista = (await screen.findAllByRole('list', { name: 'Platos mencionados' })).at(-1)
    const nombres = [...lista.querySelectorAll(':scope > li strong')].map((s) => s.textContent)
    expect(nombres).toEqual(['Flan casero con dulce de leche y nata', 'Sorbete de limón'])

    // Con alergias marcadas, TANTO el listado de postres COMO la ficha llevan el aviso: se espera
    // a la ficha (lo único exclusivo de su respuesta) y se mira el aviso de ESE mensaje.
    await enviar(usuario, '¿Qué incluye la parrillada para dos personas?')
    await screen.findByText(/Ingredientes: chorizo de cerdo/, {}, ESPERA)
    const respuestas = registro().querySelectorAll('.mensaje--asistente')
    expect(respuestas[respuestas.length - 1].querySelector('.mensaje__aviso')).toHaveTextContent(
      'Confirma siempre los alérgenos con el personal',
    )
  })

  it('cambiar las restricciones a mitad de conversación empieza un chat nuevo con el filtro nuevo', async () => {
    const usuario = userEvent.setup()
    render(<App />)
    await abrirChat(usuario)
    await enviar(usuario, '¿Qué pastas tenéis?')
    await screen.findByText(/Las pastas que tenemos/, {}, ESPERA)

    await usuario.click(marcar('Lácteos'))
    await aplicar(usuario)
    expect(registro()).not.toHaveTextContent('Las pastas que tenemos')
    await enviar(usuario, '¿Qué lleva la provoleta?')
    await screen.findByText(/Ojo: contiene lácteos, que tienes entre tus restricciones/, {}, ESPERA)
  })

  it('si el modelo no está disponible, el 503 real llega como un mensaje claro y se puede reintentar', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const usuario = userEvent.setup()
    render(<App />)
    await abrirChat(usuario)

    await enviar(usuario, 'algo rico de postre') // necesita el modelo, que en el servidor de pruebas está apagado
    const alerta = await screen.findByRole('alert', {}, ESPERA)
    expect(alerta).toHaveTextContent('El asistente no está disponible ahora mismo')
    expect(alerta).not.toHaveTextContent(/modelo apagado|ConnectionError|Traceback/i) // sin detalles internos

    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByRole('alert', {}, ESPERA)).toHaveTextContent('El asistente no está disponible')
    expect(registro().querySelectorAll('.mensaje--usuario')).toHaveLength(1) // sin duplicar la burbuja
  })
})
