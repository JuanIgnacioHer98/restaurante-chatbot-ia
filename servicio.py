"""
servicio.py
Lógica del asistente del restaurante, SIN input() ni print() (salvo el modo DEBUG).
Así la pueden usar tanto la consola (recomendar.py) como la API (api.py, Fase 2).

El Asistente no recuerda nada entre mensajes: la conversación vive en una
Sesion (restricciones del cliente + historial) que gestiona quien lo llama:
la consola tiene una sola sesión y la API tendrá una por usuario.
"""
import json
import logging
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import chromadb

from config import (
    ALERGENOS_VALIDOS,
    CATEGORIAS_POR_PALABRAS,
    DEBUG,
    ETIQUETAS_ALERGENOS,
    MAX_PLATOS_CONTEXTO,
    N_RESULTADOS,
    NOMBRES_CATEGORIAS,
    NOMBRE_COLECCION,
    RUTA_CARTA,
    RUTA_CHROMA,
    UMBRAL_CON_PALABRAS,
    UMBRAL_DISTANCIA,
)
from llm import generar_respuesta, obtener_embeddings

logger = logging.getLogger("servicio")


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------
def cargar_carta() -> dict:
    with open(RUTA_CARTA, encoding="utf-8") as f:
        return json.load(f)


def crear_system_prompt(restaurante: dict) -> str:
    """Instrucciones fijas del bot: personalidad y reglas. Mantenlas cortas y claras."""
    return (
        f"Eres el asistente virtual de «{restaurante['nombre']}», un restaurante "
        f"de {restaurante['tipo_cocina'].lower()} en {restaurante['ciudad']}. "
        f"Horario: {restaurante['horario']}.\n"
        "Reglas:\n"
        "1. Recomienda SOLO platos de la lista que aparece en el mensaje del cliente.\n"
        "2. No inventes platos, ingredientes ni precios.\n"
        "3. Recomienda entre 1 y 3 platos y explica brevemente por qué encajan "
        "con la situación del cliente.\n"
        "4. Si la lista no tiene nada adecuado, dilo con sinceridad.\n"
        "5. Responde en español de España, con tono cercano y en un máximo de "
        "5 frases.\n"
        "6. Si el cliente tiene alergias, recuérdale que confirme los alérgenos "
        "con el personal.\n"
        "7. No inventes datos que no estén en la lista, como popularidad, "
        "ventas, opiniones de clientes u ofertas.\n"
        "8. Si el cliente pide algo que no ves en la lista, ofrécele lo más "
        "parecido que sí aparece.\n"
        "9. Escribe solo en español de España.\n"
        "10. Háblale siempre de tú.\n"
        "11. Habla como un camarero cercano: ofrece los platos directamente, "
        "sin hablar de listas ni de cómo funciona el sistema."
    )


# ---------------------------------------------------------------------------
# Perfil del cliente y sesión
# ---------------------------------------------------------------------------
def crear_perfil(alergenos=(), dieta: str = "", precio_max: float | None = None) -> dict:
    """
    Crea y VALIDA el perfil del cliente. Lanza ValueError si algún dato no es válido,
    para que la consola y la API (que devolverá un error 422) lo traten a su manera.
    """
    alergenos = {a.strip().lower() for a in alergenos if a.strip()}
    desconocidos = alergenos - ALERGENOS_VALIDOS
    if desconocidos:
        raise ValueError(f"Alérgenos no reconocidos: {sorted(desconocidos)}")

    dieta = dieta.strip().lower()
    if dieta not in ("", "vegetariano", "vegano"):
        raise ValueError("La dieta debe ser 'vegetariano', 'vegano' o estar vacía")

    if precio_max is not None and precio_max <= 0:
        raise ValueError("El precio máximo debe ser mayor que 0")

    return {"alergenos": alergenos, "dieta": dieta, "precio_max": precio_max}


@dataclass
class Sesion:
    """Estado de UNA conversación: restricciones activas + historial de mensajes."""

    perfil: dict = field(default_factory=crear_perfil)
    historial: list = field(default_factory=list)  # solo pregunta/respuesta, sin platos

    def cambiar_perfil(self, perfil: dict) -> None:
        """Cambia las restricciones y reinicia el historial: las respuestas anteriores
        se dieron bajo otras restricciones y el modelo las imitaría."""
        self.perfil = perfil
        self.historial.clear()


def resumen_perfil(perfil: dict) -> str:
    """Texto corto con las restricciones activas, para que el cliente sepa qué se aplica."""
    partes = []
    if perfil["alergenos"]:
        partes.append("sin " + ", ".join(ETIQUETAS_ALERGENOS[a] for a in sorted(perfil["alergenos"])))
    if perfil["dieta"]:
        partes.append(perfil["dieta"])
    if perfil["precio_max"] is not None:
        partes.append(f"hasta {perfil['precio_max']:.2f} €")
    return "Restricciones activas: " + (", ".join(partes) if partes else "ninguna") + "."


def cumple_perfil(plato: dict, perfil: dict) -> bool:
    """True si el plato respeta los alérgenos, la dieta y el precio del cliente."""
    if perfil["alergenos"] & set(plato["alergenos"]):
        return False
    if perfil["dieta"] == "vegano" and not plato["vegano"]:
        return False
    if perfil["dieta"] == "vegetariano" and not plato["vegetariano"]:
        return False
    if perfil["precio_max"] is not None and plato["precio"] > perfil["precio_max"]:
        return False
    return True


def construir_filtro(perfil: dict) -> dict | None:
    """
    Convierte el perfil en un filtro de Chroma sobre los metadatos.
    Chroma exige un solo filtro tal cual o varios dentro de {"$and": [...]}.
    Los alérgenos NO se filtran aquí (son una lista) sino en buscar_platos().
    """
    condiciones = []
    if perfil["dieta"] == "vegano":
        condiciones.append({"vegano": True})
    elif perfil["dieta"] == "vegetariano":
        condiciones.append({"vegetariano": True})
    if perfil["precio_max"] is not None:
        condiciones.append({"precio": {"$lte": perfil["precio_max"]}})

    if not condiciones:
        return None
    if len(condiciones) == 1:
        return condiciones[0]
    return {"$and": condiciones}


# ---------------------------------------------------------------------------
# Detección de intenciones y búsqueda
# ---------------------------------------------------------------------------
def parece_pregunta_de_comida(texto: str) -> bool:
    """Detecta mensajes que piden comida aunque no nombren ningún plato."""
    patron = (
        r"\b(recomiend\w*|recomend\w*|sugier\w*|sugerenc\w*|rico\w*|sabros\w*|"
        r"mejor|probar|plato\w*|comer|comida|cenar|cena|almorz\w*|hambre|"
        r"apetec\w*|carta|men[uú]|postre\w*|entrante\w*|t[ií]pic\w*|popular\w*|"
        r"qu[eé] (tienen|ten[eé]is|ten[eé]s|hay))\b"
    )
    return re.search(patron, texto.lower()) is not None


def es_pregunta_de_horario(texto: str) -> bool:
    """Detecta preguntas sobre el horario con palabras clave (sin usar el modelo)."""
    patron = r"\b(horarios?|horas?|abre[ns]?|abr[ií]s|abiert[oa]s?|cierra[ns]?|cerr[aá]is)\b"
    return re.search(patron, texto.lower()) is not None


def categorias_pedidas(texto: str) -> list[str]:
    """Categorías de la carta que el cliente menciona (carne, pasta, postre...)."""
    texto = texto.lower()
    return [
        categoria
        for categoria, patron in CATEGORIAS_POR_PALABRAS.items()
        if re.search(rf"\b({patron})\b", texto)
    ]


PALABRAS_VACIAS = {"de", "del", "la", "las", "el", "los", "a", "al", "con", "y",
                   "para", "en", "un", "una", "por", "que", "su", "sus", "lo"}


def _normalizar(texto: str) -> str:
    """Minúsculas y sin tildes (ñ -> n), para comparar textos sin fallos de ortografía."""
    texto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def _secuencia_tokens(texto: str) -> list[str]:
    """Palabras significativas EN ORDEN: sin tildes, sin palabras vacías, plural simplificado."""
    palabras = re.findall(r"[a-z0-9]+", _normalizar(texto))
    return [
        p[:-1] if len(p) > 4 and p.endswith("s") else p
        for p in palabras
        if len(p) > 2 and p not in PALABRAS_VACIAS
    ]


def _tokens(texto: str) -> set[str]:
    return set(_secuencia_tokens(texto))


def es_pregunta_de_detalle(texto: str) -> bool:
    """Detecta preguntas sobre un plato concreto (qué lleva, cuánto cuesta, si pica...)."""
    patron = (
        r"\b(incluy\w*|lleva\w*|llevan|contiene\w*|ingredientes?|compone\w*|"
        r"trae\w*|viene\w*|qu[eé] es|de qu[eé]|cu[aá]nto (cuesta|vale|es)|precio|"
        r"cuesta|vale|pica\w*|picante|al[eé]rgenos?|gluten|lactosa|porci[oó]n|tarda\w*)\b"
    )
    return re.search(patron, texto.lower()) is not None


def es_pregunta_de_listado(texto: str) -> bool:
    """
    Detecta peticiones de VER los platos de un tipo ("¿qué pastas tenéis?", "postres").
    Si el cliente pide una recomendación o habla de su situación, no es un listado:
    eso lo redacta el modelo.
    """
    t = texto.lower()
    if re.search(r"\b(recomiend\w*|recomend\w*|sugier\w*|sugerenc\w*|prefer\w*|"
                 r"mejor|rico\w*|apetec\w*|hambre)\b", t):
        return False
    patron = (
        r"\b(qu[eé]|cu[aá]les|opciones|tiene\w*|ten[eé]is|ten[eé]s|hay|ofrec\w*|"
        r"sirv\w*|muestra\w*|list\w*|carta)\b"
    )
    return re.search(patron, t) is not None


def buscar_platos_nombrados(carta: dict, texto: str) -> list[dict]:
    """
    Platos de la carta que el mensaje nombra. Cada palabra del nombre de un plato
    pesa más cuanto menos platos la comparten ("parrillada" identifica un plato;
    "parrilla" no). Devuelve [] si no hay ninguno claro y varios si hay empate.
    """
    tokens_texto = _tokens(texto)
    tokens_plato = {
        p["id"]: _tokens(re.sub(r"\([^)]*\)", "", p["nombre"])) for p in carta["platos"]
    }
    frecuencia = Counter(t for ts in tokens_plato.values() for t in ts)
    puntuados = sorted(
        (
            (sum(1 / frecuencia[t] for t in tokens_plato[p["id"]] & tokens_texto), p)
            for p in carta["platos"]
        ),
        key=lambda x: -x[0],
    )
    mejor = puntuados[0][0]
    if mejor < 0.55:
        return []
    return [p for puntos, p in puntuados if puntos >= mejor - 0.15]


UMBRAL_MENCION = 0.55


def platos_mencionados(carta: dict, texto: str) -> list[dict]:
    """
    Platos de la carta que un texto nombra, aunque abrevie el nombre ("los raviolis de
    ricotta"), en orden de aparición. Se usa para mostrar tarjetas y para vigilar al modelo.

    Cada palabra del nombre pesa más cuanto menos platos la comparten. Un plato solo
    cuenta si lo explican palabras que no explica ya otro plato mejor puntuado: así,
    "milanesa de ternera con patatas fritas" no hace aparecer las patatas fritas ni
    la milanesa napolitana.
    """
    secuencia = _secuencia_tokens(texto)
    tokens_texto = set(secuencia)
    tokens_plato = {
        p["id"]: _tokens(re.sub(r"\([^)]*\)", "", p["nombre"])) for p in carta["platos"]
    }
    frecuencia = Counter(t for ts in tokens_plato.values() for t in ts)

    def peso(tokens) -> float:
        return sum(1 / frecuencia[t] for t in tokens)

    candidatos = []
    for plato in carta["platos"]:
        coincidentes = tokens_plato[plato["id"]] & tokens_texto
        if peso(coincidentes) >= UMBRAL_MENCION:
            candidatos.append((peso(coincidentes), plato, coincidentes))
    candidatos.sort(key=lambda x: -x[0])

    explicados, aceptados = set(), []
    for _, plato, coincidentes in candidatos:
        if peso(coincidentes - explicados) >= UMBRAL_MENCION:
            aceptados.append((min(secuencia.index(t) for t in coincidentes), plato))
            explicados |= coincidentes

    # Un plato dicho por su nombre completo ("Patatas fritas") se reconoce siempre, aunque
    # sus palabras las compartan otros platos y por eso pesen poco. Solo si no forma parte
    # de otro plato ya reconocido ("milanesa de ternera con patatas fritas").
    ya = {plato["id"] for _, plato in aceptados}
    for plato in sorted(carta["platos"], key=lambda p: -len(tokens_plato[p["id"]])):
        nombre = _secuencia_tokens(re.sub(r"\([^)]*\)", "", plato["nombre"]))
        if plato["id"] in ya or not tokens_plato[plato["id"]] - explicados:
            continue
        posicion = _posicion_de(nombre, secuencia)
        if posicion is not None:
            aceptados.append((posicion, plato))
            explicados |= tokens_plato[plato["id"]]
    return [plato for _, plato in sorted(aceptados, key=lambda x: x[0])]


def _posicion_de(nombre: list[str], secuencia: list[str]) -> int | None:
    """Posición donde la lista de palabras `nombre` aparece seguida y completa, o None."""
    n = len(nombre)
    for i in range(len(secuencia) - n + 1):
        if secuencia[i:i + n] == nombre:
            return i
    return None


def platos_recomendados(carta: dict, texto: str) -> list[dict]:
    """
    Los platos que el texto RECOMIENDA, para mostrarlos como tarjetas. Es más estricto que
    `platos_mencionados` (que es el que vigila al modelo y prefiere pasarse de cauto):
    un plato nombrado solo a medias, con palabras que ya explica la descripción de otro
    plato recomendado, no es una recomendación.

    Ejemplo: «la tabla de embutidos, con salami, jamón cocido y queso curado» menciona
    «jamón» y «queso», pero no recomienda la empanada de jamón y queso.
    Los platos nombrados por su nombre completo siempre cuentan.
    """
    mencionados = platos_mencionados(carta, texto)
    secuencia = _secuencia_tokens(texto)
    tokens_texto = set(secuencia)

    def tokens_nombre(plato):
        return _secuencia_tokens(re.sub(r"\([^)]*\)", "", plato["nombre"]))

    completos = {p["id"] for p in mencionados if _posicion_de(tokens_nombre(p), secuencia) is not None}

    def tokens_de_la_ficha(plato):
        return _tokens(plato["descripcion"] + " " + " ".join(plato["ingredientes"]))

    recomendados = []
    for plato in mencionados:
        if plato["id"] in completos:
            recomendados.append(plato)
            continue
        propios = set(tokens_nombre(plato)) & tokens_texto
        explicado = any(
            propios <= tokens_de_la_ficha(otro)
            for otro in mencionados
            if otro["id"] != plato["id"] and not (propios <= set(tokens_nombre(otro)))
        )
        if not explicado:
            recomendados.append(plato)
    return recomendados


# El modelo a veces añade su propio recordatorio de alérgenos; ya lo añade el código.
_AVISO_DEL_MODELO = re.compile(r"confirm\w*.*al[eé]rgen|al[eé]rgen.*confirm|alergia.*personal", re.IGNORECASE)


def quitar_avisos_de_alergenos(texto: str) -> str:
    """Quita del texto del modelo las frases que solo piden confirmar los alérgenos, para que
    el aviso fijo que añade el código no salga duplicado. Si no quedara nada, deja el texto."""
    frases = re.split(r"(?<=[.!?])\s+", texto.strip())
    quedan = [f for f in frases if not _AVISO_DEL_MODELO.search(f)]
    return " ".join(quedan) if quedan else texto


def formatear_precio(precio: float) -> str:
    """46.0 -> '46,00' (coma decimal, como se escribe en España)."""
    return f"{precio:.2f}".replace(".", ",")


def describir_plato(plato: dict, perfil: dict) -> str:
    """Ficha de un plato sacada de la carta (sin modelo), con aviso si choca con el perfil."""
    alergenos = ", ".join(ETIQUETAS_ALERGENOS[a] for a in plato["alergenos"]) or "ninguno"
    texto = (
        f"{plato['nombre']} ({formatear_precio(plato['precio'])} €). {plato['descripcion']} "
        f"Ingredientes: {', '.join(plato['ingredientes'])}. Alérgenos: {alergenos}."
    )
    conflictos = sorted(perfil["alergenos"] & set(plato["alergenos"]))
    if conflictos:
        etiquetas = ", ".join(ETIQUETAS_ALERGENOS[a] for a in conflictos)
        texto += f" Ojo: contiene {etiquetas}, que tienes entre tus restricciones."
    elif perfil["dieta"] and not plato[perfil["dieta"]]:
        texto += f" Ojo: no es un plato {perfil['dieta']}."
    return texto


def texto_exclusion(categoria: str, de_categoria: list[dict], perfil: dict) -> str:
    """Explica, sin modelo, por qué una categoría pedida no se puede ofrecer."""
    bloqueos = set()
    for plato in de_categoria:
        bloqueos |= perfil["alergenos"] & set(plato["alergenos"])
    if bloqueos:
        motivo = "contienen " + ", ".join(ETIQUETAS_ALERGENOS[a] for a in sorted(bloqueos))
    else:
        motivo = "no encajan con tu dieta o tu presupuesto"
    nombre = NOMBRES_CATEGORIAS.get(categoria, f"Los platos de tipo {categoria}")
    return f"{nombre} no son compatibles con tus restricciones ({motivo})."


def buscar_platos(coleccion, carta_por_id: dict, pregunta: str, perfil: dict) -> list[dict]:
    """Devuelve los platos más relevantes para la pregunta que cumplen el perfil."""
    vector = obtener_embeddings([pregunta])[0]

    resultado = coleccion.query(
        query_embeddings=[vector],
        n_results=coleccion.count(),
        where=construir_filtro(perfil),
    )

    # Si el mensaje habla claramente de comida, toleramos más distancia.
    umbral = UMBRAL_CON_PALABRAS if parece_pregunta_de_comida(pregunta) else UMBRAL_DISTANCIA

    platos = []
    for plato_id, distancia in zip(resultado["ids"][0], resultado["distances"][0]):
        if DEBUG:  # solo para calibrar los umbrales
            print(f"[debug] {plato_id}: {distancia:.2f} (umbral {umbral})")
        # Los resultados vienen ordenados de menor a mayor distancia:
        # al superar el umbral, el resto está aún más lejos.
        if distancia > umbral:
            break
        plato = carta_por_id[plato_id]
        # Filtro duro de alérgenos: si hay cualquier coincidencia, se descarta.
        if perfil["alergenos"] & set(plato["alergenos"]):
            continue
        platos.append(plato)
        if len(platos) == N_RESULTADOS:
            break
    return platos


@dataclass
class Seleccion:
    platos: list      # platos que se pasarán al modelo
    excluidas: dict   # categoría -> texto: existen platos de ese tipo, pero ninguno es compatible


def seleccionar_platos(carta, coleccion, carta_por_id, pregunta, perfil) -> Seleccion:
    """
    Combina dos fuentes de platos:
      1. Los de la categoría que el cliente nombra (carne, pasta...), elegidos por código.
      2. Los más parecidos según la búsqueda semántica.
    Las categorías pedidas que las restricciones excluyen se explican por código.
    """
    prioritarios, excluidas = [], {}
    for categoria in categorias_pedidas(pregunta):
        de_categoria = [p for p in carta["platos"] if p["categoria"] == categoria]
        compatibles = [p for p in de_categoria if cumple_perfil(p, perfil)]
        if compatibles:
            prioritarios.extend(compatibles[:3])  # máx. 3 por categoría, para dar variedad
        elif de_categoria:
            excluidas[categoria] = texto_exclusion(categoria, de_categoria, perfil)

    # Si lo único que pidió está excluido, no hace falta buscar nada más.
    if excluidas and not prioritarios:
        return Seleccion([], excluidas)

    semanticos = buscar_platos(coleccion, carta_por_id, pregunta, perfil)

    platos, vistos = [], set()
    for plato in prioritarios + semanticos:
        if plato["id"] not in vistos:
            vistos.add(plato["id"])
            platos.append(plato)
    return Seleccion(platos[:MAX_PLATOS_CONTEXTO], excluidas)


def respuesta_segura(platos: list[dict]) -> str:
    """Respuesta de emergencia, sin modelo: los primeros platos candidatos."""
    lineas = "\n".join(f"- {p['nombre']} ({formatear_precio(p['precio'])} €)" for p in platos[:3])
    return f"Te propongo estos platos:\n{lineas}\n\n¿Quieres que te cuente qué lleva alguno?"


def formatear_platos(platos: list[dict]) -> str:
    """Convierte los platos en texto para pasárselos al modelo como contexto."""
    lineas = []
    for p in platos:
        alergenos = ", ".join(ETIQUETAS_ALERGENOS[a] for a in p["alergenos"]) or "ninguno"
        lineas.append(
            f"- {p['nombre']} ({p['precio']:.2f} €, porción {p['porcion']}, "
            f"{p['tiempo_preparacion_min']} min): {p['descripcion']} "
            f"Alérgenos: {alergenos}."
        )
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# El asistente
# ---------------------------------------------------------------------------
@dataclass
class Respuesta:
    """Resultado de procesar un mensaje. Lo que se muestra al cliente es `texto`;
    el resto son datos estructurados (para tarjetas en la web, avisos, tests...)."""

    # "recomendacion" | "detalle_plato" | "listado_categoria" | "aclaracion" | "horario"
    # | "categoria_excluida" | "fuera_de_tema"
    tipo: str
    texto: str
    platos: list = field(default_factory=list)                # platos a los que se refiere
    categorias_excluidas: list = field(default_factory=list)  # tipos de plato que no se pueden ofrecer
    aviso_alergenos: bool = False                             # recordar que confirme con el personal
    corregida: bool = False                                   # se descartó el texto del modelo por seguridad


class Asistente:
    """Carga la carta y la base vectorial UNA vez y responde mensajes."""

    def __init__(self) -> None:
        self.carta = cargar_carta()
        self.carta_por_id = {p["id"]: p for p in self.carta["platos"]}
        self.system_prompt = crear_system_prompt(self.carta["restaurante"])
        cliente = chromadb.PersistentClient(path=str(RUTA_CHROMA))
        try:
            self.coleccion = cliente.get_collection(NOMBRE_COLECCION)
        except Exception as error:
            raise RuntimeError(
                "No encuentro la base de datos. Ejecuta primero: python indexar.py"
            ) from error

    def carta_compatible(self, perfil: dict) -> list[dict]:
        """Todos los platos que cumplen el perfil, sin intervención del modelo."""
        return [p for p in self.carta["platos"] if cumple_perfil(p, perfil)]

    def _listar_categorias(self, categorias: list[str], mensaje: str, perfil: dict) -> Respuesta:
        """Lista, sin modelo, los platos de cada categoría pedida que cumplen el perfil."""
        # "carnes rojas": dejamos fuera el pollo y quedan los platos de ternera o cerdo.
        solo_rojas = re.search(r"\broja?s?\b", mensaje.lower()) is not None

        bloques, platos, excluidas = [], [], {}
        for categoria in categorias:
            de_categoria = [p for p in self.carta["platos"] if p["categoria"] == categoria]
            if solo_rojas and categoria == "parrilla":
                de_categoria = [
                    p for p in de_categoria
                    if any(k in ing for ing in p["ingredientes"] for k in ("ternera", "cerdo"))
                ]
            compatibles = [p for p in de_categoria if cumple_perfil(p, perfil)]
            if compatibles:
                lineas = "\n".join(
                    f"- {p['nombre']} ({formatear_precio(p['precio'])} €)" for p in compatibles
                )
                nombre = NOMBRES_CATEGORIAS.get(categoria, f"Los platos de tipo {categoria}")
                bloques.append(f"{nombre} que tenemos:\n{lineas}")
                platos.extend(compatibles)
            elif de_categoria:
                excluidas[categoria] = texto_exclusion(categoria, de_categoria, perfil)

        exclusion = " ".join(excluidas.values())
        if not platos:
            return Respuesta(
                "categoria_excluida",
                f"{exclusion} Cuéntame qué más te apetece y te propongo algo que encaje.",
                categorias_excluidas=list(excluidas),
            )
        texto = "\n\n".join(([exclusion] if exclusion else []) + bloques)
        texto += "\n\n¿Quieres que te cuente qué lleva alguno?"
        return Respuesta(
            "listado_categoria",
            texto,
            platos=platos,
            categorias_excluidas=list(excluidas),
            aviso_alergenos=bool(perfil["alergenos"]),
        )

    def responder(self, sesion: Sesion, mensaje: str) -> Respuesta:
        """Procesa un mensaje. Si recomienda, añade el turno al historial de la sesión."""
        perfil = sesion.perfil
        aviso = bool(perfil["alergenos"])

        # 1. Horario: lo responde el código, sin modelo.
        if es_pregunta_de_horario(mensaje):
            horario = self.carta["restaurante"]["horario"]
            return Respuesta("horario", f"Estamos abiertos {horario[0].lower() + horario[1:]}.")

        # 2. Pregunta sobre un plato concreto: la ficha sale de la carta, sin modelo.
        if es_pregunta_de_detalle(mensaje):
            nombrados = buscar_platos_nombrados(self.carta, mensaje)
            if len(nombrados) == 1:
                return Respuesta(
                    "detalle_plato",
                    describir_plato(nombrados[0], perfil),
                    platos=nombrados,
                    aviso_alergenos=aviso,
                )
            if len(nombrados) > 1:
                nombres = [p["nombre"] for p in nombrados]
                opciones = ", ".join(nombres[:-1]) + " o " + nombres[-1]
                return Respuesta("aclaracion", f"¿A cuál te refieres: {opciones}?", platos=nombrados)

        # 3. "¿Qué pastas tenéis?": el listado sale de la carta, sin modelo.
        categorias = categorias_pedidas(mensaje)
        if categorias and es_pregunta_de_listado(mensaje):
            return self._listar_categorias(categorias, mensaje, perfil)

        # 4. Selección de platos candidatos.
        seleccion = seleccionar_platos(
            self.carta, self.coleccion, self.carta_por_id, mensaje, perfil
        )
        exclusion = " ".join(seleccion.excluidas.values())

        if not seleccion.platos:
            if seleccion.excluidas:
                # Pidió un tipo de plato que existe, pero las restricciones lo excluyen.
                return Respuesta(
                    "categoria_excluida",
                    f"{exclusion} Cuéntame qué más te apetece y te propongo algo que encaje.",
                    categorias_excluidas=list(seleccion.excluidas),
                )
            return Respuesta(
                "fuera_de_tema",
                "Solo puedo ayudarte con la carta y el restaurante. "
                "Cuéntame qué te apetece comer y te recomiendo algo.",
            )

        # 5. El modelo redacta la recomendación con esos platos.
        mensaje_con_contexto = (
            "Platos que puedes recomendar (todos respetan las restricciones de "
            "quien pregunta):\n"
            f"{formatear_platos(seleccion.platos)}\n\n"
            f"Mensaje recibido: {mensaje}\n\n"
            "Recuerda: menciona solo platos de la lista y no afirmes nada sobre "
            "alérgenos que no figure en ella."
        )
        mensajes = (
            [{"role": "system", "content": self.system_prompt}]
            + sesion.historial[-6:]
            + [{"role": "user", "content": mensaje_con_contexto}]
        )
        texto = generar_respuesta(mensajes)

        # Guardia de salida: si el modelo nombra un plato que NO cumple las restricciones
        # (por ejemplo, uno con gluten para un celíaco), se descarta su texto y se
        # responde con una lista segura sacada de la carta.
        mencionados = platos_mencionados(self.carta, texto)
        incumplen = [p for p in mencionados if not cumple_perfil(p, perfil)]
        corregida = bool(incumplen)
        tarjetas = platos_recomendados(self.carta, texto)
        if corregida:
            logger.warning(
                "Respuesta del modelo descartada: menciona %s", [p["id"] for p in incumplen]
            )
            texto = respuesta_segura(seleccion.platos)
            tarjetas = seleccion.platos[:3]
        else:
            texto = quitar_avisos_de_alergenos(texto)

        # Lo que no se puede ofrecer lo dice el código, no el modelo.
        if exclusion:
            texto = f"{exclusion}\n\n{texto}"

        # Al historial va el mensaje original y lo que vio el cliente.
        sesion.historial.append({"role": "user", "content": mensaje})
        sesion.historial.append({"role": "assistant", "content": texto})

        return Respuesta(
            "recomendacion",
            texto,
            platos=tarjetas,  # solo los que el texto recomienda: son las tarjetas de la web
            categorias_excluidas=list(seleccion.excluidas),
            aviso_alergenos=aviso,
            corregida=corregida,
        )
