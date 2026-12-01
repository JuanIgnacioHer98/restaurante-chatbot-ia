"""
Tests de llm.py con el SDK de Google sustituido por una versión falsa:
no necesitan clave, internet ni tener instalado google-genai.
Comprueban cómo se traducen los mensajes al formato de Gemini y los fallos.
"""
import sys
import types
from types import SimpleNamespace

import pytest

import llm


class _Obj:
    """Objeto que guarda los argumentos con los que se crea (como Content, Part...)."""

    def __init__(self, **datos):
        self.__dict__.update(datos)


@pytest.fixture
def gemini_falso(monkeypatch):
    """Instala un 'google.genai' falso y configura llm.py para usarlo."""
    llamadas = []
    respuesta = SimpleNamespace(text="Te recomiendo la provoleta.")

    class Modelos:
        def generate_content(self, **kwargs):
            llamadas.append(kwargs)
            return respuesta

    class Cliente:
        def __init__(self, api_key):
            self.api_key = api_key
            self.models = Modelos()

    tipos = types.ModuleType("google.genai.types")
    tipos.Content = _Obj
    tipos.Part = _Obj
    tipos.GenerateContentConfig = _Obj
    genai = types.ModuleType("google.genai")
    genai.Client = Cliente
    genai.types = tipos
    google = types.ModuleType("google")
    google.genai = genai
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", tipos)

    monkeypatch.setattr(llm, "PROVEEDOR_LLM", "gemini")
    monkeypatch.setattr(llm, "GEMINI_API_KEY", "clave-falsa")
    monkeypatch.setattr(llm, "MODELO_GEMINI", "modelo-falso")
    monkeypatch.setattr(llm, "_cliente", None)
    return SimpleNamespace(llamadas=llamadas, respuesta=respuesta)


MENSAJES = [
    {"role": "system", "content": "Eres el asistente."},
    {"role": "user", "content": "Hola"},
    {"role": "assistant", "content": "¡Hola!"},
    {"role": "user", "content": "Algo contundente"},
]


def test_traduce_roles_y_separa_el_sistema(gemini_falso):
    texto = llm.generar_respuesta(MENSAJES)

    assert texto == "Te recomiendo la provoleta."
    llamada = gemini_falso.llamadas[0]
    assert llamada["model"] == "modelo-falso"
    assert llamada["config"].system_instruction == "Eres el asistente."
    # Gemini llama "model" al rol "assistant", y el sistema no va entre los contenidos
    assert [c.role for c in llamada["contents"]] == ["user", "model", "user"]
    assert [c.parts[0].text for c in llamada["contents"]] == ["Hola", "¡Hola!", "Algo contundente"]


def test_usa_la_temperatura_configurada(gemini_falso):
    llm.generar_respuesta(MENSAJES)
    assert gemini_falso.llamadas[0]["config"].temperature == llm.TEMPERATURA


def test_reutiliza_el_cliente(gemini_falso):
    llm.generar_respuesta(MENSAJES)
    primero = llm._cliente
    llm.generar_respuesta(MENSAJES)
    assert llm._cliente is primero


def test_respuesta_vacia_o_bloqueada_es_un_error(gemini_falso):
    for vacio in (None, ""):
        gemini_falso.respuesta.text = vacio
        with pytest.raises(RuntimeError, match="no devolvió texto"):
            llm.generar_respuesta(MENSAJES)


@pytest.mark.parametrize("campo", ["GEMINI_API_KEY", "MODELO_GEMINI"])
def test_sin_clave_o_modelo_falla_con_un_mensaje_claro(gemini_falso, monkeypatch, campo):
    monkeypatch.setattr(llm, campo, None)
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY o GEMINI_MODEL"):
        llm.generar_respuesta(MENSAJES)
    assert gemini_falso.llamadas == []


def test_con_ollama_no_se_toca_gemini(monkeypatch):
    monkeypatch.setattr(llm, "PROVEEDOR_LLM", "ollama")
    monkeypatch.setattr(llm.ollama, "chat", lambda **kw: {"message": {"content": "desde ollama"}})
    assert llm.generar_respuesta(MENSAJES) == "desde ollama"
