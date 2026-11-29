// Una burbuja de la conversación. Recibe quién habla ('usuario' o 'asistente') y el texto.
export default function Mensaje({ autor, texto }) {
  const etiqueta = autor === 'usuario' ? 'Tú: ' : 'Asistente: '

  return (
    <li className={`mensaje mensaje--${autor}`}>
      {/* Texto solo para lectores de pantalla: quien no ve el color no sabe quién habla */}
      <span className="solo-lectores">{etiqueta}</span>
      <p className="mensaje__texto">{texto}</p>
    </li>
  )
}
