import { useEffect, useState } from 'react'
import { obtenerCarta } from '../api.js'

const INICIAL = { estado: 'cargando', platos: [] }

// Un "hook propio" es una función que empieza por "use" y reúne estado + efectos
// para poder reutilizarlos. Este carga la carta y avisa en qué estado está:
// 'cargando', 'listo' o 'error'.
export function useCarta(restricciones) {
  const [datos, setDatos] = useState(INICIAL)
  const [intento, setIntento] = useState(0)

  // useEffect ejecuta código DESPUÉS de mostrar el componente. Aquí: pedir la carta.
  // Se vuelve a ejecutar cada vez que cambia "intento" (el botón Reintentar) o las restricciones.
  useEffect(() => {
    const controlador = new AbortController()

    obtenerCarta(restricciones, { signal: controlador.signal })
      .then((platos) => setDatos({ estado: 'listo', platos }))
      .catch((error) => {
        if (error.name === 'AbortError') return // petición cancelada a propósito: no es un fallo
        console.error('No se pudo cargar la carta:', error)
        setDatos({ estado: 'error', platos: [] })
      })

    // La función que devuelve el efecto es su "limpieza": cancela la petición si el
    // componente desaparece o el efecto se repite (React lo hace dos veces en desarrollo).
    return () => controlador.abort()
  }, [intento, restricciones])

  function reintentar() {
    setDatos(INICIAL)
    setIntento((n) => n + 1)
  }

  return { ...datos, reintentar }
}
