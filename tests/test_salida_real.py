"""
Tests con respuestas REALES de los modelos (Gemini y Qwen), copiadas de
scripts/probar_modelo.py, y con los arreglos que salieron de revisarlas:

  - tarjetas: solo los platos que el texto recomienda, no los que aparecen como
    ingredientes o palabras sueltas de otro plato;
  - un plato dicho por su nombre completo se reconoce siempre;
  - el recordatorio de alérgenos que añade el modelo no se duplica con el del código.
"""
import re

import pytest

from servicio import (
    Sesion,
    crear_perfil,
    cumple_perfil,
    platos_mencionados,
    platos_recomendados,
    quitar_avisos_de_alergenos,
)


def ids(platos):
    return [p["id"] for p in platos]


RESPUESTAS_REALES = [
    ('¡Hola! Para algo bien contundente, te recomiendo el costillar de ternera asado a fuego lento, que queda súper tierno y jugoso. Otra opción perfecta es la parrillada para dos personas, ideal para compartir un surtido de carnes con su chimichurri casero. ¡Te van a encantar!',
     ['par-04', 'par-06']),  # Gemini 1
    ('¡Hola! Qué alegría que vengas a Brasas del Plata con los niños. Para los peques y para compartir, te recomiendo las patatas fritas, que suelen gustar mucho a todos y son muy fáciles de comer. También te sugiero la ensalada mixta, que es fresquita y ligera para acompañar. Y para terminar, el sorbete de limón es perfecto porque es un postre fresco y sin lácteos ni huevo. ¡Os esperamos con los brazos abiertos!',
     ['gua-01', 'ens-01', 'pos-03']),  # Gemini 2
    ('¡Qué gran plan tienes para esta noche! Para una cena romántica, te recomiendo empezar con unas berenjenas asadas con tomate y chimichurri, que son sabrosas y tienen un toque casero estupendo. Si os apetece algo más contundente, la hamburguesa de lentejas con patatas rústicas es una opción estupenda para compartir. Eso sí, como la hamburguesa lleva pan de semillas, recuerda confirmar los alérgenos con nuestro personal si tenéis alguna alergia. ¡Os esperamos en Brasas del Plata para disfrutar de la velada!',
     ['veg-01', 'veg-03']),  # Gemini 3
    ('¡Hola! Como tienes mucha hambre, te recomiendo empezar con una ensalada mixta para abrir boca y seguir con la hamburguesa de lentejas con patatas rústicas, que viene en porción grande y te dejará bien lleno. De postre, puedes rematar con el flan casero con dulce de leche y nata. ¡Te van a encantar! Eso sí, recuerda confirmar los alérgenos con nuestro personal antes de pedir.',
     ['ens-01', 'veg-03', 'pos-01']),  # Gemini 4
    ('¡Hola! Para empezar, te recomiendo la tabla de embutidos y quesos, que es ideal para picar en grupo con su selección de salami, jamón cocido, queso provolone y queso curado con pan tostado. Como plato principal, tienes el pollo a la parrilla con limón y hierbas, que es medio pollo marinado y asado a la parrilla, quedando muy jugoso por dentro y dorado por fuera. Y para terminar, el flan casero con dulce de leche y nata es un delicioso flan casero de huevo y vainilla que te va a encantar. ¡Te esperamos en Brasas del Plata!',
     ['ent-06', 'par-05', 'pos-01']),  # Gemini 5
    ('¡Hola! Para cuatro personas te recomiendo empezar con la provoleta a la parrilla, un queso provolone fundido perfecto para abrir el apetito. Como plato principal, la parrillada para dos personas os va a encantar porque lleva un surtido completo con chorizo criollo, morcilla, costillar, entraña y pollo con chimichurri casero. Si tenéis alguna alergia, recordad confirmarlo siempre con nuestro personal. ¡Os esperamos en Brasas del Plata!',
     ['par-06', 'ent-04']),  # Gemini 6
    ('¡Hola! Te recomendaría el costillar de ternera asado a fuego lento, muy tierno y con sabor intenso, o la parrillada para dos personas, un surtido variado perfecto para una comida rica y contundente.',
     ['par-04', 'par-06']),  # Qwen 1
    ('Para vosotros, te recomendaría la parrillada para dos personas (46 €). Es perfecta para compartir y disfrutar con los niños. También podríamos acompañarla con una porción de patatas fritas (4,50 €) para dar un toque más ligero a la mesa.',
     ['par-06', 'gua-01']),  # Qwen 2
    ('Para una cena romántica, te recomendaría la hamburguesa de lentejas con patatas rústicas. Es un plato sabroso y original que seguro cautivará a tu pareja. También podríamos acompañarla con berenjenas asadas para darle un toque especial y variado al menú.',
     ['veg-03', 'veg-01']),  # Qwen 3
    ('¡Qué bien! Te recomiendo la hamburguesa de lentejas con patatas rústicas, perfecta para saciar tu hambre, o la ensalada mixta, fresca y ligera. ¿Te apetecen algo más?',
     ['veg-03', 'ens-01']),  # Qwen 4
    ('¡Hola! Te recomendaría el pollo a la parrilla con limón y hierbas o la tabla de embutidos y quesos. El pollo es jugoso y delicioso, mientras que la tabla perfecta para compartir con amigos. ¿Te apetece probar alguna de estas opciones?',
     ['par-05', 'ent-06']),  # Qwen 5
    ('Para compartir entre cuatro, te recomendaría la parrillada para dos personas (46,00 €). Es un surtido variado que incluye chorizo criollo, morcilla, costillar, entraña y pollo, todo acompañado de chimichurri casero. También podrías probar la provoleta a la parrilla (9,50 €), que es perfecta para compartir y se sirve muy caliente.',
     ['par-06', 'ent-04']),  # Qwen 6
]


@pytest.mark.parametrize("texto, esperado", RESPUESTAS_REALES)
def test_las_tarjetas_son_solo_los_platos_que_el_modelo_recomienda(carta, texto, esperado):
    assert ids(platos_recomendados(carta, texto)) == esperado


@pytest.mark.parametrize("texto, esperado", RESPUESTAS_REALES)
def test_las_tarjetas_siempre_son_un_subconjunto_de_lo_que_vigila_la_guardia(carta, texto, esperado):
    """La guardia ve MÁS que las tarjetas: nunca puede haber una tarjeta que ella no revisó."""
    assert set(ids(platos_recomendados(carta, texto))) <= set(ids(platos_mencionados(carta, texto)))


def test_el_texto_de_la_carta_con_ingredientes_no_hace_aparecer_otros_platos(carta):
    """La descripción de la tabla incluye jamón y queso, pero eso no recomienda la empanada."""
    texto = "Te recomiendo la tabla de embutidos y quesos, con salami, jamón cocido y queso curado."
    assert ids(platos_recomendados(carta, texto)) == ["ent-06"]
    # La guardia sí los ve (prefiere pasarse de cauta): es lo que se quiere.
    assert "ent-02" in ids(platos_mencionados(carta, texto))


def test_un_plato_nombrado_por_completo_es_tarjeta_aunque_otro_lo_cite_como_ingrediente(carta):
    """El chorizo criollo está en la ficha de la parrillada, pero si se recomienda aparte, cuenta."""
    texto = "Te recomiendo la parrillada para dos personas y también el chorizo criollo a la parrilla."
    assert ids(platos_recomendados(carta, texto)) == ["par-06", "ent-05"]


def test_un_plato_con_nombre_abreviado_sigue_siendo_una_tarjeta(carta):
    assert ids(platos_recomendados(carta, "Te recomiendo la parrillada, es para compartir.")) == ["par-06"]
    assert ids(platos_recomendados(carta, "Una empanada de jamón y queso para empezar.")) == ["ent-02"]


# ---------------------------------------------------------------------------
# Un plato dicho por su nombre completo se reconoce SIEMPRE
# ---------------------------------------------------------------------------
def test_todos_los_platos_se_reconocen_por_su_nombre_completo(carta):
    """
    Seguridad: si la guardia no reconociera un plato, no podría comprobar sus alérgenos.
    Este test protege la carta cuando se añadan platos con nombres parecidos a otros.
    """
    for plato in carta["platos"]:
        nombre = re.sub(r"\s*\([^)]*\)", "", plato["nombre"]).strip()
        for frase in (f"Te recomiendo {nombre}.", f"Te recomiendo {nombre.lower()} sin dudarlo."):
            assert plato["id"] in ids(platos_mencionados(carta, frase)), f"No se reconoce: {frase}"


def test_patatas_fritas_se_reconoce_pero_no_dentro_de_una_milanesa(carta):
    assert ids(platos_mencionados(carta, "Acompáñalo con unas patatas fritas.")) == ["gua-01"]
    assert ids(platos_mencionados(carta, "Te va bien la milanesa de ternera con patatas fritas.")) == ["par-07"]


# ---------------------------------------------------------------------------
# Aviso de alérgenos: lo pone el código, no el modelo
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Te recomiendo la provoleta. Recuerda confirmar los alérgenos con nuestro personal.",
         "Te recomiendo la provoleta."),
        ("Te recomiendo la provoleta. Si tenéis alguna alergia, recordad confirmarlo con nuestro personal. ¡Os esperamos!",
         "Te recomiendo la provoleta. ¡Os esperamos!"),
        ("Te recomiendo la provoleta.", "Te recomiendo la provoleta."),
        # Si solo hubiera el recordatorio, se deja el texto tal cual (nunca una respuesta vacía)
        ("Recuerda confirmar los alérgenos con el personal.", "Recuerda confirmar los alérgenos con el personal."),
    ],
)
def test_se_quita_el_recordatorio_de_alergenos_del_modelo(texto, esperado):
    assert quitar_avisos_de_alergenos(texto) == esperado


def test_la_respuesta_no_duplica_el_aviso_pero_el_aviso_del_codigo_sigue(asistente, modelo):
    modelo.texto = "Te recomiendo la provoleta a la parrilla. Recuerda confirmar los alérgenos con nuestro personal."
    r = asistente.responder(Sesion(perfil=crear_perfil(["sesamo"])), "algo para picar")
    assert "alérgenos" not in r.texto
    assert r.aviso_alergenos is True          # lo muestra la web / la consola por código
    assert ids(r.platos) == ["ent-04"]


def test_las_tarjetas_de_una_respuesta_cumplen_siempre_las_restricciones(asistente, modelo):
    perfil = crear_perfil(["gluten", "lacteos"])
    modelo.texto = RESPUESTAS_REALES[1][0]    # Gemini: patatas fritas, ensalada y sorbete
    r = asistente.responder(Sesion(perfil=perfil), "que me recomiendas de postre?")
    assert r.platos and all(cumple_perfil(p, perfil) for p in r.platos)
