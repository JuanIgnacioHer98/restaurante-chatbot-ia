// App compone la página uniendo los componentes. Cada componente es una función
// que recibe datos (props) y devuelve un trozo de pantalla (JSX).
import { useState } from 'react'
import Header from './componentes/Header.jsx'
import Hero from './componentes/Hero.jsx'
import Restricciones from './componentes/Restricciones.jsx'
import Carta from './componentes/Carta.jsx'
import Footer from './componentes/Footer.jsx'
import ChatWidget from './componentes/chat/ChatWidget.jsx'
import { restaurante } from './datos/restaurante.js'
import { SIN_RESTRICCIONES, claveRestricciones } from './datos/restricciones.js'

export default function App() {
  // El estado "chat abierto" vive aquí, en el padre, porque lo necesitan dos hijos:
  // el botón de la portada (lo abre) y el propio chat (se abre y se cierra).
  const [chatAbierto, setChatAbierto] = useState(false)

  // Lo mismo con las restricciones: las elige el formulario y las usan la carta y el chat.
  // Vivir en App es lo que mantiene a los tres componentes de acuerdo.
  // Solo están en memoria: no se guardan en el navegador (son datos de salud).
  const [restricciones, setRestricciones] = useState(SIN_RESTRICCIONES)

  // "key": cuando cambia, React DESTRUYE el componente y crea uno nuevo desde cero.
  // Es la forma de reiniciar el estado de un componente cuando cambian unos datos.
  // Aquí garantiza que, al cambiar las restricciones, la carta se vuelve a pedir y el chat
  // empieza una conversación nueva con una sesión nueva. Así NUNCA se mantiene una
  // conversación (ni una respuesta que aún esté en camino) con las restricciones antiguas.
  const clave = claveRestricciones(restricciones)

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
        <Restricciones aplicadas={restricciones} alAplicar={setRestricciones} />
        <Carta key={clave} restricciones={restricciones} />
      </main>
      <Footer
        nombre={restaurante.nombre}
        horario={restaurante.horario}
        direccion={restaurante.direccion}
        repositorio={restaurante.repositorio}
      />
      <ChatWidget
        key={clave}
        abierto={chatAbierto}
        alCambiar={setChatAbierto}
        restricciones={restricciones}
      />
    </>
  )
}
