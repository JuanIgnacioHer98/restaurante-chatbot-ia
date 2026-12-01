import { useEffect, useRef, useState } from 'react'
import { crearSesion, enviarMensaje, ErrorApi } from '../api.js'
import { SIN_RESTRICCIONES, hayRestricciones, resumenRestricciones } from '../datos/restricciones.js'

const BIENVENIDA = {
  id: 0,
  autor: 'asistente',
  texto: '¡Hola! Soy el asistente de Brasas del Plata. Cuéntame qué te apetece y te recomiendo algo de la carta.',
}

// La conversación con la que empieza el chat. Si el cliente ya indicó restricciones,
// se le recuerda cuáles tiene en cuenta el asistente.
function conversacionInicial(restricciones) {
  const inicial = [BIENVENIDA]
  if (hayRestricciones(restricciones)) {
    inicial.push({
      id: 1,
      autor: 'sistema',
      texto: `Tendré en cuenta tus restricciones: ${resumenRestricciones(restricciones)}.`,
    })
  }
  return inicial
}

// Convierte un fallo técnico en una frase que se le pueda mostrar al cliente.
function mensajeDeError(error) {
  if (error instanceof ErrorApi) {
    if (error.estado === 503) {
      return (
        error.detalle ??
        'El asistente no está disponible ahora mismo. Inténtalo de nuevo en unos segundos.'
      )
    }
    if (error.estado === 429) {
      // Límite de uso: el servidor explica cuál (demasiado rápido, conversación llena...).
      return error.detalle ?? 'Estás enviando mensajes demasiado rápido. Espera unos segundos e inténtalo de nuevo.'
    }
    if (error.estado === 422) {
      return 'No he podido procesar ese mensaje. Prueba a escribirlo de otra forma.'
    }
    if (error.estado === 404) {
      return 'Se ha perdido la conversación y no he podido recuperarla. Inténtalo de nuevo.'
    }
  }
  if (error?.name === 'TimeoutError') {
    return 'El asistente está tardando demasiado en responder. Inténtalo de nuevo.'
  }
  if (error instanceof TypeError) {
    return 'No he podido conectar con el asistente. Comprueba tu conexión e inténtalo de nuevo.'
  }
  return 'Ha ocurrido un error inesperado. Inténtalo de nuevo.'
}

// Hook del chat: guarda la conversación y habla con la API.
// Si cambian las restricciones del cliente NO se cambia nada aquí: App crea un chat nuevo (ver su "key").
// Devuelve { mensajes, enviando, error, enviar, reintentar }.
export function useChat(restricciones = SIN_RESTRICCIONES) {
  const [mensajes, setMensajes] = useState(() => conversacionInicial(restricciones))
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState(null)

  // Los refs guardan valores que NO provocan un nuevo dibujado al cambiar.
  const siguienteId = useRef(mensajes.length) // 0 = bienvenida, 1 = aviso de restricciones (si lo hay)
  const sesionId = useRef(null)
  const ultimoMensaje = useRef('')
  // "enviando" (el estado) es una foto del momento en que se dibujó el componente: si se
  // llama a enviar() dos veces antes de que React vuelva a dibujar, ambas ven enviando = false.
  // Este ref siempre tiene el valor actual, así que cierra esa puerta.
  const ocupado = useRef(false)
  // Siempre las restricciones más recientes, aunque la petición se haya empezado antes.
  const restriccionesActuales = useRef(restricciones)
  useEffect(() => {
    restriccionesActuales.current = restricciones
  }, [restricciones])

  function agregar(autor, texto, extra = {}) {
    const id = siguienteId.current++
    setMensajes((actuales) => [...actuales, { id, autor, texto, ...extra }])
  }

  async function pedirRespuesta(texto) {
    try {
      // La sesión se crea al enviar el primer mensaje, con las restricciones del cliente.
      if (!sesionId.current) {
        sesionId.current = (await crearSesion(restriccionesActuales.current)).sesion_id
      }

      let respuesta
      try {
        respuesta = await enviarMensaje(sesionId.current, texto)
      } catch (fallo) {
        if (!(fallo instanceof ErrorApi) || fallo.estado !== 404) throw fallo
        // La sesión caducó en el servidor. Se crea otra con las MISMAS restricciones del
        // cliente (las guarda esta página, no el servidor), se le avisa y se reintenta UNA vez.
        // Nunca se sigue sin restricciones: un celíaco no debe recibir platos con gluten.
        sesionId.current = (await crearSesion(restriccionesActuales.current)).sesion_id
        agregar('sistema', 'La conversación había caducado. He empezado otra con tus mismas restricciones.')
        respuesta = await enviarMensaje(sesionId.current, texto)
      }

      agregar('asistente', respuesta.texto, { platos: respuesta.platos, aviso: respuesta.aviso })
    } catch (fallo) {
      console.error('Error en el chat:', fallo) // el detalle técnico, solo para quien programa
      setError(mensajeDeError(fallo))
    } finally {
      ocupado.current = false
      setEnviando(false)
    }
  }

  function enviar(texto) {
    const limpio = texto.trim()
    if (!limpio || ocupado.current) return
    ocupado.current = true
    ultimoMensaje.current = limpio
    setError(null)
    agregar('usuario', limpio)
    setEnviando(true)
    pedirRespuesta(limpio)
  }

  // Vuelve a pedir la respuesta al último mensaje, sin duplicar la burbuja del usuario.
  function reintentar() {
    if (ocupado.current || !ultimoMensaje.current) return
    ocupado.current = true
    setError(null)
    setEnviando(true)
    pedirRespuesta(ultimoMensaje.current)
  }

  return { mensajes, enviando, error, enviar, reintentar }
}
