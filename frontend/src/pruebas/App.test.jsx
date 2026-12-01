import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'
import { crearPlato, json } from './ayudas.js'

const SESION_A = 'a1'.repeat(16)
const SESION_B = 'b2'.repeat(16)
const TODOS = [crearPlato('p1', 'Entrecot'), crearPlato('p2', 'Empanada', { sin_gluten: false, alergenos: ['gluten'], alergenos_texto: ['gluten'] })]
const SIN_GLUTEN = [crearPlato('p1', 'Entrecot')]
const chatOk = (texto) => json({ tipo: 'recomendacion', texto, platos: [], categorias_excluidas: [], aviso_alergenos: false, aviso: null, restricciones: 'x' })

// Simula la API completa. "carta" es una función que recibe la parte "?..." de la URL.
function simular({ carta = () => TODOS, sesiones = [], chat = [] } = {}) {
  const colas = { '/sesiones': [...sesiones], '/chat': [...chat] }
  const mock = vi.fn(async (url) => {
    const { pathname, search } = new URL(url)
    if (pathname === '/carta') return json({ total: 0, platos: await carta(search) })
    const siguiente = colas[pathname]?.shift()
    if (siguiente === undefined) throw new Error(`Llamada inesperada a ${pathname}`)
    return typeof siguiente === 'function' ? siguiente() : siguiente
  })
  vi.stubGlobal('fetch', mock)
  return mock
}
const urls = (mock) => mock.mock.calls.map(([u]) => { const x = new URL(u); return x.pathname + x.search })
const cuerpos = (mock, ruta) => mock.mock.calls.filter(([u]) => new URL(u).pathname === ruta).map(([, o]) => JSON.parse(o.body))
const check = (nombre) => screen.getByRole('checkbox', { name: nombre })
const aplicar = (u) => u.click(screen.getByRole('button', { name: 'Aplicar restricciones' }))
const abrirChat = (u) => u.click(screen.getByRole('button', { name: 'Preguntar al asistente' }))
const campo = () => screen.getByLabelText('Escribe tu mensaje')
const registro = () => screen.getByRole('log', { name: 'Conversación' })
const enviar = (u, t) => u.type(campo(), `${t}{Enter}`)
const dialogo = () => screen.getByRole('dialog', { hidden: true })

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); window.history.replaceState(null, '', '/') })   // limpia la URL entre tests

describe('Página', () => {
  it('tiene los bloques principales y un único h1', async () => {
    simular(); render(<App />)
    expect(screen.getByRole('banner')).toBeInTheDocument()
    expect(screen.getByRole('main')).toBeInTheDocument()
    expect(screen.getByRole('contentinfo')).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    await screen.findAllByRole('article')
  })

  it('la navegación apunta a Alergias, Carta y Horario, y todos los enlaces internos existen', async () => {
    simular(); const { container } = render(<App />)
    const nav = screen.getByRole('navigation', { name: 'Principal' })
    expect(within(nav).getAllByRole('link').map((e) => [e.textContent, e.getAttribute('href')])).toEqual(
      [['Alergias', '#restricciones'], ['Carta', '#carta'], ['Horario', '#horario']])
    for (const a of container.querySelectorAll('a[href^="#"]')) {
      const id = a.getAttribute('href').slice(1)
      expect(container.querySelector(`#${id}`), `no existe #${id}`).not.toBeNull()
    }
    await screen.findAllByRole('article')
  })
})

describe('Las restricciones llegan a la carta', () => {
  it('al aplicarlas, la carta se vuelve a pedir con los filtros y avisa de que está filtrada', async () => {
    const api = simular({ carta: (q) => (q ? SIN_GLUTEN : TODOS) })
    const usuario = userEvent.setup(); render(<App />)
    expect(await screen.findAllByRole('article')).toHaveLength(2)
    expect(urls(api)).toEqual(['/carta'])
    expect(screen.queryByText(/Mostrando solo los platos compatibles/)).toBeNull()

    await usuario.click(check('Gluten')); await aplicar(usuario)
    expect(await screen.findByText(/Mostrando solo los platos compatibles con tus restricciones/)).toHaveTextContent('(sin gluten)')
    expect(screen.getAllByRole('article')).toHaveLength(1)
    expect(urls(api)).toEqual(['/carta', '/carta?alergenos=gluten'])
  })

  it('combina alérgenos, dieta y precio en la petición', async () => {
    const api = simular(); const usuario = userEvent.setup(); render(<App />)
    await screen.findAllByRole('article')
    await usuario.click(check('Lácteos')); await usuario.click(check('Gluten'))
    await usuario.click(screen.getByRole('radio', { name: 'Vegana' }))
    await usuario.type(screen.getByLabelText('Precio máximo por plato (€)'), '15')
    await aplicar(usuario)
    await screen.findByText(/Mostrando solo/)
    expect(urls(api).at(-1)).toBe('/carta?alergenos=gluten&alergenos=lacteos&dieta=vegano&precio_max=15')
  })

  it('mientras llega la carta filtrada NO se siguen viendo los platos antiguos (que ya no son compatibles)', async () => {
    let entregar
    const api = simular({ carta: (q) => (q ? new Promise((r) => { entregar = () => r(SIN_GLUTEN) }) : TODOS) })
    const usuario = userEvent.setup(); render(<App />)
    expect(await screen.findAllByRole('article')).toHaveLength(2)          // incluye la empanada, con gluten

    await usuario.click(check('Gluten')); await aplicar(usuario)
    expect(await screen.findByText('Cargando la carta…')).toBeInTheDocument()
    expect(screen.queryByText('Empanada')).toBeNull()                       // el plato con gluten ya no se ve
    expect(screen.queryByRole('article')).toBeNull()

    await act(async () => entregar())
    expect(await screen.findAllByRole('article')).toHaveLength(1)
    expect(screen.queryByText('Empanada')).toBeNull()
    expect(urls(api).at(-1)).toBe('/carta?alergenos=gluten')
  })

  it('«Quitar todas» vuelve a pedir la carta completa', async () => {
    const api = simular({ carta: (q) => (q ? SIN_GLUTEN : TODOS) })
    const usuario = userEvent.setup(); render(<App />)
    await screen.findAllByRole('article')
    await usuario.click(check('Gluten')); await aplicar(usuario)
    await screen.findByText(/Mostrando solo/)
    await usuario.click(screen.getByRole('button', { name: 'Quitar todas' }))
    expect(await screen.findAllByRole('article')).toHaveLength(2)
    expect(screen.queryByText(/Mostrando solo/)).toBeNull()
    expect(urls(api).at(-1)).toBe('/carta')
  })

  it('si ningún plato es compatible lo dice, en lugar de dejar la carta vacía', async () => {
    simular({ carta: (q) => (q ? [] : TODOS) })
    const usuario = userEvent.setup(); render(<App />)
    await screen.findAllByRole('article')
    await usuario.click(check('Gluten')); await aplicar(usuario)
    expect(await screen.findByText(/Ningún plato de la carta es compatible/)).toBeInTheDocument()
    expect(screen.queryByRole('article')).toBeNull()
    expect(screen.queryByRole('group', { name: 'Filtrar por tipo de plato' })).toBeNull()
  })
})

describe('Las restricciones llegan al chat', () => {
  it('la sesión se crea con ellas, y el chat las muestra', async () => {
    const api = simular({ carta: () => SIN_GLUTEN, sesiones: [json({ sesion_id: SESION_A, restricciones: '' }, 201)], chat: [chatOk('Hola')] })
    const usuario = userEvent.setup(); render(<App />)
    await screen.findAllByRole('article')
    await usuario.click(check('Gluten')); await usuario.click(screen.getByRole('radio', { name: 'Vegana' }))
    await usuario.type(screen.getByLabelText('Precio máximo por plato (€)'), '15')
    await aplicar(usuario)
    await abrirChat(usuario)
    expect(dialogo()).toHaveTextContent('Restricciones: sin gluten · dieta vegana · hasta 15,00')
    expect(registro()).toHaveTextContent('Tendré en cuenta tus restricciones: sin gluten · dieta vegana')
    await enviar(usuario, 'hola')
    await screen.findByText('Hola')
    expect(cuerpos(api, '/sesiones')).toEqual([{ alergenos: ['gluten'], dieta: 'vegano', precio_max: 15 }])
  })

  it('sin restricciones, el chat invita a indicarlas; el enlace lleva al formulario y cierra el chat', async () => {
    simular(); const usuario = userEvent.setup(); render(<App />)
    await abrirChat(usuario)
    expect(dialogo()).toHaveTextContent('Sin restricciones.')
    const enlace = within(dialogo()).getByRole('link', { name: 'Indicar mis alergias' })
    expect(enlace).toHaveAttribute('href', '#restricciones')
    await usuario.click(enlace)
    expect(dialogo()).not.toBeVisible()
  })

  it('cambiar las restricciones empieza un chat NUEVO: se borra la conversación y se crea otra sesión', async () => {
    const api = simular({ sesiones: [json({ sesion_id: SESION_A }, 201), json({ sesion_id: SESION_B }, 201)], chat: [chatOk('Respuesta antigua'), chatOk('Respuesta nueva')] })
    const usuario = userEvent.setup(); render(<App />)
    await abrirChat(usuario)
    await enviar(usuario, 'primera pregunta')
    await screen.findByText('Respuesta antigua')

    await usuario.click(check('Gluten')); await aplicar(usuario)
    expect(registro()).not.toHaveTextContent('primera pregunta')
    expect(registro()).not.toHaveTextContent('Respuesta antigua')
    expect(registro()).toHaveTextContent('Tendré en cuenta tus restricciones: sin gluten')

    await enviar(usuario, 'segunda pregunta')
    await screen.findByText('Respuesta nueva')
    expect(cuerpos(api, '/sesiones')).toEqual([
      { alergenos: [], dieta: '', precio_max: null }, { alergenos: ['gluten'], dieta: '', precio_max: null }])
    expect(cuerpos(api, '/chat').map((c) => c.sesion_id)).toEqual([SESION_A, SESION_B])   // nunca se reutiliza la antigua
  })

  it('una respuesta que llega TARDE de la conversación anterior no aparece en la nueva', async () => {
    let responderTarde
    simular({ sesiones: [json({ sesion_id: SESION_A }, 201)],
      chat: [() => new Promise((r) => { responderTarde = () => r(chatOk('RESPUESTA SIN GLUTEN FILTRADO')) })] })
    const usuario = userEvent.setup(); render(<App />)
    await abrirChat(usuario)
    await enviar(usuario, 'quiero cenar')
    expect(await screen.findByText(/escribiendo/)).toBeInTheDocument()

    await usuario.click(check('Gluten')); await aplicar(usuario)                   // el cliente cambia sus restricciones
    await act(async () => responderTarde())                                         // y llega la respuesta antigua
    expect(screen.queryByText('RESPUESTA SIN GLUTEN FILTRADO')).toBeNull()
    expect(registro()).not.toHaveTextContent('RESPUESTA SIN GLUTEN FILTRADO')
    expect(screen.queryByRole('alert')).toBeNull()
    // y el chat nuevo está libre para usarse
    expect(screen.getByRole('button', { name: 'Enviar' })).toBeDisabled()          // vacío, pero no «bloqueado»
    expect(screen.queryByText(/escribiendo/)).toBeNull()
  })

  it('aplicar restricciones con el chat abierto no le quita el foco al formulario', async () => {
    simular(); const usuario = userEvent.setup(); render(<App />)
    await abrirChat(usuario)
    expect(campo()).toHaveFocus()                       // al abrirlo con el botón, sí se enfoca
    await usuario.click(check('Gluten'))
    await aplicar(usuario)
    expect(screen.getByRole('button', { name: 'Aplicar restricciones' })).toHaveFocus()
    expect(dialogo()).toBeVisible()                     // y el chat sigue abierto
  })
})

describe('Privacidad', () => {
  it('las restricciones (datos de salud) no se guardan en el navegador', async () => {
    simular()
    const guardar = vi.spyOn(Storage.prototype, 'setItem')
    const usuario = userEvent.setup(); render(<App />)
    await screen.findAllByRole('article')
    await usuario.click(check('Gluten')); await aplicar(usuario)
    await screen.findByText(/Mostrando solo/)
    expect(guardar).not.toHaveBeenCalled()
    expect(document.cookie).toBe('')
    expect(window.location.href).not.toMatch(/gluten/i)             // tampoco en la URL
  })
})
