// App compone la página uniendo los componentes. Cada componente es una función
// que recibe datos (props) y devuelve un trozo de pantalla (JSX).
import Header from './componentes/Header.jsx'
import Hero from './componentes/Hero.jsx'
import Carta from './componentes/Carta.jsx'
import Footer from './componentes/Footer.jsx'
import { restaurante } from './datos/restaurante.js'

export default function App() {
  return (
    <>
      <a className="saltar" href="#contenido">
        Saltar al contenido
      </a>
      <Header nombre={restaurante.nombre} />
      <main id="contenido">
        <Hero
          nombre={restaurante.nombre}
          lema={restaurante.lema}
          descripcion={restaurante.descripcion}
        />
        <Carta />
      </main>
      <Footer
        nombre={restaurante.nombre}
        horario={restaurante.horario}
        direccion={restaurante.direccion}
        repositorio={restaurante.repositorio}
      />
    </>
  )
}
