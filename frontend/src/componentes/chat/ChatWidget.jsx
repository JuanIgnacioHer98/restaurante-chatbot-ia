import { useEffect, useRef, useState } from 'react'
import { useChat } from '../../hooks/useChat.js'
import { SIN_RESTRICCIONES, hayRestricciones, resumenRestricciones } from '../../datos/restricciones.js'
import Mensaje from './Mensaje.jsx'
import Esperando from './Esperando.jsx'
import './ChatWidget.css'

const SUGERENCIAS = ['¿Qué pastas tenéis?', '¿Qué horario tenéis?', 'Quiero algo contundente']
const MAX_CARACTERES = 500 // el mismo límite que tiene la API

// Componente "controlado": quien lo usa (App) decide si está abierto y recibe el aviso
// cuando el usuario quiere abrirlo o cerrarlo. Así el botón de la portada también puede abrirlo.
// "restricciones" son las alergias y la dieta del cliente (las elige en la sección «Alergias y dieta»).
export default function ChatWidget({ abierto, alCambiar, restricciones = SIN_RESTRICCIONES }) {
  const { mensajes, enviando, error, enviar, reintentar } = useChat(restricciones)
  const [texto, setTexto] = useState('')

  // Un "ref" apunta a un elemento real de la página (para enfocarlo o desplazarlo).
  const lanzadorRef = useRef(null)
  const campoRef = useRef(null)
  const registroRef = useRef(null)

  // Al ABRIR el chat, el cursor pasa al campo de texto. Solo al abrir: si el chat se crea de
  // nuevo ya abierto (porque el cliente cambió sus restricciones), el foco debe quedarse
  // donde estaba, no saltar al chat mientras el cliente rellena el formulario.
  const estabaAbierto = useRef(abierto)
  useEffect(() => {
    if (abierto && !estabaAbierto.current) campoRef.current?.focus()
    estabaAbierto.current = abierto
  }, [abierto])

  // Cada vez que hay algo nuevo, se baja hasta el final de la conversación.
  useEffect(() => {
    const registro = registroRef.current
    if (registro) registro.scrollTop = registro.scrollHeight
  }, [mensajes, enviando, error, abierto])

  function cerrar() {
    alCambiar(false)
    lanzadorRef.current?.focus() // al cerrar, el foco vuelve al botón que lo abrió
  }

  function manejarEnvio(evento) {
    evento.preventDefault() // evita que el formulario recargue la página
    if (!texto.trim() || enviando) return
    enviar(texto)
    setTexto('')
  }

  const puedeEnviar = texto.trim().length > 0 && !enviando
  const soloBienvenida = !mensajes.some((mensaje) => mensaje.autor === 'usuario')
  const conRestricciones = hayRestricciones(restricciones)

  return (
    <>
      <button
        ref={lanzadorRef}
        type="button"
        className="chat__lanzador"
        aria-expanded={abierto}
        aria-controls="panel-chat"
        onClick={() => alCambiar(!abierto)}
      >
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor">
          <path d="M4 3h16a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z" />
        </svg>
        Asistente
      </button>

      <section
        id="panel-chat"
        className="chat__panel"
        role="dialog"
        aria-label="Asistente del restaurante"
        hidden={!abierto}
        onKeyDown={(evento) => {
          if (evento.key === 'Escape') cerrar()
        }}
      >
        <div className="chat__cabecera">
          <h2 className="chat__titulo">Asistente de Brasas del Plata</h2>
          <button type="button" className="chat__cerrar" onClick={cerrar} aria-label="Cerrar el asistente">
            <span aria-hidden="true">×</span>
          </button>
        </div>

        <p className="chat__restricciones">
          {conRestricciones ? `Restricciones: ${resumenRestricciones(restricciones)}. ` : 'Sin restricciones. '}
          {/* El enlace lleva a la sección del formulario y cierra el chat para que no la tape */}
          <a href="#restricciones" onClick={() => alCambiar(false)}>
            {conRestricciones ? 'Cambiar' : 'Indicar mis alergias'}
          </a>
        </p>

        {/* role="log": los lectores de pantalla leen los mensajes nuevos según llegan */}
        <div ref={registroRef} className="chat__registro" role="log" aria-live="polite" aria-label="Conversación">
          <ol className="chat__lista">
            {mensajes.map((mensaje) => (
              <Mensaje
                key={mensaje.id}
                autor={mensaje.autor}
                texto={mensaje.texto}
                platos={mensaje.platos}
                aviso={mensaje.aviso}
              />
            ))}
          </ol>
          {enviando && <Esperando />}
          {error && (
            <div className="chat__error" role="alert">
              <p>{error}</p>
              <button type="button" className="chat__reintentar" onClick={reintentar}>
                Reintentar
              </button>
            </div>
          )}
        </div>

        {soloBienvenida && !enviando && (
          <div className="chat__sugerencias">
            {SUGERENCIAS.map((sugerencia) => (
              <button
                key={sugerencia}
                type="button"
                className="chat__sugerencia"
                onClick={() => enviar(sugerencia)}
              >
                {sugerencia}
              </button>
            ))}
          </div>
        )}

        <form className="chat__formulario" onSubmit={manejarEnvio}>
          <label htmlFor="mensaje-chat" className="solo-lectores">
            Escribe tu mensaje
          </label>
          <input
            ref={campoRef}
            id="mensaje-chat"
            className="chat__campo"
            type="text"
            value={texto}
            onChange={(evento) => setTexto(evento.target.value)}
            maxLength={MAX_CARACTERES}
            placeholder="Escribe tu mensaje…"
            autoComplete="off"
          />
          <button type="submit" className="chat__enviar" disabled={!puedeEnviar}>
            Enviar
          </button>
        </form>
      </section>
    </>
  )
}
