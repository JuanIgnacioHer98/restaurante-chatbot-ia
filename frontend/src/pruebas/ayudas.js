// Piezas que comparten varias pruebas.

// Una respuesta de fetch simulada: json(cuerpo) es un 200; json(cuerpo, 503) un error.
export const json = (cuerpo, estado = 200) => ({
  ok: estado < 400,
  status: estado,
  json: async () => cuerpo,
})

// Un plato con todos los campos que manda la API; "extra" sobrescribe lo que haga falta.
export const crearPlato = (id, nombre, extra = {}) => ({
  id,
  nombre,
  categoria: 'parrilla',
  precio: 10,
  descripcion: 'Rico.',
  ingredientes: [],
  alergenos: [],
  alergenos_texto: [],
  vegetariano: false,
  vegano: false,
  sin_gluten: true,
  picante: 0,
  tiempo_preparacion_min: 10,
  porcion: 'media',
  personas: 1,
  ideal_para: [],
  ...extra,
})
