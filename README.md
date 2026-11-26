# Brasas del Plata · Asistente de IA para restaurante

Chatbot que recomienda platos de una carta según la situación del cliente
(«voy con niños», «tengo mucha hambre», «una cena romántica»), respetando sus
alergias, su dieta y su presupuesto.

> **Estado:** proyecto en desarrollo. Por ahora funciona por consola; la API y la
> interfaz web son los siguientes pasos (ver [Próximos pasos](#próximos-pasos)).
> La carta y el restaurante son **ficticios**.

![Conversación con el chatbot en consola](img/consola.png)

## Qué hace

- Recomienda platos en lenguaje natural a partir de una carta de 30 platos.
- Filtra por **alérgenos, dieta (vegetariana/vegana) y precio máximo**.
- Entiende peticiones por **tipo de plato** («carnes rojas», «pastas», «un postre»)
  y las resuelve por código, sin depender de la búsqueda semántica.
- Responde **sin usar el modelo** a lo que puede resolver el código: el horario, el
  listado de la carta (`/carta`) y el cambio de restricciones (`/restricciones`).
- Rechaza con amabilidad lo que no tiene que ver con el restaurante.
- Funciona **100 % en local** (Ollama), sin enviar datos a ningún servicio externo.

### Ejemplo

```
Alergias o intolerancias (separadas por comas): gluten

Tú: Hola, me gustaría algún plato contundente
Bot: Te recomiendo el costillar de ternera asado a fuego lento o la parrillada
para dos personas. Ambos platos son muy contundentes y perfectos para disfrutar
de una buena comida a la parrilla.
(Aviso: confirma siempre los alérgenos con el personal del restaurante.)
```

Ningún plato con gluten puede llegar a la respuesta: el filtro lo aplica el código
antes de consultar al modelo.

## Cómo funciona

```
 Carta (JSON) ──► bge-m3 ──► vectores ──► ChromaDB          (una vez: indexar.py)

 Pregunta ──► bge-m3 ──► vector ──► ChromaDB busca platos parecidos
                                         │
                      filtros en código: dieta, precio, alérgenos
                      filtro de relevancia: ¿tiene que ver con comida?
                                         │
                       platos candidatos + pregunta ──► Qwen 2.5 7B
                                                            │
                                                       recomendación
```

Es una arquitectura **RAG** (Retrieval-Augmented Generation): el modelo no responde
de memoria, sino a partir de los platos que se recuperan de la carta.

## Decisiones de diseño

**Los datos críticos salen del código, no del modelo.** Un modelo local de 7B puede
ignorar una regla del prompt, pero no puede saltarse un filtro en Python. Por eso:

- Los **alérgenos** se descartan por código antes de llamar al modelo, y el aviso
  de «confirma con el personal» lo añade el código, no el modelo.
- El **horario** y el **listado de la carta** se responden sin modelo, porque ahí
  una invención sería un error, no un detalle de estilo.
- El modelo solo ve los platos ya filtrados y solo aporta el tono y el «por qué
  te lo recomiendo».

**Filtro de relevancia híbrido (distancia + palabras clave).** La búsqueda
semántica siempre devuelve «los platos más parecidos», aunque la pregunta no
tenga nada que ver (por ejemplo, fútbol). Para evitarlo se mide la distancia
al plato más cercano y se rechaza si supera un umbral. Los umbrales se calibraron
con mediciones reales (cuanto menor es la distancia, más parecido):

| Pregunta | Distancia al plato más cercano |
|---|---|
| «Qué me recomiendas para los niños» | 0,53 |
| «Tengo mucha hambre» | 0,52 |
| «Una cena romántica» | 0,55 |
| «Hola, ¿qué es lo más rico que tienen?» | 0,61 |
| «¿Cómo está el tiempo hoy?» | 0,61 |
| «Cuéntame un chiste» | 0,62 – 0,63 |
| «¿Quién es el líder de la Premier League?» | 0,73 |

Las preguntas vagas sobre comida («lo más rico») quedan tan lejos como las que
no tienen relación, así que un único umbral no las separa. La solución fue usar
`UMBRAL_DISTANCIA = 0.60` y, si el mensaje contiene palabras de comida
(«recomiendas», «rico», «hambre»...), `UMBRAL_CON_PALABRAS = 0.70`.
Estos valores dependen del modelo de embeddings y del texto indexado: si
cambias alguno de los dos, hay que recalibrar.

**Las peticiones por categoría se resuelven por código.** La búsqueda semántica
falla con peticiones como «carnes rojas o pastas» (mezcla dos ideas y devolvió
berenjenas y puré). Ahora el código detecta la categoría, elige esos platos
directamente y, si existe pero las restricciones la excluyen, se lo indica al
modelo para que no diga que «no hay». Además, el modelo recibe una *selección* de
platos y se le avisa de que no es la carta completa: antes creía que los 4
candidatos eran todo el menú y respondía «no tenemos pastas».

**Las restricciones solo cambian de forma explícita.** Añadir o quitar una alergia
a partir de texto libre sería arriesgado: malinterpretar «yo no tengo problemas
con el gluten» podría mostrarle gluten a un celíaco. Por eso se cambian con
`/restricciones`, y el historial se reinicia al hacerlo.

**El modelo está aislado en `llm.py`.** El resto del código solo llama a
`generar_respuesta()` y `obtener_embeddings()`, de modo que cambiar de proveedor
se hace desde el `.env`.

**Carta validada.** `validar_carta.py` comprueba campos, tipos y coherencia
(un plato «sin gluten» no puede tener gluten entre sus alérgenos; un plato vegano
no puede llevar lácteos ni huevo).

## Stack

- **Python 3.10+**
- **Ollama** con `qwen2.5:7b` (respuestas) y `bge-m3` (embeddings multilingües)
- **ChromaDB** como base de datos vectorial
- **Gemini** como proveedor alternativo (*experimental, sin validar todavía*)

## Instalación y uso

Requisitos: [Ollama](https://ollama.com) instalado y Python 3.10 o superior.
Con un modelo de 7B, una GPU con 8 GB de VRAM va bien; con menos, prueba
`qwen2.5:3b`.

```bash
# 1. Clonar el repositorio
git clone https://github.com/JuanIgnacioHer98/restaurante-chatbot-ia
cd restaurante-chatbot-ia

# 2. Entorno virtual e instalación de dependencias
python -m venv .venv
.venv\Scripts\activate          # Windows (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt

# 3. Configuración
copy .env.example .env          # Windows (Linux/Mac: cp .env.example .env)

# 4. Descargar los modelos
ollama pull qwen2.5:7b
ollama pull bge-m3

# 5. Validar la carta e indexarla (repetir si cambias carta.json)
python validar_carta.py
python indexar.py

# 6. Chatear
python recomendar.py
```

Comandos dentro del chat:

- `/carta`: muestra los platos compatibles con tus restricciones.
- `/restricciones`: cambia alergias, dieta o presupuesto sin reiniciar.
- `salir`: termina la sesión.

Para ver las distancias de la búsqueda mientras pruebas, pon `DEBUG=1` en el `.env`.

## Estructura

```
├── datos/carta.json     # carta ficticia: 30 platos
├── config.py            # rutas, modelos, umbrales y alérgenos
├── llm.py               # acceso a los modelos (Ollama / Gemini)
├── validar_carta.py     # comprobación de coherencia de la carta
├── indexar.py           # carta → vectores → ChromaDB
├── recomendar.py        # chatbot por consola
├── requirements.txt
└── .env.example
```

## Pruebas realizadas

Por ahora son **pruebas manuales**; los tests automáticos están en el plan.

| Caso | Resultado esperado | Resultado |
|---|---|---|
| Alergia `gluten` + «algo contundente» | Ningún plato con gluten | Correcto |
| «¿Qué horarios tienen?» | Horario exacto, sin llamar al modelo | Correcto |
| «Cuéntame un chiste» | Rechazo amable | Correcto |
| «¿Quién es el líder de la Premier League?» | Rechazo amable | Correcto |
| «Hola, ¿qué es lo más rico que tienen?» | Recomendación | Correcto |
| Con `gluten`: «¿qué carnes rojas tienes?» | Entrecot, solomillo y entraña | Correcto |
| Con `gluten`: «¿qué pastas tienes?» | Explicar que las pastas no son compatibles | Correcto |
| Quitar restricciones con `/restricciones` y pedir pastas | Ñoquis, raviolis y canelones | Parcial: los nombra, pero a veces dice también que «no hay pastas» |

## Limitaciones conocidas

- Un modelo de 7B a veces redacta de forma poco natural e **inventa detalles**
  que no están en la carta (por ejemplo, decir que un plato es «muy popular»).
  Por eso los datos duros nunca los escribe el modelo.
- Las **restricciones no se deducen del texto**: si el cliente las menciona en el
  chat («mi amigo es celíaco»), no se aplican hasta que usa `/restricciones`.
  Tampoco se contemplan mesas con restricciones distintas; en la interfaz web se
  resolverá con selectores o etiquetando la compatibilidad de cada plato.
- El modelo de 7B **imita sus respuestas anteriores** y a veces se contradice en la
  redacción (por ejemplo, decir «no hay pastas» y ofrecer ñoquis). Por eso el
  historial se reinicia al cambiar de restricciones y los datos duros nunca los
  escribe el modelo.
- La detección de palabras clave es una lista fija que habrá que ampliar con
  más pruebas.
- Los datos de alérgenos de la carta son ficticios: **no sirven como información real**.

## Próximos pasos

- [ ] API con FastAPI (`POST /chat`, sesiones con historial)
- [ ] Respuestas estructuradas: texto + platos recomendados con precio y alérgenos
- [ ] Interfaz web con widget de chat y tarjetas de platos
- [ ] Tests automáticos con los casos de la tabla anterior
- [ ] Mesas con restricciones mixtas: etiquetar la compatibilidad de cada plato en
      vez de ocultarlo
- [ ] Comparativa de calidad entre Qwen 7B local y Gemini
- [ ] Protección frente a *prompt injection* y límite de uso
- [ ] Despliegue con Docker y demo en línea
