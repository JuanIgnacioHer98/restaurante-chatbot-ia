import { act, render, renderHook, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ChatWidget from '../componentes/chat/ChatWidget.jsx'
import { useChat } from '../hooks/useChat.js'
import { json } from './ayudas.js'

const SESION = 'a1'.repeat(16)
const SESION_2 = 'b2'.repeat(16)
const GLUTEN = { alergenos: ['gluten'], dieta: '', precio_max: null }

const sesionOk = (id = SESION) => json({ sesion_id: id, restricciones: 'Restricciones activas: ninguna.' }, 201)
const chatOk = (texto, extra = {}) =>
  json({ tipo: 'recomendacion', texto, platos: [], categorias_excluidas: [], aviso_alergenos: false, aviso: null, restricciones: 'x', ...extra })
const fallo = (estado, detail) => json(detail === undefined ? {} : { detail }, estado)
const caida = (error) => ({ __rechazo: error })   // la petición NO llega a responder (red, tiempo agotado...)

// Simula la API: cada ruta tiene una cola de respuestas que se consumen en orden.
// Una respuesta puede ser caida(error) (fallo de red) o una función que devuelve una promesa.
function simular({ sesiones = [], chat = [] }) {
  const colas = { '/sesiones': [...sesiones], '/chat': [...chat] }
  const mock = vi.fn(async (url) => {
    const ruta = new URL(url).pathname
    const siguiente = colas[ruta]?.shift()
    if (siguiente === undefined) throw new Error(`Llamada inesperada a ${ruta}`)
    if (siguiente?.__rechazo) throw siguiente.__rechazo
    if (typeof siguiente === 'function') return siguiente()
    return siguiente
  })
  vi.stubGlobal('fetch', mock)
  return mock
}
const llamadas = (mock) =>
  mock.mock.calls.map(([url, opciones]) => ({
    ruta: new URL(url).pathname,
    metodo: opciones?.method,
    cuerpo: opciones?.body ? JSON.parse(opciones.body) : undefined,
  }))
const rutas = (mock) => llamadas(mock).map((l) => l.ruta)

function Prueba({ inicial = true, restricciones }) {
  const [abierto, setAbierto] = useState(inicial)
  return <ChatWidget abierto={abierto} alCambiar={setAbierto} restricciones={restricciones} />
}
function preparar(props) {
  const usuario = userEvent.setup()
  render(<Prueba {...props} />)
  return usuario
}
const campo = () => screen.getByLabelText('Escribe tu mensaje')
const registro = () => screen.getByRole('log', { name: 'Conversación' })
const enviar = (usuario, texto) => usuario.type(campo(), `${texto}{Enter}`)
const textos = (autor) => [...registro().querySelectorAll(`.mensaje--${autor} .mensaje__texto`)].map((p) => p.textContent)
const lanzador = () => screen.getByRole('button', { name: /^Asistente$/ })
const silenciar = () => vi.spyOn(console, 'error').mockImplementation(() => {})

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); vi.useRealTimers() })

describe('Ventana del chat', () => {
  it('empieza cerrada; el botón la abre y la cierra', async () => {
    const usuario = preparar({ inicial: false })
    const panel = screen.getByRole('dialog', { hidden: true })
    expect(panel).not.toBeVisible()
    expect(lanzador()).toHaveAttribute('aria-expanded', 'false')
    await usuario.click(lanzador())
    expect(panel).toBeVisible()
    expect(campo()).toHaveFocus()
    await usuario.click(lanzador())
    expect(panel).not.toBeVisible()
  })

  it('Escape y la X cierran el chat y devuelven el foco al botón', async () => {
    const usuario = preparar()
    await usuario.click(campo())          // ya no se enfoca solo al crearse abierto: se entra al chat
    await usuario.keyboard('{Escape}')
    expect(screen.getByRole('dialog', { hidden: true })).not.toBeVisible()
    expect(lanzador()).toHaveFocus()
    await usuario.click(lanzador())
    await usuario.click(screen.getByRole('button', { name: 'Cerrar el asistente' }))
    expect(screen.getByRole('dialog', { hidden: true })).not.toBeVisible()
    expect(lanzador()).toHaveFocus()
  })

  it('muestra la bienvenida y las sugerencias; el campo tiene etiqueta y límite de 500', () => {
    preparar()
    expect(registro()).toHaveAttribute('aria-live', 'polite')
    expect(registro()).toHaveTextContent('Soy el asistente de Brasas del Plata')
    for (const s of ['¿Qué pastas tenéis?', '¿Qué horario tenéis?', 'Quiero algo contundente'])
      expect(screen.getByRole('button', { name: s })).toBeInTheDocument()
    expect(campo()).toHaveAttribute('maxlength', '500')
  })

  it('Enviar está desactivado con el campo vacío o con solo espacios', async () => {
    const usuario = preparar()
    const boton = screen.getByRole('button', { name: 'Enviar' })
    expect(boton).toBeDisabled()
    await usuario.type(campo(), '   ')
    expect(boton).toBeDisabled()
    await usuario.type(campo(), 'hola')
    expect(boton).toBeEnabled()
  })
})

describe('Conexión con la API', () => {
  it('la primera vez crea la sesión y envía el mensaje; después reutiliza la sesión', async () => {
    const api = simular({ sesiones: [sesionOk()], chat: [chatOk('Hola uno'), chatOk('Hola dos')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    await screen.findByText('Hola uno')
    await enviar(usuario, 'otra cosa')
    await screen.findByText('Hola dos')

    expect(rutas(api)).toEqual(['/sesiones', '/chat', '/chat'])
    const [crear, c1, c2] = llamadas(api)
    expect(crear).toMatchObject({ metodo: 'POST', cuerpo: { alergenos: [], dieta: '', precio_max: null } })
    expect(c1.cuerpo).toEqual({ sesion_id: SESION, mensaje: 'hola' })
    expect(c2.cuerpo).toEqual({ sesion_id: SESION, mensaje: 'otra cosa' })
    expect(api.mock.calls[1][1].headers['Content-Type']).toBe('application/json')
    expect(api.mock.calls[1][1].signal).toBeInstanceOf(AbortSignal)   // con tiempo máximo de espera
    expect(textos('usuario')).toEqual(['hola', 'otra cosa'])
  })

  it('vacía el campo, muestra «escribiendo» y lo quita cuando llega la respuesta', async () => {
    let responder
    simular({ sesiones: [sesionOk()], chat: [() => new Promise((r) => { responder = () => r(chatOk('Hecho')) })] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(campo()).toHaveValue('')
    expect(await screen.findByRole('status')).toHaveTextContent('escribiendo')
    await act(async () => responder())
    await screen.findByText('Hecho')
    expect(screen.queryByRole('status')).toBeNull()
  })

  it('mientras responde no se puede enviar otro mensaje (ni con botón ni con Enter)', async () => {
    let responder
    const api = simular({ sesiones: [sesionOk()], chat: [() => new Promise((r) => { responder = () => r(chatOk('Hecho')) })] })
    const usuario = preparar()
    await enviar(usuario, 'primero')
    await usuario.type(campo(), 'segundo')
    expect(screen.getByRole('button', { name: 'Enviar' })).toBeDisabled()
    await usuario.type(campo(), '{Enter}')
    expect(campo()).toHaveValue('segundo')
    expect(rutas(api).filter((r) => r === '/chat')).toHaveLength(1)
    await act(async () => responder())
    await screen.findByText('Hecho')
    expect(screen.getByRole('button', { name: 'Enviar' })).toBeEnabled()
  })

  it('una sugerencia se envía como mensaje y las sugerencias desaparecen', async () => {
    const api = simular({ sesiones: [sesionOk()], chat: [chatOk('Estas son las pastas')] })
    const usuario = preparar()
    await usuario.click(screen.getByRole('button', { name: '¿Qué pastas tenéis?' }))
    await screen.findByText('Estas son las pastas')
    expect(llamadas(api)[1].cuerpo.mensaje).toBe('¿Qué pastas tenéis?')
    expect(screen.queryByRole('button', { name: 'Quiero algo contundente' })).toBeNull()
  })

  it('recorta los espacios del mensaje y no envía mensajes vacíos', async () => {
    const api = simular({ sesiones: [sesionOk()], chat: [chatOk('ok')] })
    const usuario = preparar()
    await usuario.type(campo(), '   {Enter}')
    expect(api).not.toHaveBeenCalled()
    await enviar(usuario, '  hola  ')
    await screen.findByText('ok')
    expect(textos('usuario')).toEqual(['hola'])
    expect(llamadas(api)[1].cuerpo.mensaje).toBe('hola')
  })

  it('muestra los platos recomendados con precio, etiquetas y alérgenos, y el aviso', async () => {
    const plato = { id: 'ent-04', nombre: 'Provoleta a la parrilla', categoria: 'entrante', precio: 9.5,
      descripcion: 'Queso.', ingredientes: [], alergenos: ['lacteos'], alergenos_texto: ['lácteos'],
      vegetariano: true, vegano: false, sin_gluten: true, picante: 0, tiempo_preparacion_min: 10,
      porcion: 'para compartir', personas: 2, ideal_para: [] }
    const sorbete = { ...plato, id: 'pos-03', nombre: 'Sorbete de limón', precio: 4.5, alergenos: [],
      alergenos_texto: [], vegano: true }
    simular({ sesiones: [sesionOk()], chat: [chatOk('Te recomiendo la provoleta.', {
      platos: [plato, sorbete], aviso_alergenos: true, aviso: 'Confirma siempre los alérgenos con el personal del restaurante.' })] })
    const usuario = preparar()
    await enviar(usuario, 'algo para compartir')
    const lista = await screen.findByRole('list', { name: 'Platos mencionados' })
    const [a, b] = lista.querySelectorAll(':scope > li')   // solo los platos, no las etiquetas anidadas
    expect(lista.querySelectorAll(':scope > li')).toHaveLength(2)
    expect(a).toHaveTextContent('Provoleta a la parrilla')
    expect(a).toHaveTextContent(/9,50\s€/)
    expect(within(a).getByText('Vegetariano')).toBeInTheDocument()
    expect(within(a).getByText('Sin gluten')).toBeInTheDocument()
    expect(a).toHaveTextContent('Alérgenos: lácteos')
    expect(b).toHaveTextContent('Alérgenos: ninguno')
    expect(within(b).getByText('Vegano')).toBeInTheDocument()
    expect(registro()).toHaveTextContent('Confirma siempre los alérgenos con el personal del restaurante.')
  })

  it('convierte **negrita** en <strong> y deja tal cual los asteriscos sin cerrar', async () => {
    simular({ sesiones: [sesionOk()], chat: [chatOk('Prueba la **parrillada** hoy'), chatOk('Esto **no cierra')] })
    const usuario = preparar()
    await enviar(usuario, 'uno')
    const fuerte = await screen.findByText('parrillada')
    expect(fuerte.tagName).toBe('STRONG')
    await enviar(usuario, 'dos')
    await screen.findByText('Esto **no cierra')
  })

  it('lo que escriba el modelo se muestra como texto: no se interpreta como HTML', async () => {
    simular({ sesiones: [sesionOk()], chat: [chatOk('<img src=x onerror="alert(1)"> <b>hola</b>')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    await screen.findByText(/<img src=x/)
    expect(registro().querySelector('img')).toBeNull()
    expect(registro().querySelector('b')).toBeNull()
  })

  it('cada mensaje indica a los lectores de pantalla quién habla', async () => {
    simular({ sesiones: [sesionOk()], chat: [chatOk('Respuesta')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    await screen.findByText('Respuesta')
    const items = within(registro()).getAllByRole('listitem').map((li) => li.textContent)
    expect(items[0]).toMatch(/^Asistente: /)
    expect(items[1]).toMatch(/^Tú: hola/)
    expect(items[2]).toMatch(/^Asistente: Respuesta/)
  })

  it('la conversación se conserva al cerrar y volver a abrir', async () => {
    simular({ sesiones: [sesionOk()], chat: [chatOk('Respuesta')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    await screen.findByText('Respuesta')
    await usuario.click(lanzador())
    await usuario.click(lanzador())
    expect(textos('usuario')).toEqual(['hola'])
    expect(textos('asistente')).toContain('Respuesta')
  })
})

describe('Errores', () => {
  it('503: muestra el texto del servidor y Reintentar vuelve a pedirlo sin duplicar el mensaje', async () => {
    silenciar()
    const api = simular({ sesiones: [sesionOk()], chat: [fallo(503, 'El asistente no está disponible ahora mismo. Inténtalo de nuevo en unos segundos.'), chatOk('Ya estoy aquí')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('El asistente no está disponible ahora mismo')
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    await screen.findByText('Ya estoy aquí')
    expect(screen.queryByRole('alert')).toBeNull()
    expect(textos('usuario')).toEqual(['hola'])                       // la burbuja NO se duplicó
    expect(rutas(api)).toEqual(['/sesiones', '/chat', '/chat'])      // y la sesión se reutilizó
    expect(llamadas(api)[2].cuerpo.mensaje).toBe('hola')
  })

  it('sin conexión: mensaje claro y se puede reintentar', async () => {
    silenciar()
    simular({ sesiones: [caida(new TypeError('Failed to fetch')), sesionOk()], chat: [chatOk('Ya hay conexión')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('No he podido conectar con el asistente')
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    await screen.findByText('Ya hay conexión')
  })

  it('tiempo de espera agotado: mensaje específico', async () => {
    silenciar()
    simular({ sesiones: [sesionOk()], chat: [caida(new DOMException('The operation timed out.', 'TimeoutError'))] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('tardando demasiado')
  })

  it('422 y errores inesperados no enseñan detalles técnicos', async () => {
    silenciar()
    simular({ sesiones: [sesionOk()], chat: [fallo(422, [{ loc: ['body'], msg: 'raro' }]), fallo(500)] })
    const usuario = preparar()
    await enviar(usuario, 'uno')
    expect(await screen.findByRole('alert')).toHaveTextContent('No he podido procesar ese mensaje')
    expect(screen.getByRole('alert')).not.toHaveTextContent('raro')
    await enviar(usuario, 'dos')
    await screen.findByText(/error inesperado/)
  })

  it('429: muestra el motivo del límite y Reintentar vuelve a pedirlo sin duplicar el mensaje', async () => {
    silenciar()
    const api = simular({
      sesiones: [sesionOk()],
      chat: [fallo(429, 'Estás enviando mensajes demasiado rápido. Espera unos segundos e inténtalo de nuevo.'), chatOk('Ya puedo')],
    })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('demasiado rápido')
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    await screen.findByText('Ya puedo')
    expect(textos('usuario')).toEqual(['hola'])
    expect(rutas(api)).toEqual(['/sesiones', '/chat', '/chat'])
  })

  it('429 sin texto del servidor: usa un mensaje propio', async () => {
    silenciar()
    simular({ sesiones: [sesionOk()], chat: [fallo(429)] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('Espera unos segundos')
  })

  it('429 al crear la conversación: se avisa y Reintentar la crea de nuevo', async () => {
    silenciar()
    const api = simular({
      sesiones: [fallo(429, 'Has iniciado demasiadas conversaciones seguidas. Espera un poco e inténtalo de nuevo.'), sesionOk()],
      chat: [chatOk('Listo')],
    })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('demasiadas conversaciones')
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    await screen.findByText('Listo')
    expect(rutas(api)).toEqual(['/sesiones', '/sesiones', '/chat'])
  })

  it('si falla la creación de la sesión, Reintentar la vuelve a crear', async () => {
    silenciar()
    const api = simular({ sesiones: [fallo(503, 'Hay demasiadas conversaciones activas. Inténtalo de nuevo en unos minutos.'), sesionOk()], chat: [chatOk('Listo')] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('demasiadas conversaciones')
    await usuario.click(screen.getByRole('button', { name: 'Reintentar' }))
    await screen.findByText('Listo')
    expect(rutas(api)).toEqual(['/sesiones', '/sesiones', '/chat'])
  })

  it('escribir un mensaje nuevo hace desaparecer el error anterior', async () => {
    silenciar()
    simular({ sesiones: [sesionOk()], chat: [fallo(503), chatOk('Bien')] })
    const usuario = preparar()
    await enviar(usuario, 'uno')
    await screen.findByRole('alert')
    await enviar(usuario, 'dos')
    await screen.findByText('Bien')
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('Sesión caducada (404)', () => {
  it('crea otra con las MISMAS restricciones, avisa y reenvía el mensaje', async () => {
    const api = simular({ sesiones: [sesionOk(SESION), sesionOk(SESION_2)], chat: [fallo(404, 'Sesión no encontrada o caducada.'), chatOk('Respuesta tras recuperar')] })
    const usuario = preparar({ restricciones: GLUTEN })
    await enviar(usuario, 'quiero cenar')
    await screen.findByText('Respuesta tras recuperar')

    expect(rutas(api)).toEqual(['/sesiones', '/chat', '/sesiones', '/chat'])
    const [crear1, chat1, crear2, chat2] = llamadas(api)
    expect(crear1.cuerpo).toEqual(GLUTEN)
    expect(crear2.cuerpo).toEqual(GLUTEN)                  // ← la clave de seguridad: no se pierde el gluten
    expect(chat1.cuerpo.sesion_id).toBe(SESION)
    expect(chat2.cuerpo).toEqual({ sesion_id: SESION_2, mensaje: 'quiero cenar' })
    expect(textos('sistema')).toEqual([
      'Tendré en cuenta tus restricciones: sin gluten.',                      // aviso inicial (Paso 6)
      'La conversación había caducado. He empezado otra con tus mismas restricciones.',
    ])
    expect(textos('usuario')).toEqual(['quiero cenar'])    // sin duplicar
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('sigue usando la sesión nueva en los mensajes siguientes', async () => {
    const api = simular({ sesiones: [sesionOk(SESION), sesionOk(SESION_2)], chat: [fallo(404), chatOk('Uno'), chatOk('Dos')] })
    const usuario = preparar()
    await enviar(usuario, 'a')
    await screen.findByText('Uno')
    await enviar(usuario, 'b')
    await screen.findByText('Dos')
    expect(llamadas(api).at(-1).cuerpo.sesion_id).toBe(SESION_2)
  })

  it('no entra en bucle: si vuelve a dar 404, muestra el error tras un único intento de recuperación', async () => {
    silenciar()
    const api = simular({ sesiones: [sesionOk(SESION), sesionOk(SESION_2)], chat: [fallo(404), fallo(404)] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('alert')).toHaveTextContent('Se ha perdido la conversación')
    expect(rutas(api)).toEqual(['/sesiones', '/chat', '/sesiones', '/chat'])
  })
})

describe('Espera larga', () => {
  it('a los 6 segundos avisa de que la primera respuesta puede tardar', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let responder
    simular({ sesiones: [sesionOk()], chat: [() => new Promise((r) => { responder = () => r(chatOk('Por fin')) })] })
    const usuario = preparar()
    await enviar(usuario, 'hola')
    expect(await screen.findByRole('status')).not.toHaveTextContent('puede tardar')
    await act(async () => { await vi.advanceTimersByTimeAsync(6100) })
    expect(screen.getByRole('status')).toHaveTextContent('La primera respuesta puede tardar unos segundos')
    await act(async () => responder())
    await screen.findByText('Por fin')
    expect(screen.queryByRole('status')).toBeNull()
  })
})

describe('useChat', () => {
  it('dos llamadas a enviar() en el mismo instante solo envían un mensaje a la API', async () => {
    const api = simular({ sesiones: [sesionOk()], chat: [chatOk('Uno')] })
    const { result } = renderHook(() => useChat())
    await act(async () => { result.current.enviar('uno'); result.current.enviar('dos') })
    expect(rutas(api).filter((r) => r === '/chat')).toHaveLength(1)
    expect(result.current.mensajes.filter((m) => m.autor === 'usuario').map((m) => m.texto)).toEqual(['uno'])
  })
})
