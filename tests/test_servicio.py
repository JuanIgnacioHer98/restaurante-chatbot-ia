"""Tests de la lógica del asistente (servicio.py)."""
import json
import re

import pytest

from config import RUTA_CARTA
from servicio import (
    Sesion,
    buscar_platos_nombrados,
    crear_perfil,
    crear_system_prompt,
    cumple_perfil,
    es_pregunta_de_detalle,
    es_pregunta_de_horario,
    es_pregunta_de_listado,
    platos_mencionados,
)


def ids(platos):
    return [p["id"] for p in platos]


def plato(carta, id_):
    return next(p for p in carta["platos"] if p["id"] == id_)


def sin_parentesis(nombre):
    return re.sub(r"\s*\([^)]*\)", "", nombre).strip()


# ---------------------------------------------------------------------------
# Perfil del cliente
# ---------------------------------------------------------------------------
def test_crear_perfil_normaliza_los_datos():
    perfil = crear_perfil([" Gluten ", "", "LACTEOS"], " Vegano ", 12.5)
    assert perfil == {"alergenos": {"gluten", "lacteos"}, "dieta": "vegano", "precio_max": 12.5}


@pytest.mark.parametrize(
    "args", [(["polen"], "", None), ([], "vegan", None), ([], "", -3), ([], "", 0)]
)
def test_crear_perfil_rechaza_datos_invalidos(args):
    with pytest.raises(ValueError):
        crear_perfil(*args)


def test_cumple_perfil(carta):
    gluten = crear_perfil(["gluten"])
    assert not cumple_perfil(plato(carta, "ent-01"), gluten)   # empanada: lleva gluten
    assert cumple_perfil(plato(carta, "par-01"), gluten)       # entrecot: no lleva
    vegano = crear_perfil([], "vegano")
    assert cumple_perfil(plato(carta, "veg-01"), vegano)
    assert not cumple_perfil(plato(carta, "ent-04"), vegano)   # provoleta: vegetariana, no vegana
    barato = crear_perfil([], "", 10)
    assert cumple_perfil(plato(carta, "ent-04"), barato)       # 9,50 €
    assert not cumple_perfil(plato(carta, "par-01"), barato)   # 24 €


# ---------------------------------------------------------------------------
# Detectores de intención
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("que horarios tienen?", True),
        ("a que hora abren?", True),
        ("estan abiertos hoy?", True),
        ("cuando cierran", True),
        ("que pastas tienen?", False),
        ("algo para cenar", False),
    ],
)
def test_detecta_preguntas_de_horario(texto, esperado):
    assert es_pregunta_de_horario(texto) is esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("que incluye la parrillada?", True),
        ("cuanto cuesta el entrecot", True),
        ("que lleva la provoleta", True),
        ("es picante el chorizo?", True),
        ("que pastas tienen?", False),
        ("hola, que me recomiendas?", False),
    ],
)
def test_detecta_preguntas_de_detalle(texto, esperado):
    assert es_pregunta_de_detalle(texto) is esperado


@pytest.mark.parametrize(
    "texto",
    ["que pastas tienen?", "que postres hay", "tenéis ensaladas?", "que carnes rojas tienes?",
     "opciones de pescado", "cuales son los postres", "que entrantes ofrecen"],
)
def test_detecta_peticiones_de_listado(texto):
    assert es_pregunta_de_listado(texto)


@pytest.mark.parametrize(
    "texto",
    ["que me recomiendas de postre", "tengo hambre, algo de carne", "algo rico de pasta",
     "me apetece pescado", "cual es el mejor postre", "hola"],
)
def test_una_recomendacion_no_es_un_listado(texto):
    assert not es_pregunta_de_listado(texto)


# ---------------------------------------------------------------------------
# Reconocer platos en un texto
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "frase, esperado",
    [
        ("sabes que incluye la parrillada para dos personas?", ["par-06"]),
        ("que lleva la parrillada", ["par-06"]),
        ("cuanto cuesta el entrecot", ["par-01"]),
        ("que ingredientes tiene la provoleta?", ["ent-04"]),
        ("los ñoquis llevan huevo?", ["pas-01"]),
        ("que lleva la tabla de embutidos", ["ent-06"]),
        ("que lleva la milanesa de ternera", ["par-07"]),
        ("que incluye la empanada de carne", ["ent-01"]),
        ("que lleva el pollo", []),
        ("que pastas tienen?", []),
    ],
)
def test_buscar_platos_nombrados(carta, frase, esperado):
    assert ids(buscar_platos_nombrados(carta, frase)) == esperado


def test_un_nombre_ambiguo_devuelve_todos_los_candidatos(carta):
    encontrados = buscar_platos_nombrados(carta, "que lleva la milanesa napolitana")
    assert set(ids(encontrados)) == {"par-08", "veg-02"}


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Para una cena con amigos, te recomendaría la parrillada para dos personas (46,00 €), "
         "ideal para compartir. También incluiría la ensalada de rúcula, queso curado y nueces "
         "(8,50 €) y la provoleta a la parrilla (9,50 €).", ["par-06", "ens-02", "ent-04"]),
        ("Te recomiendo el costillar de ternera asado a fuego lento o la parrillada para dos "
         "personas.", ["par-04", "par-06"]),
        ("Podrías probar el pollo a la parrilla con limón y hierbas (14,50 €) y la provoleta a "
         "la parrilla.", ["par-05", "ent-04"]),
        ("Tenemos ñoquis de patata y los raviolis de ricotta y espinacas.", ["pas-01", "pas-02"]),
        ("Te va bien la milanesa de ternera con patatas fritas.", ["par-07"]),
        ("Prueba el puré de patatas casero o las berenjenas asadas con tomate y chimichurri.",
         ["gua-02", "veg-01"]),
        ("Para cerrar, un sorbete de limón es ligero.", ["pos-03"]),
        ("El entrecot de ternera a la parrilla es el corte clásico.", ["par-01"]),
        ("La tabla de embutidos y quesos es ideal para compartir.", ["ent-06"]),
        ("Una empanada de jamón y queso para empezar.", ["ent-02"]),
        ("La milanesa napolitana con patatas fritas es contundente.", ["par-08"]),
        ("Te recomiendo algo ligero, sabroso y rápido de preparar.", []),
        ("Hola! Tenemos carne, pescado y pasta, ¿qué te apetece?", []),
    ],
)
def test_platos_mencionados(carta, texto, esperado):
    """Reconoce los platos aunque abrevie el nombre, en orden, sin falsos positivos."""
    assert ids(platos_mencionados(carta, texto)) == esperado


# ---------------------------------------------------------------------------
# Respuestas que NO usan el modelo
# ---------------------------------------------------------------------------
def test_el_horario_lo_responde_el_codigo(asistente, modelo):
    r = asistente.responder(Sesion(), "que horarios tienen?")
    assert r.tipo == "horario" and "13:00" in r.texto
    assert modelo.llamadas == []


def test_lo_que_no_es_del_restaurante_se_rechaza_sin_modelo(asistente, modelo):
    r = asistente.responder(Sesion(), "cuéntame un chiste")
    assert r.tipo == "fuera_de_tema"
    assert modelo.llamadas == []


def test_la_ficha_de_un_plato_sale_de_la_carta(asistente, modelo):
    r = asistente.responder(Sesion(), "sabes que incluye la parrillada para dos personas?")
    assert r.tipo == "detalle_plato" and ids(r.platos) == ["par-06"]
    assert "Ingredientes:" in r.texto and "46,00 €" in r.texto
    assert not r.aviso_alergenos
    assert modelo.llamadas == []


def test_la_ficha_avisa_si_el_plato_choca_con_las_alergias(asistente):
    sesion = Sesion(perfil=crear_perfil(["sulfitos"]))
    r = asistente.responder(sesion, "que lleva la parrillada?")
    assert "Ojo: contiene sulfitos" in r.texto and r.aviso_alergenos


def test_si_hay_dos_platos_posibles_pregunta_a_cual_se_refiere(asistente, modelo):
    r = asistente.responder(Sesion(), "que lleva la milanesa napolitana?")
    assert r.tipo == "aclaracion" and set(ids(r.platos)) == {"par-08", "veg-02"}
    assert modelo.llamadas == []


def test_listado_de_una_categoria(asistente, modelo):
    r = asistente.responder(Sesion(), "que pastas tienen?")
    assert r.tipo == "listado_categoria" and ids(r.platos) == ["pas-01", "pas-02", "pas-03"]
    assert "11,50 €" in r.texto
    assert modelo.llamadas == []


def test_el_listado_respeta_las_restricciones(asistente):
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    r = asistente.responder(sesion, "que postres hay?")
    assert ids(r.platos) == ["pos-01", "pos-03"] and r.aviso_alergenos


def test_carnes_rojas_no_incluye_pollo(asistente):
    r = asistente.responder(Sesion(), "que carnes rojas tienes?")
    assert "par-01" in ids(r.platos) and "par-05" not in ids(r.platos)


def test_categoria_excluida_por_alergia(asistente, modelo):
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    r = asistente.responder(sesion, "que pastas tienen?")
    assert r.tipo == "categoria_excluida" and r.categorias_excluidas == ["pasta"]
    assert "contienen gluten" in r.texto
    assert modelo.llamadas == []


def test_categoria_excluida_por_dieta(asistente):
    sesion = Sesion(perfil=crear_perfil([], "vegano"))
    r = asistente.responder(sesion, "que pescados tienen?")
    assert r.tipo == "categoria_excluida" and "dieta" in r.texto


# ---------------------------------------------------------------------------
# Recomendaciones (usan el modelo)
# ---------------------------------------------------------------------------
def test_una_recomendacion_usa_el_modelo_y_muestra_solo_los_platos_mencionados(asistente, modelo):
    modelo.texto = "Te recomiendo el flan casero con dulce de leche y nata."
    r = asistente.responder(Sesion(), "que me recomiendas de postre?")
    assert r.tipo == "recomendacion" and ids(r.platos) == ["pos-01"]
    assert len(modelo.llamadas) == 1


def test_si_el_texto_no_nombra_ningun_plato_no_se_inventan_tarjetas(asistente, modelo):
    modelo.texto = "Te recomiendo algo ligero y sabroso."
    r = asistente.responder(Sesion(), "que me recomiendas de postre?")
    assert r.tipo == "recomendacion" and r.platos == []


def test_lo_que_no_se_puede_ofrecer_lo_dice_el_codigo(asistente, modelo):
    modelo.texto = "Te recomiendo el entrecot de ternera a la parrilla."
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    r = asistente.responder(sesion, "carnes rojas o pastas")
    assert r.texto.startswith("Las pastas no son compatibles")
    assert ids(r.platos) == ["par-01"]


# ---------------------------------------------------------------------------
# Guardia de salida: lo que diga el modelo no puede saltarse las restricciones
# ---------------------------------------------------------------------------
def test_se_descarta_un_texto_que_nombra_un_plato_con_gluten_para_un_celiaco(asistente, modelo):
    modelo.texto = "Te recomiendo la milanesa napolitana con patatas fritas."
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    r = asistente.responder(sesion, "que me recomiendas para cenar con hambre?")
    assert r.corregida and r.texto.startswith("Te propongo estos platos:")
    assert "milanesa" not in r.texto.lower()
    assert all(cumple_perfil(p, sesion.perfil) for p in r.platos) and r.platos
    assert sesion.historial[-1]["content"] == r.texto   # el historial guarda lo que vio el cliente


def test_un_texto_correcto_pasa_sin_tocarlo(asistente, modelo):
    modelo.texto = "Te recomiendo el entrecot de ternera a la parrilla."
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    r = asistente.responder(sesion, "algo rico de carne")
    assert not r.corregida and r.texto == modelo.texto and ids(r.platos) == ["par-01"]


@pytest.mark.parametrize(
    "perfil, texto",
    [
        (crear_perfil([], "vegano"), "Prueba la parrillada para dos personas."),
        (crear_perfil([], "", 10), "Te recomiendo el solomillo de ternera a la parrilla."),
    ],
    ids=["dieta", "precio"],
)
def test_la_guardia_tambien_vigila_la_dieta_y_el_precio(asistente, modelo, perfil, texto):
    modelo.texto = texto
    sesion = Sesion(perfil=perfil)
    r = asistente.responder(sesion, "que me recomiendas para cenar?")
    assert r.corregida and all(cumple_perfil(p, perfil) for p in r.platos)


_CARTA = json.load(open(RUTA_CARTA, encoding="utf-8"))
ALERGENOS = sorted({a for p in _CARTA["platos"] for a in p["alergenos"]})
MENSAJES = [
    "algo rico de carne",
    "que me recomiendas de postre?",
    "algo rico para picar",
    "algo rico de pescado",
]


@pytest.mark.parametrize("alergeno", ALERGENOS)
def test_la_carta_compatible_nunca_incluye_el_alergeno(asistente, alergeno):
    compatibles = asistente.carta_compatible(crear_perfil([alergeno]))
    assert compatibles and all(alergeno not in p["alergenos"] for p in compatibles)


@pytest.mark.parametrize("mensaje", MENSAJES)
@pytest.mark.parametrize("alergeno", ALERGENOS)
def test_aunque_el_modelo_nombre_todos_los_platos_nunca_se_ofrece_uno_con_el_alergeno(
    asistente, modelo, carta, alergeno, mensaje
):
    """
    Peor caso: un modelo que menciona TODA la carta. Sea cual sea el alérgeno, ni las
    tarjetas ni el texto que recibe el cliente pueden contener un plato que lo lleve.
    """
    modelo.texto = ". ".join(p["nombre"] for p in carta["platos"])
    r = asistente.responder(Sesion(perfil=crear_perfil([alergeno])), mensaje)

    prohibidos = [p for p in carta["platos"] if alergeno in p["alergenos"]]
    assert not set(ids(prohibidos)) & set(ids(r.platos))
    assert not any(sin_parentesis(p["nombre"]) in r.texto for p in prohibidos)
    if r.tipo == "recomendacion":
        assert r.corregida


# ---------------------------------------------------------------------------
# Historial
# ---------------------------------------------------------------------------
def test_solo_las_recomendaciones_entran_al_historial(asistente, modelo):
    sesion = Sesion()
    asistente.responder(sesion, "que horarios tienen?")
    asistente.responder(sesion, "que pastas tienen?")
    asistente.responder(sesion, "que lleva la parrillada?")
    assert sesion.historial == []
    asistente.responder(sesion, "que me recomiendas de postre?")
    assert [m["role"] for m in sesion.historial] == ["user", "assistant"]


def test_cambiar_el_perfil_reinicia_el_historial(asistente, modelo):
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    asistente.responder(sesion, "que me recomiendas de postre?")
    asistente.responder(sesion, "que me recomiendas de carne?")
    assert len(modelo.llamadas[-1]) > 2          # la segunda llamada ya llevaba historial

    sesion.cambiar_perfil(crear_perfil())
    assert sesion.historial == []
    asistente.responder(sesion, "que me recomiendas de postre?")
    assert [m["role"] for m in modelo.llamadas[-1]] == ["system", "user"]


def test_el_modelo_recibe_como_maximo_los_ultimos_seis_mensajes(asistente, modelo):
    sesion = Sesion()
    for _ in range(6):
        asistente.responder(sesion, "que me recomiendas de postre?")
    assert len(modelo.llamadas[-1]) == 1 + 6 + 1   # system + 6 de historial + mensaje actual


# ---------------------------------------------------------------------------
# Lo que se le envía al modelo
# ---------------------------------------------------------------------------
def test_el_modelo_no_recibe_platos_con_los_alergenos_del_cliente(asistente, modelo, carta):
    sesion = Sesion(perfil=crear_perfil(["gluten"]))
    asistente.responder(sesion, "algo rico de carne")
    contexto = modelo.ultimo_contexto
    for p in carta["platos"]:
        if "gluten" in p["alergenos"]:
            assert p["nombre"] not in contexto


def test_el_mensaje_al_modelo_no_usa_las_frases_que_lo_confundian(asistente, modelo):
    asistente.responder(Sesion(), "algo rico de pasta")
    assert "Notas" not in modelo.ultimo_contexto
    assert "NO es la carta completa" not in modelo.ultimo_contexto


def test_las_pastas_llegan_al_modelo_cuando_no_hay_restricciones(asistente, modelo):
    asistente.responder(Sesion(), "algo rico de pasta")
    assert "Ñoquis" in modelo.ultimo_contexto


def test_cada_regla_del_prompt_esta_en_su_propia_linea():
    """Regresión: las reglas 6-7 y 9-11 llegaron a salir pegadas en una sola línea."""
    prompt = crear_system_prompt(
        {"nombre": "X", "tipo_cocina": "Y", "ciudad": "Z", "horario": "H"}
    )
    for numero in range(1, 12):
        assert f"\n{numero}. " in prompt
