// Todas las llamadas al backend viven aquí. Los componentes no usan fetch directamente:
// así, si la API cambia, se toca un solo archivo.

// Vite sustituye import.meta.env.VITE_API_URL por el valor del archivo .env al compilar.
const API_URL = (import.meta.env?.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

// Tiempo máximo de espera. La primera respuesta del asistente puede tardar mucho porque
// el modelo local tiene que cargarse en memoria.
const ESPERA_SESION_MS = 15_000
const ESPERA_CHAT_MS = 90_000

// Un error propio para las respuestas de error de la API (404, 503...).
// Guarda el código HTTP y, si la API lo mandó, el texto explicativo.
export class ErrorApi extends Error {
  constructor(estado, detalle) {
    super(detalle ?? `La API respondió ${estado}`)
    this.name = 'ErrorApi'
    this.estado = estado
    this.detalle = detalle
  }
}

async function pedir(ruta, opciones) {
  const respuesta = await fetch(`${API_URL}${ruta}`, opciones)
  // fetch solo falla si no hay conexión; un 404 o un 500 NO lanzan error, hay que mirarlos.
  if (!respuesta.ok) {
    let detalle = null
    try {
      const cuerpo = await respuesta.json()
      // FastAPI manda "detail" como texto en sus errores propios y como lista en los de validación.
      if (typeof cuerpo.detail === 'string') detalle = cuerpo.detail
    } catch {
      // la respuesta de error no traía JSON: se usará el mensaje genérico
    }
    throw new ErrorApi(respuesta.status, detalle)
  }
  return respuesta.json()
}

function enviarJson(metodo, ruta, cuerpo, signal) {
  return pedir(ruta, {
    method: metodo,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(cuerpo),
    signal,
  })
}

// Devuelve la lista de platos. "signal" permite cancelar la petición (ver useCarta).
export async function obtenerCarta({ signal } = {}) {
  const datos = await pedir('/carta', { signal })
  return datos.platos
}

// restricciones = { alergenos: ['gluten'], dieta: '', precio_max: null }
// Devuelve { sesion_id, restricciones }.
export function crearSesion(restricciones) {
  return enviarJson('POST', '/sesiones', restricciones, AbortSignal.timeout(ESPERA_SESION_MS))
}

// Devuelve { tipo, texto, platos, aviso, ... } (ver la documentación de la API en /docs).
export function enviarMensaje(sesionId, mensaje) {
  return enviarJson(
    'POST',
    '/chat',
    { sesion_id: sesionId, mensaje },
    AbortSignal.timeout(ESPERA_CHAT_MS),
  )
}
