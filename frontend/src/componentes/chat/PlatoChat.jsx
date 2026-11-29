import Etiquetas from '../Etiquetas.jsx'
import { euros, textoAlergenos } from '../../datos/formato.js'

// Versión compacta de un plato para mostrarlo dentro de una burbuja del chat.
export default function PlatoChat({ plato }) {
  return (
    <li className="plato-chat">
      <div className="plato-chat__cabecera">
        <strong>{plato.nombre}</strong>
        <span className="plato-chat__precio">{euros.format(plato.precio)}</span>
      </div>
      <Etiquetas plato={plato} />
      <p className="plato-chat__alergenos">Alérgenos: {textoAlergenos(plato)}</p>
    </li>
  )
}
