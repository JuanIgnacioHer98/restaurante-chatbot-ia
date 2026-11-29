// App compone la página uniendo los componentes. Cada componente es una función
// que recibe datos (props) y devuelve un trozo de pantalla (JSX).
import { useState } from 'react'
import Header from './componentes/Header.jsx'
import Hero from './componentes/Hero.jsx'
import Carta from './componentes/Carta.jsx'
import Footer from './componentes/Footer.jsx'
import ChatWidget from './componentes/chat/ChatWidget.jsx'
import { restaurante } from './datos/restaurante.js'

export default function App() {
  // El estado "chat abierto" vive aquí, en el padre, porque lo necesitan dos hijos:
  // el botón de la portada (lo abre) y el propio chat (se abre y se cierra).
  // Esto se llama "levantar el estado" (lifting state up).
  const [chatAbierto, setChatAbierto] = useState(false)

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
          onPreguntar={() => setChatAbierto(true)}
        />
        <Carta />
      </main>
      <Footer
        nombre={restaurante.nombre}
        horario={restaurante.horario}
        direccion={restaurante.direccion}
        repositorio={restaurante.repositorio}
      />
      <ChatWidget abierto={chatAbierto} alCambiar={setChatAbierto} />
    </>
  )
}
