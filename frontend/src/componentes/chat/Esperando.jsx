import { useEffect, useState } from 'react'

const MS_HASTA_AVISO = 6000

// Se muestra solo mientras el asistente responde. Como el componente desaparece al terminar,
// su estado ("lento") se reinicia solo la próxima vez: no hace falta limpiarlo a mano.
export default function Esperando() {
  const [lento, setLento] = useState(false)

  useEffect(() => {
    const temporizador = setTimeout(() => setLento(true), MS_HASTA_AVISO)
    return () => clearTimeout(temporizador)
  }, [])

  return (
    <p className="chat__escribiendo" role="status">
      El asistente está escribiendo…
      {lento && <span className="chat__lento">La primera respuesta puede tardar unos segundos.</span>}
    </p>
  )
}
