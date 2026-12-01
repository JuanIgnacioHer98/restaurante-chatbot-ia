"""
servidor_de_pruebas.py
Arranca la API REAL para las pruebas de integración de la web
(frontend/src/pruebas/integracion.test.jsx).

No necesita Ollama: sustituye los embeddings por unos falsos (solo sirven para indexar la
carta) y hace que el modelo de chat "esté apagado", de modo que cualquier mensaje que lo
necesite recibe un 503, siempre, haya o no Ollama en tu equipo. Todo lo demás es el código
real: carta y filtros, sesiones, horario, fichas de plato, listados, CORS...

Uso:  python scripts/servidor_de_pruebas.py          (puerto 8000; PUERTO=8001 para cambiarlo)
"""
import hashlib
import logging
import os
import re
import sys
import tempfile
from pathlib import Path

# Sin límites de uso: las pruebas de la web envían muchos mensajes seguidos desde la misma IP.
# Debe ir ANTES de importar el proyecto (config lee estas variables al importarse).
os.environ.update(LIMITE_CHAT_POR_MIN="0", LIMITE_SESIONES_POR_HORA="0", MENSAJES_POR_SESION="0",
                  CUPO_MODELO_DIARIO="0", CONFIAR_EN_PROXY="0")

# Permite ejecutar este archivo desde cualquier carpeta: la raíz del proyecto debe estar en el path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402

import indexar  # noqa: E402
import servicio  # noqa: E402


def embedding_falso(textos):
    """Vector determinista basado en las palabras del texto (sustituye a bge-m3)."""
    vectores = []
    for texto in textos:
        v = [0.0] * 256
        for palabra in re.findall(r"\w+", texto.lower()):
            v[int(hashlib.md5(palabra.encode()).hexdigest(), 16) % 256] += 1
        vectores.append(v)
    return vectores


def modelo_apagado(_mensajes):
    raise ConnectionError("modelo apagado (servidor de pruebas)")


# Base vectorial en una carpeta temporal: no toca tu chroma_db.
ruta = Path(tempfile.mkdtemp(prefix="chroma_pruebas_"))
for modulo in (indexar, servicio):
    modulo.RUTA_CHROMA = ruta
    modulo.obtener_embeddings = embedding_falso
servicio.generar_respuesta = modelo_apagado

# La API registra con detalle cada fallo del modelo ("Error al generar la respuesta" + traceback).
# Aquí el modelo está apagado A PROPÓSITO y las pruebas lo provocan, así que se silencia ese
# aviso para que no parezca un problema real.
logging.getLogger("api").setLevel(logging.CRITICAL)

indexar.main()

from api import app  # noqa: E402  (se importa DESPUÉS de sustituir los modelos)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PUERTO", "8000")), log_level="warning")
