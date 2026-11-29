import { etiquetasDePlato } from '../datos/formato.js'
import './Etiquetas.css'

// Las etiquetas de un plato (Vegano, Sin gluten...). Se usa en la carta y dentro del chat.
export default function Etiquetas({ plato }) {
  const etiquetas = etiquetasDePlato(plato)
  if (etiquetas.length === 0) return null

  return (
    <ul className="etiquetas" aria-label="Características">
      {etiquetas.map((etiqueta) => (
        <li key={etiqueta.clave} className={`etiqueta etiqueta--${etiqueta.tipo}`}>
          {etiqueta.texto}
        </li>
      ))}
    </ul>
  )
}
