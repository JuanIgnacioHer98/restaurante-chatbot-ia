import { useEffect, useRef, useState } from 'react'

const BIENVENIDA = {
  id: 0,
  autor: 'asistente',
  texto: '¡Hola! Soy el asistente de Brasas del Plata. Cuéntame qué te apetece y te recomiendo algo de la carta.',
}

// Hook del chat: guarda la conversación y sabe enviar mensajes.
// Devuelve { mensajes, enviando, enviar } para que la pantalla no tenga que saber cómo funciona.
export function useChat() {
  const [mensajes, setMensajes] = useState([BIENVENIDA])
  const [enviando, setEnviando] = useState(false)
  // useRef guarda un valor que NO provoca un nuevo dibujado al cambiar (a diferencia de useState).
  const siguienteId = useRef(1)
  const temporizador = useRef(null)
  // "enviando" (el estado) es una foto del momento en que se dibujó el componente: si
  // se llama a enviar() dos veces antes de que React vuelva a dibujar, ambas ven
  // enviando = false. Este ref siempre tiene el valor actual, así que cierra esa puerta.
  const ocupado = useRef(false)

  // Limpieza: si el componente desaparece, se cancela el temporizador pendiente.
  useEffect(() => () => clearTimeout(temporizador.current), [])

  function agregar(autor, texto) {
    // Al actualizar a partir del valor anterior se usa una función: es lo correcto en React.
    setMensajes((actuales) => [...actuales, { id: siguienteId.current++, autor, texto }])
  }

  function enviar(texto) {
    const limpio = texto.trim()
    if (!limpio || ocupado.current) return
    ocupado.current = true
    agregar('usuario', limpio)
    setEnviando(true)

    // PASO 5: aquí se llamará a la API del asistente. Por ahora, una respuesta de prueba.
    temporizador.current = setTimeout(() => {
      agregar('asistente', 'Esta es una respuesta de prueba. En el siguiente paso responderé con la carta real.')
      ocupado.current = false
      setEnviando(false)
    }, 700)
  }

  return { mensajes, enviando, enviar }
}
