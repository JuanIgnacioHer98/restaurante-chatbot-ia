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
    DEBUG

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

    print(f"\nBienvenido a {carta['restaurante']['nombre']}. "
        "Escribe '/carta' para ver todos los platos compatibles o 'salir' para terminar.\n")
    while True:
        pregunta = input("Tú: ").strip()
        if not pregunta:
            continue
        if pregunta.lower() in {"salir", "exit", "quit"}:
            break

        #Para ver la carta(No usa el modelo)
        if pregunta.lower() == "/carta":
            for p in listar_carta_compatible(carta, perfil):
                alergenos = ", ".join(ETIQUETAS_ALERGENOS[a] for a in p["alergenos"]) or "ninguno"
                print(f"  - {p['nombre']}: {p['precio']:.2f} € (alérgenos: {alergenos})")
            print()
            continue
        #Horario (No usa el modelo)
        if es_pregunta_de_horario(pregunta):
            print(f"Bot: Nuestro horario es: {carta['restaurante']['horario']}.\n")
            continue
        #En caso de que se pregunte algo que no tiene que ver
        platos = buscar_platos(coleccion, carta_por_id, pregunta, perfil)
        if not platos:
            print("Bot: Solo puedo ayudarte con la carta y el restaurante. "
                  "Cuéntame qué te apetece comer y te recomiendo algo.\n")
            continue  

        # Mensaje que ve el modelo: la pregunta + los platos candidatos.
        mensaje_con_contexto = (
            f"Platos disponibles que cumplen las restricciones del cliente:\n"
            f"{formatear_platos(platos)}\n\n"
            f"Mensaje del cliente: {pregunta}"
            #MEJORA 1.1
            "Instrucciones: si el mensaje no trata sobre comida, la carta o el "
            "restaurante, responde solo que únicamente puedes ayudar con la carta "
            "y NO recomiendes platos. Solo puedes mencionar platos de la lista y "
            "no puedes afirmar nada sobre alérgenos que no figure en ella."
        )
        # Solo conservamos los últimos 6 mensajes para no llenar el contexto.
        mensajes = (
            [{"role": "system", "content": system_prompt}]
            + historial[-6:]
            + [{"role": "user", "content": mensaje_con_contexto}]
        )
        respuesta = generar_respuesta(mensajes)
        print(f"Bot: {respuesta}")
        # Aviso fijo: lo añade el código, no el modelo, para que nunca falte.
        if perfil["alergenos"]:
            print("(Aviso: confirma siempre los alérgenos con el personal del restaurante.)")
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
