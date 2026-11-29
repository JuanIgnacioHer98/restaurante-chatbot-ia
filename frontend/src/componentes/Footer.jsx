import './Footer.css'

// Un componente debe ser "puro": con las mismas props, siempre el mismo resultado.
// Por eso el año (que depende de la fecha actual) se calcula FUERA del componente,
// una sola vez, y no en cada renderizado.
const anio = new Date().getFullYear()

export default function Footer({ nombre, horario, direccion, repositorio }) {
  return (
    <footer id="horario" className="pie">
      <div className="contenedor">
        <div className="pie__columnas">
          <div>
            <h2 className="pie__titulo">Horario</h2>
            <p>{horario}</p>
          </div>
          <div>
            <h2 className="pie__titulo">Dónde estamos</h2>
            <p>{direccion}</p>
          </div>
          <div>
            <h2 className="pie__titulo">Sobre este proyecto</h2>
            <p>
              Un asistente de IA que recomienda platos respetando alergias y dieta.{' '}
              <a href={repositorio} target="_blank" rel="noopener noreferrer">
                Ver el código en GitHub
              </a>
            </p>
          </div>
        </div>
        <p className="pie__legal">
          © {anio} {nombre} · Proyecto de portfolio con datos ficticios
        </p>
      </div>
    </footer>
  )
}
