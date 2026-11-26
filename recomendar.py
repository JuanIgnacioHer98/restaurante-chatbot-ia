"""
recomendar.py
Chatbot por consola (Fase 1). Flujo de cada mensaje:

  1. Se piden las restricciones del cliente una sola vez (alergias, dieta, precio).
  2. Pregunta -> vector -> Chroma devuelve los platos más parecidos.
  3. Se descartan por CÓDIGO los platos que no cumplen las restricciones.
  4. El modelo redacta la recomendación usando SOLO esos platos.

Las restricciones críticas (alérgenos) las aplica el código, no el modelo:
un modelo pequeño puede ignorar una regla del prompt, pero no un filtro.

Uso:  python recomendar.py   (antes hay que ejecutar indexar.py)
"""
import json
import re
import chromadb

from config import (
    ALERGENOS_VALIDOS,
    ETIQUETAS_ALERGENOS,
    N_RESULTADOS,
    NOMBRE_COLECCION,
    RUTA_CARTA,
    RUTA_CHROMA,
    UMBRAL_DISTANCIA,
    UMBRAL_CON_PALABRAS,
    DEBUG,
    CATEGORIAS_POR_PALABRAS,
    MAX_PLATOS_CONTEXTO

)
from llm import generar_respuesta, obtener_embeddings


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
        "con el personal."
        "7. No inventes datos que no estén en la lista, como popularidad, "
        "ventas, opiniones de clientes u ofertas.\n"
        "8. La lista que recibes es una selección, no la carta completa. Nunca "
        "afirmes que la carta no tiene un tipo de plato.\n"
        "9. Escribe solo en español de España, sin palabras en otros idiomas."
        "10. Háblale siempre de tú al cliente; nunca digas «el cliente» ni "
        "«las indicaciones del cliente»."
        "11. Habla como un camarero: nunca menciones «selección», «lista», "
        "«notas» ni «restricciones del cliente». Si ofreces un plato, ofrécelo "
        "sin decir antes que no tienes otros."
    )


# ---------------------------------------------------------------------------
# Perfil del cliente (filtros duros)
# ---------------------------------------------------------------------------
def pedir_perfil() -> dict:
    """Pregunta una vez las restricciones. Enter en cualquier pregunta = sin restricción."""
    print("Antes de empezar, cuéntame tus restricciones (Enter para omitir).")
    print(f"Alérgenos disponibles: {', '.join(sorted(ALERGENOS_VALIDOS))}")

    entrada = input("Alergias o intolerancias (separadas por comas): ")
    alergenos = {a.strip().lower() for a in entrada.split(",") if a.strip()}
    desconocidos = alergenos - ALERGENOS_VALIDOS
    if desconocidos:
        print(f"  (Ignoro estos valores, no los reconozco: {sorted(desconocidos)})")
        alergenos -= desconocidos

    dieta = input("Dieta (vegetariano / vegano / Enter para ninguna): ").strip().lower()

    texto_precio = input("Precio máximo por plato en € (Enter = sin límite): ").strip()
    try:
        precio_max = float(texto_precio.replace(",", ".")) if texto_precio else None
    except ValueError:
        print("  (Precio no válido, no aplico límite)")
        precio_max = None

    return {"alergenos": alergenos, "dieta": dieta, "precio_max": precio_max}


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
# Búsqueda
# ---------------------------------------------------------------------------
#DA RESPUESTA EN CASO NO TENER PALABRAS QUE HABLEN DE COMIDA DIRECTAMENTE
def parece_pregunta_de_comida(texto: str) -> bool:
    """Detecta mensajes que piden comida aunque no nombren ningún plato."""
    patron = (
        r"\b(recomiend\w*|recomend\w*|sugier\w*|sugerenc\w*|rico\w*|sabros\w*|"
        r"mejor|probar|plato\w*|comer|comida|cenar|cena|almorz\w*|hambre|"
        r"apetec\w*|carta|men[uú]|postre\w*|entrante\w*|t[ií]pic\w*|popular\w*|"
        r"qu[eé] (tienen|ten[eé]is|ten[eé]s|hay))\b"
    )
    return re.search(patron, texto.lower()) is not None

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
        if DEBUG:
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

#PARA QUE PUEDA DECIR EL HORARIO a partir de palabras claves. 
def es_pregunta_de_horario(texto: str) -> bool:
    """Detecta preguntas sobre el horario con palabras clave (sin usar el modelo)."""
    patron = r"\b(horarios?|horas?|abre[ns]?|abr[ií]s|abiert[oa]s?|cierra[ns]?|cerr[aá]is)\b"
    return re.search(patron, texto.lower()) is not None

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


def categorias_pedidas(texto: str) -> list[str]:
    """Categorías de la carta que el cliente menciona (carne, pasta, postre...)."""
    texto = texto.lower()
    return [
        categoria
        for categoria, patron in CATEGORIAS_POR_PALABRAS.items()
        if re.search(rf"\b({patron})\b", texto)
    ]


def seleccionar_platos(carta, coleccion, carta_por_id, pregunta, perfil):
    """
    Combina dos fuentes de platos:
      1. Los de la categoría que el cliente nombra (carne, pasta...), elegidos por código.
      2. Los más parecidos según la búsqueda semántica.
    Devuelve (platos, notas). Las notas avisan al modelo de lo que NO se puede ofrecer.
    """
    prioritarios, notas = [], []
    for categoria in categorias_pedidas(pregunta):
        de_categoria = [p for p in carta["platos"] if p["categoria"] == categoria]
        compatibles = [p for p in de_categoria if cumple_perfil(p, perfil)]
        if compatibles:
            prioritarios.extend(compatibles[:3])  # máx. 3 por categoría, para dar variedad
        elif de_categoria:
            notas.append(
                f"La carta SÍ tiene platos de tipo «{categoria}», pero ninguno es "
                "compatible con las restricciones del cliente."
            )

    semanticos = buscar_platos(coleccion, carta_por_id, pregunta, perfil)

    platos, vistos = [], set()
    for plato in prioritarios + semanticos:
        if plato["id"] not in vistos:
            vistos.add(plato["id"])
            platos.append(plato)
    return platos[:MAX_PLATOS_CONTEXTO], notas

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
# ---------------------------------------------------------------------------
# Bucle de conversación
# ---------------------------------------------------------------------------
def main() -> None:
    carta = cargar_carta()
    carta_por_id = {p["id"]: p for p in carta["platos"]}

    cliente = chromadb.PersistentClient(path=str(RUTA_CHROMA))
    try:
        coleccion = cliente.get_collection(NOMBRE_COLECCION)
    except Exception:
        print("No encuentro la base de datos. Ejecuta primero: python indexar.py")
        return

    system_prompt = crear_system_prompt(carta["restaurante"])
    perfil = pedir_perfil()
    historial = []  # solo guarda pregunta/respuesta, sin la lista de platos

    print(f"\nBienvenido a {carta['restaurante']['nombre']}.\n"
        "Escribe '/carta' para ver todos los platos compatibles o 'salir' para terminar.\n")
    print(resumen_perfil(perfil) + " Escribe /restricciones para cambiarlas.\n")
    while True:
        pregunta = input("Tú: ").strip()
        if not pregunta:
            continue
        if pregunta.lower() in {"salir", "exit", "quit"}:
            break

        # Cambiar las restricciones sin reiniciar (no usa el modelo)
        if pregunta.lower() == "/restricciones":
            perfil = pedir_perfil()
            print(f"Bot: Hecho. {resumen_perfil(perfil)}\n")
            continue

        # Para ver la carta (no usa el modelo)
        if pregunta.lower() == "/carta":
            for p in listar_carta_compatible(carta, perfil):
                alergenos = ", ".join(ETIQUETAS_ALERGENOS[a] for a in p["alergenos"]) or "ninguno"
                print(f"  - {p['nombre']}: {p['precio']:.2f} € (alérgenos: {alergenos})")
            print()
            continue

        # Horario (no usa el modelo)
        if es_pregunta_de_horario(pregunta):
            print(f"Bot: Nuestro horario es: {carta['restaurante']['horario']}.\n")
            continue

        platos, notas = seleccionar_platos(carta, coleccion, carta_por_id, pregunta, perfil)

        if not platos:
            if notas:
                # Pidió un tipo de plato que existe, pero las restricciones lo excluyen.
                print("Bot: Tenemos platos de ese tipo, pero ninguno es compatible "
                      "con tus restricciones actuales.")
            else:
                print("Bot: Solo puedo ayudarte con la carta y el restaurante. "
                      "Cuéntame qué te apetece comer y te recomiendo algo.")
            print(f"({resumen_perfil(perfil)} Puedes cambiarlas con /restricciones.)\n")
            continue

        if pregunta.lower() == "/restricciones":
            perfil = pedir_perfil()
            historial.clear()   # ← añadir: las respuestas anteriores ya no valen
            print(f"Bot: Hecho. {resumen_perfil(perfil)}\n")
            continue

        mensaje_con_contexto = (
            "Selección de platos de la carta (NO es la carta completa) que cumplen "
            "las restricciones del cliente:\n"
            f"{formatear_platos(platos)}\n"
            + ("\nNotas: " + " ".join(notas) + "\n" if notas else "")
            + f"\nMensaje del cliente: {pregunta}\n\n"
            "Recuerda: solo puedes mencionar platos de la lista y no puedes "
            "afirmar nada sobre alérgenos que no figure en ella. Nunca digas que la "
            "carta no tiene un tipo de plato: habla solo de los que aparecen aquí."
        )

        mensajes = (
            [{"role": "system", "content": system_prompt}]
            + historial[-6:]
            + [{"role": "user", "content": mensaje_con_contexto}]
        )
        respuesta = generar_respuesta(mensajes)
        print(f"Bot: {respuesta}")
        if perfil["alergenos"]:
            print("(Aviso: confirma siempre los alérgenos con el personal del restaurante.)")
        # Si algún tipo de plato quedó excluido por las restricciones, lo recordamos.
        if notas:
            print(f"({resumen_perfil(perfil)} Puedes cambiarlas con /restricciones.)")
        print()

        historial.append({"role": "user", "content": pregunta})
        historial.append({"role": "assistant", "content": respuesta})

#COMANDO PARA VER LA CARTA
def listar_carta_compatible(carta: dict, perfil: dict) -> list[dict]:
    """Todos los platos que cumplen el perfil, sin intervención del modelo."""
    platos = []
    for p in carta["platos"]:
        if perfil["alergenos"] & set(p["alergenos"]):
            continue
        if perfil["dieta"] == "vegano" and not p["vegano"]:
            continue
        if perfil["dieta"] == "vegetariano" and not p["vegetariano"]:
            continue
        if perfil["precio_max"] is not None and p["precio"] > perfil["precio_max"]:
            continue
        platos.append(p)
    return platos

if __name__ == "__main__":
    main()
