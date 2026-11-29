import './PlatoCard.css'

// Intl.NumberFormat da el formato de moneda de cada país: 46 -> "46,00 €".
const euros = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' })

const NIVELES_PICANTE = { 1: 'Picante suave', 2: 'Picante', 3: 'Muy picante' }

// Una tarjeta = un plato. Recibe el plato completo como prop.
export default function PlatoCard({ plato }) {
  const etiquetas = []
  if (plato.vegano) etiquetas.push({ clave: 'vegano', texto: 'Vegano', tipo: 'verde' })
  else if (plato.vegetariano)
    etiquetas.push({ clave: 'vegetariano', texto: 'Vegetariano', tipo: 'verde' })
  if (plato.sin_gluten) etiquetas.push({ clave: 'gluten', texto: 'Sin gluten', tipo: 'azul' })
  if (plato.picante > 0)
    etiquetas.push({ clave: 'picante', texto: NIVELES_PICANTE[plato.picante], tipo: 'naranja' })

  const alergenos = plato.alergenos_texto.length > 0 ? plato.alergenos_texto.join(', ') : 'ninguno'

  return (
    <article className="plato">
      <div className="plato__cabecera">
        <h3 className="plato__nombre">{plato.nombre}</h3>
        <p className="plato__precio">{euros.format(plato.precio)}</p>
      </div>
      <p className="plato__descripcion">{plato.descripcion}</p>
      {etiquetas.length > 0 && (
        <ul className="plato__etiquetas" aria-label="Características">
          {etiquetas.map((etiqueta) => (
            <li key={etiqueta.clave} className={`etiqueta etiqueta--${etiqueta.tipo}`}>
              {etiqueta.texto}
            </li>
          ))}
        </ul>
      )}
      <p className="plato__alergenos">
        <strong>Alérgenos:</strong> {alergenos}
      </p>
      <p className="plato__detalle">
        {plato.tiempo_preparacion_min} min · Ración {plato.porcion}
      </p>
    </article>
  )
}
