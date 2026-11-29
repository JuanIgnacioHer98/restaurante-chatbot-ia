// Funciones para mostrar los datos de un plato. Las usan la carta y el chat.

// Intl.NumberFormat da el formato de moneda de cada país: 46 -> "46,00 €".
export const euros = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' })

const NIVELES_PICANTE = { 1: 'Picante suave', 2: 'Picante', 3: 'Muy picante' }

// Etiquetas que se muestran bajo el nombre del plato.
export function etiquetasDePlato(plato) {
  const etiquetas = []
  if (plato.vegano) etiquetas.push({ clave: 'vegano', texto: 'Vegano', tipo: 'verde' })
  else if (plato.vegetariano)
    etiquetas.push({ clave: 'vegetariano', texto: 'Vegetariano', tipo: 'verde' })
  if (plato.sin_gluten) etiquetas.push({ clave: 'gluten', texto: 'Sin gluten', tipo: 'azul' })
  if (plato.picante > 0)
    etiquetas.push({ clave: 'picante', texto: NIVELES_PICANTE[plato.picante], tipo: 'naranja' })
  return etiquetas
}

// "lácteos, sulfitos" o "ninguno" (la API manda los nombres ya con tildes).
export function textoAlergenos(plato) {
  return plato.alergenos_texto.length > 0 ? plato.alergenos_texto.join(', ') : 'ninguno'
}
