import './Hero.css'

// La portada. Recibe tres props y las coloca en su sitio.
export default function Hero({ nombre, lema, descripcion }) {
  return (
    <section id="inicio" className="hero">
      <div className="contenedor">
        <p className="hero__lema">{lema}</p>
        <h1 className="hero__titulo">{nombre}</h1>
        <p className="hero__descripcion">{descripcion}</p>
        <a className="boton" href="#carta">
          Ver la carta
        </a>
      </div>
    </section>
  )
}
