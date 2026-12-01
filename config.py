"""
config.py
Configuración central del proyecto. Todo lo que puedas querer cambiar
(modelos, rutas, parámetros) está aquí, para no tocar el resto del código.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# Lee las variables del archivo .env (si existe) y las pone en el entorno.
load_dotenv()

# --- Rutas ---
BASE_DIR = Path(__file__).parent
RUTA_CARTA = BASE_DIR / "datos" / "carta.json"   # fuente de verdad de la carta
RUTA_CHROMA = BASE_DIR / "chroma_db"             # aquí Chroma guarda los vectores
NOMBRE_COLECCION = "carta"

# --- Sesiones de la API ---
SESION_TTL_MIN = int(os.getenv("SESION_TTL_MIN", "30"))   # minutos de inactividad antes de caducar
SESIONES_MAX = int(os.getenv("SESIONES_MAX", "500"))      # máximo de conversaciones activas

# --- Límites de uso (0 = sin límite) ---
LIMITE_CHAT_POR_MIN = int(os.getenv("LIMITE_CHAT_POR_MIN", "12"))               # mensajes por minuto y por IP
LIMITE_SESIONES_POR_HORA = int(os.getenv("LIMITE_SESIONES_POR_HORA", "20"))     # conversaciones nuevas por hora y por IP
MENSAJES_POR_SESION = int(os.getenv("MENSAJES_POR_SESION", "40"))               # mensajes en una misma conversación
CUPO_MODELO_DIARIO = int(os.getenv("CUPO_MODELO_DIARIO", "0"))                  # llamadas al modelo al día, entre todos
# Solo si la API está detrás de un proxy de confianza (Railway, Render, nginx...): entonces
# la IP real del cliente viene en la cabecera X-Forwarded-For. Si no, se podría falsificar.
CONFIAR_EN_PROXY = os.getenv("CONFIAR_EN_PROXY", "0") == "1"

# --- Modelos ---
# "ollama" (local) o "gemini" (API). Se cambia desde el .env sin tocar código.
PROVEEDOR_LLM = os.getenv("LLM_PROVIDER", "ollama")
MODELO_OLLAMA = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
MODELO_EMBEDDINGS = os.getenv("EMBEDDING_MODEL", "bge-m3")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
MODELO_GEMINI = os.getenv("GEMINI_MODEL")  # consulta el nombre actual en Google AI Studio

# --- Parámetros de generación ---
TEMPERATURA = 0.3        # bajo = respuestas más estables y menos inventadas
CONTEXTO_TOKENS = 4096   # contexto corto para gastar menos VRAM
N_RESULTADOS = 4         # cuántos platos se pasan al modelo como contexto
MAX_PLATOS_CONTEXTO = 6   # máximo de platos que se pasan al modelo
UMBRAL_DISTANCIA = 0.6   # provisional: hay que calibrarlo 
UMBRAL_CON_PALABRAS = 0.70   # más permisivo si el mensaje habla claramente de comida

# --- Alérgenos (los 14 de declaración obligatoria en la UE) ---
# Se escriben sin tildes para usarlos como claves en el JSON.
ETIQUETAS_ALERGENOS = {
    "gluten": "gluten",
    "crustaceos": "crustáceos",
    "huevos": "huevos",
    "pescado": "pescado",
    "cacahuetes": "cacahuetes",
    "soja": "soja",
    "lacteos": "lácteos",
    "frutos_de_cascara": "frutos de cáscara",
    "apio": "apio",
    "mostaza": "mostaza",
    "sesamo": "sésamo",
    "sulfitos": "sulfitos",
    "altramuces": "altramuces",
    "moluscos": "moluscos",
}
ALERGENOS_VALIDOS = set(ETIQUETAS_ALERGENOS)

DEBUG = os.getenv("DEBUG", "0") == "1"

# Palabras con las que el cliente pide un TIPO de plato -> categoría de la carta
CATEGORIAS_POR_PALABRAS = {
    "parrilla": r"carnes?|parrilla\w*|asado|brasas|ternera|entrecot|solomillo|entra[ñn]a|costill\w*|chorizo|pollo",
    "pasta": r"pastas?|[ñn]oquis|raviol\w*|canelones|tallarines|macarrones",
    "pescado": r"pescados?|salm[oó]n|merluza",
    "postre": r"postres?|dulces?|helados?|flan|alfajor\w*",
    "ensalada": r"ensaladas?",
    "entrante": r"entrantes?|empanadas?|picar|aperitivos?",
}

# Cómo se nombra cada categoría en los mensajes del bot
NOMBRES_CATEGORIAS = {
    "parrilla": "Los platos de parrilla",
    "pasta": "Las pastas",
    "pescado": "Los pescados",
    "postre": "Los postres",
    "ensalada": "Las ensaladas",
    "entrante": "Los entrantes",
}

# --- CORS ---
# Webs autorizadas a llamar a la API desde el navegador, separadas por comas.
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]