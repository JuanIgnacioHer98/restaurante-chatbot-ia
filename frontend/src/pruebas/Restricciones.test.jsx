import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import Restricciones from '../componentes/Restricciones.jsx'
import { SIN_RESTRICCIONES } from '../datos/restricciones.js'

function Contenedor({ inicial = SIN_RESTRICCIONES, alAplicar }) {
  const [aplicadas, setAplicadas] = useState(inicial)
  return <Restricciones aplicadas={aplicadas} alAplicar={(r) => { alAplicar?.(r); setAplicadas(r) }} />
}
const preparar = (props = {}) => {
  const alAplicar = vi.fn()
  const usuario = userEvent.setup()
  render(<Contenedor alAplicar={alAplicar} {...props} />)
  return { usuario, alAplicar }
}
const aplicar = (u) => u.click(screen.getByRole('button', { name: 'Aplicar restricciones' }))
const precio = () => screen.getByLabelText('Precio máximo por plato (€)')

describe('Formulario de restricciones', () => {
  it('muestra los 14 alérgenos, 3 opciones de dieta y el campo de precio', () => {
    preparar()
    const alergias = screen.getByRole('group', { name: 'Alergias e intolerancias' })
    expect(within(alergias).getAllByRole('checkbox')).toHaveLength(14)
    expect(within(alergias).getByRole('checkbox', { name: 'Frutos de cáscara' })).not.toBeChecked()
    const dieta = screen.getByRole('group', { name: 'Dieta' })
    expect(within(dieta).getAllByRole('radio').map((r) => r.parentElement.textContent)).toEqual(['Sin dieta especial', 'Vegetariana', 'Vegana'])
    expect(within(dieta).getByRole('radio', { name: 'Sin dieta especial' })).toBeChecked()
    expect(precio()).toHaveValue('')
  })

  it('arranca con las restricciones ya aplicadas', () => {
    preparar({ inicial: { alergenos: ['lacteos'], dieta: 'vegetariano', precio_max: 12.5 } })
    expect(screen.getByRole('checkbox', { name: 'Lácteos' })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'Vegetariana' })).toBeChecked()
    expect(precio()).toHaveValue('12.5')
    expect(screen.queryByText(/cambios sin aplicar/)).toBeNull()
  })

  it('aplica lo marcado, con los alérgenos siempre en el mismo orden', async () => {
    const { usuario, alAplicar } = preparar()
    await usuario.click(screen.getByRole('checkbox', { name: 'Lácteos' }))
    await usuario.click(screen.getByRole('checkbox', { name: 'Gluten' }))
    await usuario.click(screen.getByRole('radio', { name: 'Vegana' }))
    await usuario.type(precio(), '12,50')
    await aplicar(usuario)
    expect(alAplicar).toHaveBeenCalledWith({ alergenos: ['gluten', 'lacteos'], dieta: 'vegano', precio_max: 12.5 })
    expect(screen.getByRole('status')).toHaveTextContent('Restricciones aplicadas: sin gluten, lácteos · dieta vegana · hasta 12,50')
  })

  it('un precio vacío significa sin límite; la dieta es excluyente', async () => {
    const { usuario, alAplicar } = preparar()
    await usuario.click(screen.getByRole('radio', { name: 'Vegetariana' }))
    await usuario.click(screen.getByRole('radio', { name: 'Vegana' }))
    expect(screen.getByRole('radio', { name: 'Vegetariana' })).not.toBeChecked()
    await aplicar(usuario)
    expect(alAplicar).toHaveBeenCalledWith({ alergenos: [], dieta: 'vegano', precio_max: null })
  })

  it.each(['0', '-3', 'abc', '12,5,3', '1e', '  0  '])('rechaza el precio no válido «%s» y no aplica nada', async (texto) => {
    const { usuario, alAplicar } = preparar()
    await usuario.type(precio(), texto)
    await aplicar(usuario)
    expect(alAplicar).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('Escribe un precio mayor que 0')
    expect(precio()).toHaveAttribute('aria-invalid', 'true')
    expect(precio().getAttribute('aria-describedby')).toContain('error-precio')
  })

  it('el error del precio desaparece al corregirlo', async () => {
    const { usuario, alAplicar } = preparar()
    await usuario.type(precio(), 'abc')
    await aplicar(usuario)
    await screen.findByRole('alert')
    await usuario.clear(precio())
    await usuario.type(precio(), '15')
    expect(screen.queryByRole('alert')).toBeNull()
    await aplicar(usuario)
    expect(alAplicar).toHaveBeenCalledWith({ alergenos: [], dieta: '', precio_max: 15 })
  })

  it('avisa de los cambios sin aplicar y deja de avisar al aplicarlos', async () => {
    const { usuario } = preparar()
    expect(screen.queryByText(/cambios sin aplicar/)).toBeNull()
    await usuario.click(screen.getByRole('checkbox', { name: 'Gluten' }))
    expect(screen.getByText(/Tienes cambios sin aplicar/)).toBeInTheDocument()
    await aplicar(usuario)
    expect(screen.queryByText(/cambios sin aplicar/)).toBeNull()
    await usuario.click(screen.getByRole('checkbox', { name: 'Gluten' }))     // lo desmarca
    expect(screen.getByText(/Tienes cambios sin aplicar/)).toBeInTheDocument()
    await usuario.click(screen.getByRole('checkbox', { name: 'Gluten' }))     // vuelve a como estaba
    expect(screen.queryByText(/cambios sin aplicar/)).toBeNull()
  })

  it('editar después de aplicar borra el mensaje de confirmación (ya no es cierto)', async () => {
    const { usuario } = preparar()
    await usuario.click(screen.getByRole('checkbox', { name: 'Soja' }))
    await aplicar(usuario)
    expect(screen.getByRole('status')).toHaveTextContent('Restricciones aplicadas')
    await usuario.click(screen.getByRole('checkbox', { name: 'Huevos' }))
    expect(screen.getByRole('status')).toBeEmptyDOMElement()
  })

  it('«Quitar todas» lo desmarca todo y aplica «sin restricciones»', async () => {
    const { usuario, alAplicar } = preparar({ inicial: { alergenos: ['gluten', 'soja'], dieta: 'vegano', precio_max: 9 } })
    await usuario.click(screen.getByRole('button', { name: 'Quitar todas' }))
    expect(alAplicar).toHaveBeenCalledWith(SIN_RESTRICCIONES)
    expect(screen.getAllByRole('checkbox').every((c) => !c.checked)).toBe(true)
    expect(screen.getByRole('radio', { name: 'Sin dieta especial' })).toBeChecked()
    expect(precio()).toHaveValue('')
    expect(screen.getByRole('status')).toHaveTextContent('Restricciones quitadas.')
  })

  it('pulsar Enter en el campo de precio aplica el formulario', async () => {
    const { usuario, alAplicar } = preparar()
    await usuario.type(precio(), '20{Enter}')
    expect(alAplicar).toHaveBeenCalledWith({ alergenos: [], dieta: '', precio_max: 20 })
  })
})
