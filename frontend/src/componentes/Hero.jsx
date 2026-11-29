import './Hero.css'

// La portada. "onPreguntar" es una función que le pasa App: Hero no sabe qué hace,
// solo la llama cuando se pulsa el botón. Así los componentes se comunican sin acoplarse.
export default function Hero({ nombre, lema, descripcion, onPreguntar }) {
  return (
    <section id="inicio" className="hero">
      <div className="contenedor">
        <p className="hero__lema">{lema}</p>
        <h1 className="hero__titulo">{nombre}</h1>
        <p className="hero__descripcion">{descripcion}</p>
        <div className="hero__acciones">
          <a className="boton" href="#carta">
            Ver la carta
          </a>
          <button type="button" className="boton boton--secundario" onClick={onPreguntar}>
            Preguntar al asistente
          </button>
        </div>
      </div>
    </section>
  )
}
