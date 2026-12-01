# Brasas del Plata · Asistente de IA para restaurante

![Tests](https://github.com/JuanIgnacioHer98/restaurante-chatbot-ia/actions/workflows/tests.yml/badge.svg)

Asistente que recomienda platos de una carta según la situación del cliente
(«voy con niños», «tengo mucha hambre», «una cena romántica»), respetando sus
alergias, su dieta y su presupuesto. Funciona como **página web** (React) con carta
filtrable y chat, como **API REST** (FastAPI) y por consola.

> **Proyecto de portfolio, pensado para ejecutarse en local** (con Ollama, sin servicios
> de pago ni claves). Backend, web y tests están completos, con integración continua. No
> hay demo en línea a propósito. La carta y el restaurante son **ficticios**.

![Página web del restaurante con la carta](img/web.png)

![Chat de la web recomendando platos](img/chat.png)

![Demostración: la web con alergia al gluten y una recomendación del chat](img/demo.gif)

<details>
<summary>Versión de consola</summary>

![Conversación con el chatbot en consola](img/consola.png)

</details>

## Qué demuestra este proyecto

- **Una aplicación de IA que no se fía del modelo.** Los datos críticos (alérgenos,
  precios, horario) los resuelve el código, y una guardia descarta cualquier respuesta
  del modelo que nombre un plato incompatible. [Cómo y por qué](#decisiones-de-diseño).
- **RAG real con un modelo local pequeño** (Qwen 2.5 7B + bge-m3 + ChromaDB), con umbrales
  de relevancia calibrados con mediciones y no a ojo.
- **Un backend con criterio de producción:** API FastAPI, sesiones con caducidad, CORS
  explícito, límites de uso, errores que no filtran detalles internos.
- **Una web React con varios archivos:** componentes, hooks propios, accesibilidad,
  y sin guardar datos de salud en el navegador.
- **Pruebas que se comprueban a sí mismas:** 236 tests de backend y 83 de la web, validados
  rompiendo el código a propósito (*mutation testing* manual), y un CI con tres tareas
  que ejecuta la web contra la API real.
- **Revisión de la salida de los modelos con datos reales:** las respuestas de Qwen y de
  Gemini revelaron fallos que los tests no veían, y quedaron como tests.

## Qué hace

- Recomienda platos en lenguaje natural a partir de una carta de 30 platos.
- Filtra por **alérgenos, dieta (vegetariana/vegana) y precio máximo**.
- Responde **sin usar el modelo** a lo que puede resolver el código, porque ahí una
  invención sería un error y no un detalle de estilo:
  - el **horario**,
  - la **ficha de un plato** («¿qué incluye la parrillada?»),
  - el **listado de un tipo de plato** («¿qué pastas tienen?»),
  - la explicación de por qué un tipo de plato **no es compatible** con tus restricciones.
- **Vigila al propio modelo:** si su respuesta nombra un plato que no cumple las
  restricciones del cliente, la descarta y responde con una lista segura.
- Devuelve **datos estructurados** (platos con precio y alérgenos) además del texto,
  para poder mostrarlos como tarjetas.
- Rechaza con amabilidad lo que no tiene que ver con el restaurante.
- La **web** muestra la carta con filtros por categoría, alergias, dieta y presupuesto,
  y un chat que usa esas mismas restricciones. Los platos recomendados aparecen como
  tarjetas con su precio y sus alérgenos.
- Funciona **100 % en local** (Ollama), sin enviar datos a servicios externos.

### Ejemplo en consola

```
Alergias o intolerancias (separadas por comas): gluten

Tú: Hola, me gustaría algún plato contundente
Bot: Te recomiendo el costillar de ternera asado a fuego lento o la parrillada
para dos personas. Ambos platos son muy contundentes y perfectos para disfrutar
de una buena comida a la parrilla.
(Aviso: confirma siempre los alérgenos con el personal del restaurante.)
```

### Ejemplo con la API

Se crea una conversación con las restricciones del cliente y se le envían mensajes:

```http
POST /sesiones
{"alergenos": ["gluten"]}

→ 201
{"sesion_id": "ad76e973a8634f7a95a4762cdd2e793a",
 "restricciones": "Restricciones activas: sin gluten."}
```

```http
POST /chat
{"sesion_id": "ad76e973a8634f7a95a4762cdd2e793a",
 "mensaje": "¿Qué incluye la parrillada para dos personas?"}

→ 200
{
  "tipo": "detalle_plato",
  "texto": "Parrillada para dos personas (46,00 €). Surtido de la parrilla: chorizo criollo, morcilla, costillar, entraña y pollo, con chimichurri casero. Para compartir en la mesa. Ingredientes: chorizo de cerdo, morcilla, costillar de ternera, entraña de ternera, pollo, chimichurri, vinagre de vino. Alérgenos: sulfitos.",
  "platos": [{"id": "par-06", "nombre": "Parrillada para dos personas", "precio": 46.0, "alergenos_texto": ["sulfitos"], "...": "..."}],
  "categorias_excluidas": [],
  "aviso_alergenos": true,
  "aviso": "Confirma siempre los alérgenos con el personal del restaurante.",
  "restricciones": "Restricciones activas: sin gluten."
}
```

*(Respuesta real, con la lista de `platos` abreviada.)* Con esas mismas restricciones,
«¿Qué pastas tienen?» devuelve `"tipo": "categoria_excluida"` y explica que las
pastas contienen gluten, sin llamar al modelo.

## Cómo funciona

La lógica vive en un único módulo (`servicio.py`) que usan tanto la consola como la
API, de modo que se comportan igual.

```mermaid
flowchart LR
    W["Web (React)"] -- HTTP --> A["API REST (FastAPI)"]
    A --> S["servicio.py"]
    C["Consola"] --> S
    S --> V[("ChromaDB + bge-m3<br/>búsqueda de platos")]
    S --> M["Qwen 2.5 7B (Ollama)<br/>o Gemini<br/>redacta la respuesta"]
```

La web no contiene lógica de recomendación: solo muestra lo que devuelve la API.
Los filtros y las reglas de seguridad viven en el servidor, donde el navegador no
puede saltárselos.

Cada mensaje sigue este orden y se detiene en el primer paso que lo resuelve:

1. **Horario** → lo responde el código.
2. **Pregunta sobre un plato concreto** («¿qué lleva la provoleta?») → ficha sacada de
   la carta. Si hay dos platos posibles, pregunta a cuál se refiere.
3. **Listado de un tipo de plato** («¿qué postres hay?») → lista sacada de la carta;
   si las restricciones lo excluyen todo, lo explica.
4. **Recomendación** → se seleccionan candidatos (por categoría y por búsqueda
   semántica), se filtran por código y el modelo redacta la respuesta solo con ellos.
5. **Guardia de salida** → si el texto del modelo nombra un plato incompatible con el
   cliente, se descarta y se sustituye por una lista segura.

Es una arquitectura **RAG** (Retrieval-Augmented Generation) a la que se le añadieron
capas de control en código.

## Decisiones de diseño

**Los datos críticos salen del código, no del modelo.** Un modelo local de 7B puede
ignorar una regla del prompt, pero no puede saltarse un filtro en Python. Por eso
los alérgenos, los precios, los horarios y los listados nunca los escribe el modelo.

**Seguridad en capas.** Aplicado a los alérgenos:

1. *Antes del modelo:* los candidatos ya vienen filtrados por alérgenos, dieta y precio.
2. *Durante:* el modelo solo ve platos válidos y no puede inventar datos de la carta.
3. *Después:* la guardia de salida reconoce los platos que nombra y descarta la
   respuesta si alguno no cumple las restricciones.
4. *Siempre:* el aviso de «confirma los alérgenos con el personal» lo añade el código.

**Las tarjetas son más estrictas que la guardia.** Al revisar respuestas reales de Gemini
y de Qwen aparecieron tarjetas de platos que el bot no había recomendado: al describir la
tabla de embutidos con «jamón cocido y queso curado», la guardia reconocía también la
empanada de jamón y queso. Para la seguridad eso es correcto (prefiere pasarse de
cauta), pero para el cliente es confuso. Por eso la guardia y las tarjetas usan
funciones distintas: la guardia vigila todo lo que el texto *podría* nombrar, y las
tarjetas muestran solo lo que *recomienda*, sin los platos que solo aparecen como
ingredientes de otro. Un plato dicho por su nombre completo se reconoce siempre. Las
respuestas reales quedaron como tests (`tests/test_salida_real.py`).

La guardia **falla hacia el lado seguro**: si descarta una frase correcta (por ejemplo,
«la milanesa no te conviene porque lleva gluten»), el cliente recibe una lista segura,
nunca un plato peligroso.

**Límites de uso, por si algún día se publica.** Un modelo de pago (o la cuota gratuita de
Gemini) no puede quedar a merced de cualquiera. Hay cuatro protecciones, todas
configurables y desactivables con `0`:

- **Por IP:** máximo de mensajes por minuto y de conversaciones nuevas por hora. Se
  comprueba *antes* de buscar la sesión, así que también frena las peticiones con sesiones
  inventadas. Responde `429` con `Retry-After`.
- **Por conversación:** máximo de mensajes. Un mensaje que falla (modelo caído) no gasta
  ninguno.
- **Cupo diario global de llamadas al modelo** (`CUPO_MODELO_DIARIO`): al agotarse, el
  asistente avisa de que ha llegado a su límite de hoy y **la carta, el horario y las
  fichas de plato siguen funcionando**, porque no usan el modelo.
- **IP real tras un proxy:** solo si `CONFIAR_EN_PROXY=1` se lee `X-Forwarded-For`, y se
  usa la *última* entrada, la que añadió el proxy. Las anteriores las escribe el cliente
  y se pueden falsificar; sin proxy de confianza se ignora la cabecera entera.

Los contadores viven en memoria, igual que las sesiones.

**Una sesión caducada nunca se recrea en silencio.** Si la sesión no existe, la API
devuelve `404` en lugar de crear una nueva: una sesión nueva no tendría las
restricciones del cliente y podría ofrecerle platos con sus alérgenos. El cliente
debe volver a indicarlas.

**Las restricciones solo cambian de forma explícita.** Quitar una alergia a partir de
texto libre sería arriesgado: malinterpretar «yo no tengo problemas con el gluten»
podría mostrarle gluten a un celíaco. Se cambian con `/restricciones` (consola) o
`PUT /sesiones/{id}/restricciones` (API), y el historial se reinicia al hacerlo.

**La web, en el navegador.** Decisiones del frontend:

- **Las restricciones (alergias, dieta) solo viven en memoria.** Son datos de salud:
  no se guardan en `localStorage`, cookies ni URL. Al recargar la página se pierden
  a propósito.
- **Todo el texto se pinta como elementos de React**, nunca como HTML. Lo que
  responda el modelo no puede inyectar código en la página.
- **Si la sesión caduca (`404`)**, la web crea otra con *las mismas restricciones* y
  reintenta el mensaje una sola vez. Nunca queda una conversación sin filtros.
- **Un solo mensaje a la vez:** un `ref` bloquea el doble envío aunque el usuario
  pulse dos veces antes de que React repinte.
- **La carga de la carta se cancela** (`AbortController`) si cambian las restricciones antes
  de que llegue la respuesta, para que una respuesta lenta no pise a una más reciente.
- **Accesible:** roles ARIA en el registro del chat, foco gestionado al abrir y cerrar
  la ventana, y uso completo con teclado.
- **CORS con orígenes explícitos**, nunca `*`: la API solo acepta llamadas desde las
  webs indicadas en `CORS_ORIGINS`.

**El modelo imita lo que ve.** Con un modelo pequeño aparecieron tres problemas
reales, y cada uno se resolvió quitando trabajo al modelo o cambiando cómo se le pide:

- Imitaba sus respuestas anteriores aunque ya no fueran válidas → el historial se
  reinicia al cambiar de restricciones.
- Repetía las frases que se le prohibían («no tenemos pastas», «restricciones del
  cliente») → el prompt se reescribió en positivo, sin nombrar lo que no debe decir.
- Creía que los candidatos eran toda la carta → lo que no puede ofrecerse lo explica
  el código, y las consultas de datos no pasan por el modelo.

**Filtro de relevancia híbrido (distancia + palabras clave).** La búsqueda semántica
siempre devuelve «los platos más parecidos», aunque la pregunta no tenga relación
(por ejemplo, fútbol). Se rechaza si el plato más cercano supera un umbral de
distancia. Los umbrales se calibraron con mediciones reales (menor distancia = más
parecido):

| Pregunta | Distancia al plato más cercano |
|---|---|
| «Qué me recomiendas para los niños» | 0,53 |
| «Tengo mucha hambre» | 0,52 |
| «Una cena romántica» | 0,55 |
| «Hola, ¿qué es lo más rico que tienen?» | 0,61 |
| «¿Cómo está el tiempo hoy?» | 0,61 |
| «Cuéntame un chiste» | 0,62 – 0,63 |
| «¿Quién es el líder de la Premier League?» | 0,73 |

Las preguntas vagas sobre comida («lo más rico») quedan tan lejos como las que no
tienen relación, así que un único umbral no las separa: `UMBRAL_DISTANCIA = 0.60` y,
si el mensaje contiene palabras de comida, `UMBRAL_CON_PALABRAS = 0.70`. Estos
valores dependen del modelo de embeddings y del texto indexado: si cambias alguno, hay
que recalibrar.

**El modelo está aislado en `llm.py`.** El resto del código solo llama a
`generar_respuesta()` y `obtener_embeddings()`, de modo que cambiar de proveedor se
hace desde el `.env`.

**Carta validada.** `validar_carta.py` comprueba campos, tipos y coherencia (un plato
«sin gluten» no puede tener gluten entre sus alérgenos; uno vegano no puede llevar
lácteos ni huevo).

## API

Documentación interactiva en `http://127.0.0.1:8000/docs` al arrancar el servidor.

| Endpoint | Para qué |
|---|---|
| `GET /salud` | Comprobar que la API funciona |
| `GET /horario` | Horario del restaurante |
| `GET /carta?alergenos=gluten&dieta=vegano&precio_max=15` | Carta filtrada por restricciones |
| `POST /sesiones` | Crear una conversación (con restricciones opcionales) |
| `PUT /sesiones/{id}/restricciones` | Cambiar las restricciones y reiniciar el historial |
| `POST /chat` | Enviar un mensaje: `{"sesion_id": "...", "mensaje": "..."}` |

El campo `tipo` de la respuesta de `/chat` indica cómo se resolvió el mensaje:
`recomendacion`, `detalle_plato`, `listado_categoria`, `aclaracion`, `horario`,
`categoria_excluida` o `fuera_de_tema`.

La API solo acepta peticiones del navegador desde los orígenes de `CORS_ORIGINS`
(por defecto, `http://localhost:5173`, el servidor de desarrollo de la web).

Códigos de error: `422` datos inválidos (alérgeno desconocido, mensaje vacío o de más
de 500 caracteres), `404` sesión inexistente o caducada, `429` límite de uso superado (con la cabecera
`Retry-After`), `503` modelo no disponible, cupo diario agotado o demasiadas conversaciones
activas. Los errores internos no se muestran al cliente.

## Stack

- **Python 3.12 o superior**
- **FastAPI** + **Uvicorn** para la API
- **Ollama** con `qwen2.5:7b` (respuestas) y `bge-m3` (embeddings multilingües)
- **ChromaDB** como base de datos vectorial
- **React 19** + **Vite** (JavaScript) para la web
- **pytest** (backend), **Vitest** + **Testing Library** (web) y **GitHub Actions**
- **Gemini** como proveedor alternativo (*experimental, sin validar todavía*)

## Instalación y uso

Requisitos: [Ollama](https://ollama.com), Python 3.12 o superior y, para la web,
[Node.js](https://nodejs.org) 22 o superior. Con un
modelo de 7B, una GPU con 8 GB de VRAM va bien; con menos, prueba `qwen2.5:3b`.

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
```

**Consola:**

```bash
python recomendar.py
```

Comandos dentro del chat: `/carta` (platos compatibles con tus restricciones),
`/restricciones` (cambiarlas sin reiniciar) y `salir`.

**API:**

```bash
uvicorn api:app --reload
```

y abre `http://127.0.0.1:8000/docs`. La terminal queda ocupada mientras el servidor
está encendido; para apagarlo, `Ctrl + C`. Con `--reload` el servidor se reinicia al
guardar un archivo y **se pierden las sesiones** (viven en memoria).

**Web** (con la API encendida, en otra terminal):

```bash
cd frontend
npm install
npm run dev
```

y abre `http://localhost:5173`. La web busca la API en `http://localhost:8000`; para
usar otra dirección, copia `frontend/.env.example` como `frontend/.env.local` y cambia
`VITE_API_URL`.

### Ver la web sin instalar Ollama

Para curiosear sin descargar modelos, `scripts/servidor_de_pruebas.py` arranca la API
con embeddings falsos y el modelo apagado:

```bash
python scripts/servidor_de_pruebas.py     # terminal 1
cd frontend && npm install && npm run dev # terminal 2
```

Funcionan la carta con todos sus filtros, el horario, las fichas de plato y los listados
por categoría, porque los resuelve el código. Las **recomendaciones libres necesitan
Ollama**: aquí responden que no son del tema, porque los vectores son falsos.

### Variables de entorno (`.env`)

| Variable | Valor por defecto | Para qué |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` o `gemini` |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Modelo de chat |
| `EMBEDDING_MODEL` | `bge-m3` | Modelo de embeddings (si lo cambias, vuelve a ejecutar `indexar.py`) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | vacío | Solo si usas Gemini |
| `SESION_TTL_MIN` | `30` | Minutos de inactividad antes de que caduque una sesión |
| `SESIONES_MAX` | `500` | Máximo de conversaciones activas |
| `LIMITE_CHAT_POR_MIN` | `12` | Mensajes por minuto y por IP (`0` = sin límite) |
| `LIMITE_SESIONES_POR_HORA` | `20` | Conversaciones nuevas por hora y por IP |
| `MENSAJES_POR_SESION` | `40` | Máximo de mensajes en una misma conversación |
| `CUPO_MODELO_DIARIO` | `0` | Llamadas al modelo al día entre todos los clientes. Con la cuota gratuita de Gemini, pon un valor por debajo de la cuota (por ejemplo, `15`) |
| `CONFIAR_EN_PROXY` | `0` | Pon `1` solo si la API está detrás de un proxy de confianza (Railway, Render, nginx...) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Webs autorizadas a llamar a la API, separadas por comas. En producción, la dirección real de la web |
| `DEBUG` | `0` | Con `1`, muestra las distancias de la búsqueda (para calibrar umbrales) |

## Tests

**Backend** (pytest):

```bash
pip install -r requirements-dev.txt
pytest
```

236 tests que **no necesitan Ollama ni internet**: sustituyen los modelos por versiones
falsas, así que se ejecutan en un par de segundos y también en CI. Cubren la carta y su
validador, los detectores de intención, el reconocimiento de platos, los listados y las
fichas, las sesiones (caducidad, máximo, concurrencia), todos los endpoints de la API
y el flujo completo de la consola.

Incluyen una **prueba de seguridad en el peor caso**: para cada alérgeno de la carta se
simula un modelo que menciona la carta entera y se comprueba que ni las tarjetas ni el
texto que recibe el cliente contienen un plato con ese alérgeno.

Los tests validan la **lógica** del proyecto; la calidad de la redacción del modelo y
de la búsqueda con embeddings reales se evalúa a mano (ver abajo).

**Web** (Vitest + Testing Library, desde `frontend/`):

```bash
npm test
```

77 pruebas con la API simulada (`fetch` falso): la carta y sus filtros, el chat
(envío, errores y límites de uso, reintento, recuperación de sesión caducada, doble envío), el panel de
restricciones y el cliente HTTP. Comprueban también la seguridad: que las restricciones
no se guarden en el navegador y que el texto del modelo no se interprete como HTML.

Otras 6 pruebas de **integración** conectan la web con la **API real** (con embeddings
falsos y sin modelo, para no depender de Ollama). Se activan con `API_REAL=1`:

```powershell
# Terminal 1 (raíz del proyecto)
python scripts/servidor_de_pruebas.py
# Terminal 2 (carpeta frontend)
$env:API_REAL=1; npm test        # Linux/Mac: API_REAL=1 npm test
```

Total: **236 + 83 pruebas**. Los tests de la web se validaron con *mutaciones*: se
rompe el código a propósito (por ejemplo, quitar el reintento tras un `404` de sesión caducada) y se
comprueba que algún test falla.

### Integración continua

GitHub Actions ejecuta tres tareas en cada `push` y `pull request`:

1. **`backend`**: `pytest`.
2. **`web`**: `npm ci`, lint, pruebas y `build` de producción.
3. **`integracion`**: arranca la API de pruebas y ejecuta las 83 pruebas de la web
   contra ella. Solo empieza si las dos anteriores pasan.

## Estructura

```
├── datos/carta.json     # carta ficticia: 30 platos
├── config.py            # rutas, modelos, umbrales, alérgenos y sesiones
├── llm.py               # acceso a los modelos (Ollama / Gemini)
├── servicio.py          # lógica del asistente (la usan la consola y la API)
├── sesiones.py          # gestor de sesiones en memoria
├── limites.py           # límites de uso: por IP y cupo diario del modelo
├── api.py               # API REST con FastAPI
├── recomendar.py        # cliente de consola
├── indexar.py           # carta → vectores → ChromaDB
├── validar_carta.py     # comprobación de coherencia de la carta
├── tests/               # 236 tests con pytest
├── scripts/
│   └── servidor_de_pruebas.py   # API real sin modelos, para las pruebas de integración
├── frontend/            # web (React + Vite)
│   └── src/
│       ├── componentes/ # cabecera, carta, tarjetas, restricciones y chat/
│       ├── hooks/       # useCarta (carga y filtros) y useChat (sesión y mensajes)
│       ├── datos/       # textos y constantes del restaurante
│       ├── pruebas/     # 83 pruebas con Vitest
│       └── api.js       # único módulo que habla con la API
├── .github/workflows/   # integración continua (3 tareas)
├── requirements.txt
├── requirements-dev.txt
└── .env.example
```

## Pruebas manuales con el modelo real

`python scripts/probar_modelo.py` lanza 6 preguntas que llegan al modelo configurado en
el `.env` (Ollama o Gemini) y muestra, para cada una, si el modelo llegó a nombrar un
plato incompatible con las restricciones antes de que la guardia de salida lo corrigiera,
y si usó expresiones argentinas. Sirve para comparar proveedores con los mismos casos.

Lo que los tests automáticos no pueden comprobar: cómo responde Qwen con la búsqueda
real de `bge-m3`.

| Caso | Cómo se resuelve | Resultado |
|---|---|---|
| Alergia `gluten` + «algo contundente» | Modelo, con candidatos filtrados | Correcto: ningún plato con gluten |
| «¿Qué horarios tienen?» | Código | Correcto |
| «Cuéntame un chiste» | Código (filtro de relevancia) | Rechazo amable |
| «¿Quién es el líder de la Premier League?» | Código (filtro de relevancia) | Rechazo amable |
| «Hola, ¿qué es lo más rico que tienen?» | Modelo | Recomendación correcta |
| «¿Qué incluye la parrillada para dos personas?» | Código (ficha del plato) | Correcto |
| «¿Qué lleva la milanesa napolitana?» | Código | Pregunta a cuál se refiere (hay dos) |
| Con `gluten`: «¿qué pastas tienen?» | Código | Explica que no son compatibles |
| Sin restricciones: «¿qué pastas tienen?» | Código (listado) | Ñoquis, raviolis y canelones |

## Comparativa Qwen 2.5 7B y Gemini

Con `scripts/probar_modelo.py` se lanzaron las mismas 6 preguntas a Qwen 2.5 7B (local) y a
Gemini 3.5 Flash-Lite (API). **Muestra pequeña: orienta, no demuestra.**

| | Qwen 2.5 7B (local) | Gemini 3.5 Flash-Lite |
|---|---|---|
| Platos incompatibles nombrados | 0 de 6 | 0 de 6 |
| Respuestas corregidas por la guardia | 0 | 0 |
| Expresiones argentinas | 0 | 0 |
| Redacción | Correcta, con tropiezos («¿Te apetecen algo más?», frases sin verbo) | Natural y fluida, algo efusiva |
| Fidelidad a la carta | Buena | Buena: lo que afirma de cada plato coincide con `carta.json` |
| Coste | Gratis, necesita GPU | Cuota gratuita limitada |

Lo más útil salió de revisar las respuestas, no de las cifras: los dos modelos provocaron
tarjetas de platos que no habían recomendado, y ambos nombraron «patatas fritas» sin que la
guardia lo reconociera. Ambos fallos eran del código, ya están corregidos y tienen sus tests.

## Limitaciones conocidas

- **La redacción del modelo de 7B es irregular:** a veces abre con un «Hola!» que no
  procede, se contradice o usa frases torpes. Por eso los datos duros nunca los
  escribe el modelo.
- **Las sesiones viven en memoria:** se pierden al reiniciar el servidor y no se
  comparten entre varios procesos. Para producción harían falta Redis o una base de datos.
- **No hay autenticación.** Los límites de uso son por IP: varias personas tras la misma
  red comparten cuota, y quien cambie de IP obtiene una nueva. Con varios procesos del
  servidor, cada uno llevaría su propia cuenta (haría falta Redis).
- **CORS depende de la configuración:** si publicas la web en otra dirección, hay que
  añadirla a `CORS_ORIGINS` o el navegador bloqueará las llamadas.
- **Las restricciones se pierden al recargar la web.** Es intencionado (son datos de
  salud), pero obliga al cliente a indicarlas de nuevo.
- **La web no se ha probado en navegadores reales ni en móvil con herramientas
  automáticas;** las pruebas usan jsdom, que no calcula estilos ni diseño.
- **No se resuelven referencias** como «¿y qué lleva esa?»: el código no sabe a qué
  plato se refiere y lo pasa al modelo, que puede fallar.
- **Las restricciones no se deducen del texto:** si el cliente dice «mi amigo es
  celíaco», no se aplican hasta que usa `/restricciones`. Tampoco se contemplan mesas
  con restricciones distintas.
- **El reconocimiento de platos funciona por palabras, no por sentido.** Un plato
  nuevo con un nombre muy parecido a otro podría exigir revisar el umbral
  (`UMBRAL_MENCION`).
- **La guardia puede descartar frases correctas** (falla hacia el lado seguro).
- **Los umbrales de relevancia están calibrados** para `bge-m3` y el texto indexado actual.
- Los datos de alérgenos de la carta son ficticios: **no sirven como información real**.

## Hecho y por hacer

No está previsto desplegarlo: es un proyecto para ejecutar en local. Estas serían las
siguientes mejoras de código.


- [x] API con FastAPI: sesiones, historial por conversación y `POST /chat`
- [x] Respuestas estructuradas: texto + platos recomendados con precio y alérgenos
- [x] Guardia de salida contra platos incompatibles
- [x] Tests automáticos e integración continua
- [x] Interfaz web con carta filtrable, widget de chat y tarjetas de platos
- [x] Pruebas de la web y de integración con la API real
- [x] Límites de uso (por IP, por conversación y cupo diario del modelo)
- [x] Primera comparativa de calidad entre Qwen 7B local y Gemini
- [ ] Mesas con restricciones mixtas: etiquetar la compatibilidad de cada plato en
      vez de ocultarlo
- [ ] Recordar el último plato mencionado para resolver «¿y esa qué lleva?»
- [ ] Comparativa más amplia entre modelos (más casos, y una puntuación manual de la redacción)
- [ ] Sesiones persistentes (Redis)
