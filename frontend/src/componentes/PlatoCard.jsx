import Etiquetas from './Etiquetas.jsx'
import { euros, textoAlergenos } from '../datos/formato.js'
import './PlatoCard.css'

// Una tarjeta = un plato. Recibe el plato completo como prop.
export default function PlatoCard({ plato }) {
  return (
    <article className="plato">
      <div className="plato__cabecera">
        <h3 className="plato__nombre">{plato.nombre}</h3>
        <p className="plato__precio">{euros.format(plato.precio)}</p>
      </div>
      <p className="plato__descripcion">{plato.descripcion}</p>
      <Etiquetas plato={plato} />
      <p className="plato__alergenos">
        <strong>Alérgenos:</strong> {textoAlergenos(plato)}
      </p>
      <p className="plato__detalle">
        {plato.tiempo_preparacion_min} min · Ración {plato.porcion}
      </p>
    </article>
  )
}
