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