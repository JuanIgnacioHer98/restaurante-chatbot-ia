import './Header.css'

// Los enlaces son datos: el componente los recorre con .map() y crea un <li> por cada uno.
// React exige una "key" única en cada elemento de una lista para poder actualizarla bien.
// (El enlace «Inicio» se quitó: el nombre del restaurante, a la izquierda, ya lleva al inicio.)
const enlaces = [
  { href: '#restricciones', texto: 'Alergias' },
  { href: '#carta', texto: 'Carta' },
  { href: '#horario', texto: 'Horario' },
]

// {nombre} es una "prop": un dato que le pasa el componente padre (App).
export default function Header({ nombre }) {
  return (
    <header className="cabecera">
      <div className="contenedor cabecera__interior">
        <a href="#inicio" className="cabecera__marca">
          {nombre}
        </a>
        <nav aria-label="Principal">
          <ul className="cabecera__enlaces">
            {enlaces.map((enlace) => (
              <li key={enlace.href}>
                <a href={enlace.href}>{enlace.texto}</a>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </header>
  )
}
