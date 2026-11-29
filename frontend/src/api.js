// Todas las llamadas al backend viven aquí. Los componentes no usan fetch directamente:
// así, si la API cambia, se toca un solo archivo.

// Vite sustituye import.meta.env.VITE_API_URL por el valor del archivo .env al compilar.
const API_URL = (import.meta.env?.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

async function pedir(ruta, opciones) {
  const respuesta = await fetch(`${API_URL}${ruta}`, opciones)
  // fetch solo falla si no hay conexión; un 404 o un 500 NO lanzan error, hay que mirarlos.
  if (!respuesta.ok) {
    throw new Error(`La API respondió ${respuesta.status} en ${ruta}`)
  }
  return respuesta.json()
}

// Devuelve la lista de platos. "signal" permite cancelar la petición (ver useCarta).
export async function obtenerCarta({ signal } = {}) {
  const datos = await pedir('/carta', { signal })
  return datos.platos
}
