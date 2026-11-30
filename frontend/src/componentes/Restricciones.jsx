import { useState } from 'react'
import {
  ALERGENOS,
  DIETAS,
  SIN_RESTRICCIONES,
  claveRestricciones,
  resumenRestricciones,
} from '../datos/restricciones.js'
import './Restricciones.css'

// El campo de precio es texto (así se admite la coma: "12,50").
// '' -> null (sin límite) | '12,50' -> 12.5 | cualquier otra cosa no válida -> undefined
function leerPrecio(texto) {
  const limpio = texto.trim().replace(',', '.')
  if (limpio === '') return null
  const numero = Number(limpio)
  return Number.isFinite(numero) && numero > 0 ? numero : undefined
}

// El formulario guarda un BORRADOR (lo que el cliente va marcando). Las restricciones
// solo cambian de verdad al pulsar "Aplicar": así la carta y el chat no se reinician
// con cada casilla. "aplicadas" y "alAplicar" vienen de App (estado compartido).
export default function Restricciones({ aplicadas, alAplicar }) {
  const [alergenos, setAlergenos] = useState(aplicadas.alergenos)
  const [dieta, setDieta] = useState(aplicadas.dieta)
  const [precio, setPrecio] = useState(aplicadas.precio_max === null ? '' : String(aplicadas.precio_max))
  const [errorPrecio, setErrorPrecio] = useState('')
  const [confirmacion, setConfirmacion] = useState('')

  // Se calcula en cada dibujado a partir de los estados de arriba; no hace falta guardarlo.
  const borrador = {
    alergenos: ALERGENOS.map((a) => a.clave).filter((clave) => alergenos.includes(clave)),
    dieta,
    precio_max: leerPrecio(precio),
  }
  const hayCambiosSinAplicar =
    borrador.precio_max === undefined || claveRestricciones(borrador) !== claveRestricciones(aplicadas)

  function alternarAlergeno(clave) {
    setConfirmacion('')
    setAlergenos((actuales) =>
      actuales.includes(clave) ? actuales.filter((a) => a !== clave) : [...actuales, clave],
    )
  }

  function aplicar(evento) {
    evento.preventDefault()
    if (borrador.precio_max === undefined) {
      setConfirmacion('')
      setErrorPrecio('Escribe un precio mayor que 0 (por ejemplo, 15 o 12,50) o déjalo vacío si no tienes límite.')
      return
    }
    setErrorPrecio('')
    alAplicar(borrador)
    setConfirmacion(`Restricciones aplicadas: ${resumenRestricciones(borrador)}.`)
  }

  function quitarTodas() {
    setAlergenos([])
    setDieta('')
    setPrecio('')
    setErrorPrecio('')
    alAplicar(SIN_RESTRICCIONES)
    setConfirmacion('Restricciones quitadas.')
  }

  return (
    <section id="restricciones" className="seccion restricciones" aria-labelledby="titulo-restricciones">
      <div className="contenedor">
        <h2 id="titulo-restricciones" className="seccion__titulo">
          Alergias y dieta
        </h2>
        <p className="seccion__texto">
          Cuéntanos qué no puedes o no quieres comer. La carta y el asistente solo te mostrarán
          platos compatibles.
        </p>

        <form className="restricciones__formulario" onSubmit={aplicar} noValidate>
          <fieldset className="restricciones__grupo">
            <legend>Alergias e intolerancias</legend>
            <div className="restricciones__alergenos">
              {ALERGENOS.map((alergeno) => (
                <label key={alergeno.clave} className="restricciones__opcion">
                  <input
                    type="checkbox"
                    checked={alergenos.includes(alergeno.clave)}
                    onChange={() => alternarAlergeno(alergeno.clave)}
                  />
                  {alergeno.etiqueta}
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="restricciones__grupo">
            <legend>Dieta</legend>
            <div className="restricciones__dietas">
              {DIETAS.map((opcion) => (
                <label key={opcion.valor} className="restricciones__opcion">
                  <input
                    type="radio"
                    name="dieta"
                    value={opcion.valor}
                    checked={dieta === opcion.valor}
                    onChange={() => {
                      setConfirmacion('')
                      setDieta(opcion.valor)
                    }}
                  />
                  {opcion.etiqueta}
                </label>
              ))}
            </div>
          </fieldset>

          <div className="restricciones__grupo">
            <label htmlFor="precio-maximo" className="restricciones__etiqueta">
              Precio máximo por plato (€)
            </label>
            <input
              id="precio-maximo"
              className="restricciones__precio"
              type="text"
              inputMode="decimal"
              autoComplete="off"
              value={precio}
              onChange={(evento) => {
                setConfirmacion('')
                setErrorPrecio('')
                setPrecio(evento.target.value)
              }}
              aria-invalid={errorPrecio !== ''}
              aria-describedby={errorPrecio ? 'ayuda-precio error-precio' : 'ayuda-precio'}
            />
            <p id="ayuda-precio" className="restricciones__ayuda">
              Déjalo vacío si no tienes límite.
            </p>
            {errorPrecio && (
              <p id="error-precio" className="restricciones__error" role="alert">
                {errorPrecio}
              </p>
            )}
          </div>

          <div className="restricciones__acciones">
            <button type="submit" className="boton">
              Aplicar restricciones
            </button>
            <button type="button" className="boton boton--contorno" onClick={quitarTodas}>
              Quitar todas
            </button>
          </div>

          {hayCambiosSinAplicar && (
            <p className="restricciones__pendiente">
              Tienes cambios sin aplicar: pulsa «Aplicar restricciones» para que la carta y el
              asistente los tengan en cuenta.
            </p>
          )}
          {/* Región "status" siempre presente, para que los lectores de pantalla anuncien los cambios */}
          <p className="restricciones__confirmacion" role="status">
            {confirmacion}
          </p>
        </form>
      </div>
    </section>
  )
}
