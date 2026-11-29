// Cómo se muestra cada categoría de la carta (la API usa nombres internos).
const etiquetas = {
  entrante: 'Entrantes',
  ensalada: 'Ensaladas',
  parrilla: 'Parrilla',
  pescado: 'Pescados',
  pasta: 'Pastas',
  vegetariano: 'Vegetariano',
  guarnicion: 'Guarniciones',
  postre: 'Postres',
}

export function etiquetaCategoria(categoria) {
  return etiquetas[categoria] ?? categoria
}
