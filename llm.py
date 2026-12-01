"""
llm.py
Única puerta de entrada a los modelos de IA. El resto del proyecto solo llama
a estas dos funciones, así cambiar de Ollama a Gemini no afecta a nada más.

  - obtener_embeddings(): convierte textos en vectores (siempre con Ollama).
  - generar_respuesta():  genera texto con el modelo elegido en el .env.
"""
import ollama

from limites import CupoDiario
from config import (
    CONTEXTO_TOKENS,
    CUPO_MODELO_DIARIO,
    GEMINI_API_KEY,
    MODELO_EMBEDDINGS,
    MODELO_GEMINI,
    MODELO_OLLAMA,
    PROVEEDOR_LLM,
    TEMPERATURA,
)


# Máximo de llamadas al modelo de chat al día, entre todos los clientes (0 = sin límite).
cupo = CupoDiario(CUPO_MODELO_DIARIO)


def obtener_embeddings(textos: list[str]) -> list[list[float]]:
    """
    Devuelve un vector por cada texto.
    IMPORTANTE: se debe usar SIEMPRE el mismo modelo de embeddings para indexar
    y para buscar. Por eso no se cambia con el proveedor del chat: si cambias
    MODELO_EMBEDDINGS, hay que volver a ejecutar indexar.py.
    """
    respuesta = ollama.embed(model=MODELO_EMBEDDINGS, input=textos)
    return respuesta["embeddings"]


def generar_respuesta(mensajes: list[dict]) -> str:
    """
    Recibe una lista de mensajes [{"role": "system"|"user"|"assistant",
    "content": "..."}] y devuelve el texto de la respuesta.
    """
    cupo.consumir()  # lanza CupoAgotado si hoy ya no quedan llamadas
    if PROVEEDOR_LLM == "gemini":
        return _responder_con_gemini(mensajes)
    return _responder_con_ollama(mensajes)


def _responder_con_ollama(mensajes: list[dict]) -> str:
    respuesta = ollama.chat(
        model=MODELO_OLLAMA,
        messages=mensajes,
        options={"temperature": TEMPERATURA, "num_ctx": CONTEXTO_TOKENS},
        keep_alive="5m",  # descarga el modelo de la VRAM tras 5 min sin uso
    )
    return respuesta["message"]["content"]


def _responder_con_gemini(mensajes: list[dict]) -> str:
    # Se importa aquí para que no sea obligatorio tener instalado el SDK
    # de Google si solo usas Ollama.
    from google import genai
    from google.genai import types

    if not GEMINI_API_KEY or not MODELO_GEMINI:
        raise RuntimeError("Faltan GEMINI_API_KEY o GEMINI_MODEL en el archivo .env")

    cliente = _cliente_gemini(genai)

    # Gemini separa las instrucciones del sistema del resto de la conversación
    # y llama "model" al rol "assistant".
    sistema = mensajes[0]["content"]
    contenido = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part(text=m["content"])],
        )
        for m in mensajes[1:]
    ]
    respuesta = cliente.models.generate_content(
        model=MODELO_GEMINI,
        contents=contenido,
        config=types.GenerateContentConfig(
            system_instruction=sistema,
            temperature=TEMPERATURA,
        ),
    )
    # Si Gemini bloquea la respuesta (filtros de seguridad) o viene vacía, .text es None.
    # Se falla de forma explícita: la API lo convierte en un 503 genérico.
    if not respuesta.text:
        raise RuntimeError("Gemini no devolvió texto (respuesta bloqueada o vacía)")
    return respuesta.text


_cliente = None


def _cliente_gemini(genai):
    """Crea el cliente una sola vez y lo reutiliza en las siguientes llamadas."""
    global _cliente
    if _cliente is None:
        _cliente = genai.Client(api_key=GEMINI_API_KEY)
    return _cliente
