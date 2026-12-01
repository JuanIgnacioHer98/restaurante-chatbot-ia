"""
Preparación común de los tests.

Los tests NO usan Ollama ni internet: sustituyen el modelo de embeddings y el
modelo de chat por versiones falsas. Así son rápidos, repetibles y se pueden
ejecutar en cualquier sitio (también en GitHub Actions).

Qué comprueban y qué no: verifican la LÓGICA del proyecto (filtros, seguridad,
sesiones, API). La calidad de la redacción de Qwen o de la búsqueda con bge-m3
no se puede automatizar así: se evalúa a mano.
"""
import hashlib
import os
import re

# Los tests no dependen del .env de quien los ejecute: sin límites de uso por defecto
# (los tests de límites los activan donde hacen falta). Debe ir ANTES de importar config.
os.environ.update(
    LIMITE_CHAT_POR_MIN="0", LIMITE_SESIONES_POR_HORA="0", MENSAJES_POR_SESION="0",
    CUPO_MODELO_DIARIO="0", CONFIAR_EN_PROXY="0", LLM_PROVIDER="ollama",
)

import pytest
from fastapi.testclient import TestClient

import indexar
import servicio
from servicio import Asistente


def embedding_falso(textos):
    """Vector determinista basado en las palabras del texto (sustituye a bge-m3)."""
    vectores = []
    for texto in textos:
        v = [0.0] * 256
        for palabra in re.findall(r"\w+", texto.lower()):
            v[int(hashlib.md5(palabra.encode()).hexdigest(), 16) % 256] += 1
        vectores.append(v)
    return vectores


class ModeloFalso:
    """
    Sustituye al modelo de chat. Devuelve el texto que se le configure, guarda las
    llamadas recibidas y puede simular un fallo (por ejemplo, Ollama apagado).
    """

    def __init__(self):
        self.texto = "Te recomiendo la provoleta a la parrilla."
        self.error = None
        self.llamadas = []

    def __call__(self, mensajes):
        self.llamadas.append(mensajes)
        if self.error:
            raise self.error
        return self.texto

    @property
    def ultimo_contexto(self) -> str:
        """Texto del último mensaje de usuario que recibió el modelo."""
        return self.llamadas[-1][-1]["content"]


@pytest.fixture(scope="session", autouse=True)
def base_vectorial(tmp_path_factory):
    """Indexa la carta UNA vez en una carpeta temporal, con embeddings falsos."""
    ruta = tmp_path_factory.mktemp("chroma")
    mp = pytest.MonkeyPatch()
    for modulo in (indexar, servicio):
        mp.setattr(modulo, "RUTA_CHROMA", ruta)
        mp.setattr(modulo, "obtener_embeddings", embedding_falso)
    indexar.main()
    yield ruta
    mp.undo()


@pytest.fixture
def modelo(monkeypatch):
    """Modelo de chat falso, nuevo en cada test."""
    falso = ModeloFalso()
    monkeypatch.setattr(servicio, "generar_respuesta", falso)
    return falso


@pytest.fixture(scope="session")
def asistente():
    return Asistente()


@pytest.fixture(scope="session")
def carta(asistente):
    return asistente.carta


@pytest.fixture
def cliente(modelo):
    """Cliente HTTP de pruebas. Cada test arranca la API con sesiones vacías."""
    from api import app

    with TestClient(app) as c:
        yield c
