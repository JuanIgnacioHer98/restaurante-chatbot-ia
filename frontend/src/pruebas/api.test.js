import { afterEach, describe, expect, it, vi } from 'vitest'
import { crearSesion, enviarMensaje, ErrorApi, obtenerCarta } from '../api.js'

afterEach(() => { vi.unstubAllGlobals() })
const respuesta = (cuerpo, estado = 200, sinJson = false) => ({
  ok: estado < 400, status: estado,
  json: sinJson ? async () => { throw new SyntaxError('no es JSON') } : async () => cuerpo,
})

describe('api.js', () => {
  it('crearSesion hace POST /sesiones con las restricciones en JSON y con tiempo máximo', async () => {
    const mock = vi.fn().mockResolvedValue(respuesta({ sesion_id: 'x' }, 201))
    vi.stubGlobal('fetch', mock)
    const r = { alergenos: ['gluten'], dieta: 'vegano', precio_max: 15 }
    expect(await crearSesion(r)).toEqual({ sesion_id: 'x' })
    const [url, op] = mock.mock.calls[0]
    expect(url).toBe('http://localhost:8000/sesiones')
    expect(op.method).toBe('POST')
    expect(JSON.parse(op.body)).toEqual(r)
    expect(op.signal).toBeInstanceOf(AbortSignal)
  })

  it('enviarMensaje hace POST /chat con sesion_id y mensaje', async () => {
    const mock = vi.fn().mockResolvedValue(respuesta({ texto: 'hola' }))
    vi.stubGlobal('fetch', mock)
    await enviarMensaje('abc', 'quiero cenar')
    expect(mock.mock.calls[0][0]).toBe('http://localhost:8000/chat')
    expect(JSON.parse(mock.mock.calls[0][1].body)).toEqual({ sesion_id: 'abc', mensaje: 'quiero cenar' })
  })

  it('un error de la API se convierte en ErrorApi con el código y el texto del servidor', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respuesta({ detail: 'Sesión caducada' }, 404)))
    const error = await enviarMensaje('x', 'y').catch((e) => e)
    expect(error).toBeInstanceOf(ErrorApi)
    expect(error).toMatchObject({ estado: 404, detalle: 'Sesión caducada', message: 'Sesión caducada' })
  })

  it('si el "detail" es una lista (error 422 de validación) no se usa como texto', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respuesta({ detail: [{ msg: 'raro' }] }, 422)))
    const error = await crearSesion({}).catch((e) => e)
    expect(error.estado).toBe(422)
    expect(error.detalle).toBeNull()
    expect(error.message).toBe('La API respondió 422')
  })

  it('si el error no trae JSON se usa el mensaje genérico', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respuesta(null, 502, true)))
    const error = await obtenerCarta().catch((e) => e)
    expect(error).toMatchObject({ estado: 502, detalle: null })
  })

  it('un fallo de red no se convierte en ErrorApi: llega como TypeError', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = await enviarMensaje('x', 'y').catch((e) => e)
    expect(error).toBeInstanceOf(TypeError)
    expect(error).not.toBeInstanceOf(ErrorApi)
  })
})

describe('obtenerCarta con restricciones', () => {
  const pedir = async (restricciones) => {
    const mock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ platos: [] }) })
    vi.stubGlobal('fetch', mock)
    await obtenerCarta(restricciones)
    return mock.mock.calls[0][0]
  }
  it('sin restricciones no añade parámetros', async () => {
    expect(await pedir()).toBe('http://localhost:8000/carta')
    expect(await pedir({ alergenos: [], dieta: '', precio_max: null })).toBe('http://localhost:8000/carta')
  })
  it('convierte alérgenos, dieta y precio en parámetros de la URL', async () => {
    const url = await pedir({ alergenos: ['gluten', 'frutos_de_cascara'], dieta: 'vegano', precio_max: 12.5 })
    expect(url).toBe('http://localhost:8000/carta?alergenos=gluten&alergenos=frutos_de_cascara&dieta=vegano&precio_max=12.5')
  })
})
