import { useState } from 'react'
import { useCarta } from '../hooks/useCarta.js'
import { etiquetaCategoria } from '../datos/categorias.js'
import PlatoCard from './PlatoCard.jsx'
import './Carta.css'

export default function Carta() {
  const { estado, platos, reintentar } = useCarta()
  // useState guarda un dato que, al cambiar, hace que React vuelva a dibujar el componente.
  const [categoria, setCategoria] = useState('todas')

  // Estos valores se DERIVAN del estado en cada renderizado; no hace falta guardarlos.
  const categorias = [...new Set(platos.map((plato) => plato.categoria))]
  const visibles =
    categoria === 'todas' ? platos : platos.filter((plato) => plato.categoria === categoria)

  return (
    <section id="carta" className="seccion">
      <div className="contenedor">
        <h2 className="seccion__titulo">Nuestra carta</h2>

        {estado === 'cargando' && (
          <p className="carta__aviso" role="status">
            Cargando la carta…
          </p>
        )}

        {estado === 'error' && (
          <div className="carta__aviso carta__aviso--error" role="alert">
            <p>No hemos podido cargar la carta. Inténtalo de nuevo en unos segundos.</p>
            <button type="button" className="boton" onClick={reintentar}>
              Reintentar
            </button>
          </div>
        )}

        {estado === 'listo' && (
          <>
            <div className="carta__filtros" role="group" aria-label="Filtrar por tipo de plato">
              <button
                type="button"
                className="filtro"
                aria-pressed={categoria === 'todas'}
                onClick={() => setCategoria('todas')}
              >
                Todas
              </button>
              {categorias.map((c) => (
                <button
                  key={c}
                  type="button"
                  className="filtro"
                  aria-pressed={categoria === c}
                  onClick={() => setCategoria(c)}
                >
                  {etiquetaCategoria(c)}
                </button>
              ))}
            </div>

            <p className="carta__recuento" aria-live="polite">
              {visibles.length} {visibles.length === 1 ? 'plato' : 'platos'}
            </p>

            <div className="carta__rejilla">
              {visibles.map((plato) => (
                <PlatoCard key={plato.id} plato={plato} />
              ))}
            </div>
          </>
        )}
      </div>
    </section>
  )
}
