import PlatoChat from './PlatoChat.jsx'

const ETIQUETAS_AUTOR = { usuario: 'Tú: ', asistente: 'Asistente: ', sistema: 'Aviso: ' }

// Los modelos de IA suelen poner **negrita**. React no interpreta ese formato, así que
// se convierte aquí. Se hace con elementos de React (no con HTML en bruto), de modo que
// nada de lo que escriba el modelo puede inyectar código en la página.
function TextoFormateado({ texto }) {
  const partes = texto.split('**')
  if (partes.length % 2 === 0) return texto // asteriscos sin cerrar: se deja tal cual
  return partes.map((parte, indice) =>
    indice % 2 === 1 ? <strong key={indice}>{parte}</strong> : parte,
  )
}

// Una burbuja de la conversación: quién habla, el texto y, si los hay, los platos y el aviso.
export default function Mensaje({ autor, texto, platos = [], aviso = null }) {
  return (
    <li className={`mensaje mensaje--${autor}`}>
      {/* Texto solo para lectores de pantalla: quien no ve el color no sabe quién habla */}
      <span className="solo-lectores">{ETIQUETAS_AUTOR[autor]}</span>
      <p className="mensaje__texto">
        <TextoFormateado texto={texto} />
      </p>
      {platos.length > 0 && (
        <ul className="mensaje__platos" aria-label="Platos mencionados">
          {platos.map((plato) => (
            <PlatoChat key={plato.id} plato={plato} />
          ))}
        </ul>
      )}
      {aviso && <p className="mensaje__aviso">{aviso}</p>}
    </li>
  )
}
