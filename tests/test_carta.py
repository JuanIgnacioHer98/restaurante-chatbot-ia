"""Tests de los datos: la carta y su validador."""
import copy

import pytest

from config import CATEGORIAS_POR_PALABRAS, NOMBRES_CATEGORIAS
from validar_carta import validar_plato


def test_la_carta_no_tiene_errores(carta):
    errores = [e for plato in carta["platos"] for e in validar_plato(plato)]
    assert errores == []


def test_los_ids_son_unicos(carta):
    ids = [p["id"] for p in carta["platos"]]
    assert len(ids) == len(set(ids))


def test_las_categorias_que_usa_el_codigo_existen_en_la_carta(carta):
    categorias = {p["categoria"] for p in carta["platos"]}
    assert set(CATEGORIAS_POR_PALABRAS) <= categorias
    assert set(NOMBRES_CATEGORIAS) <= categorias


@pytest.mark.parametrize(
    "cambio, fragmento_del_error",
    [
        ({"alergenos": ["gluten"], "sin_gluten": True}, "sin_gluten"),
        ({"vegano": True, "vegetariano": False}, "vegano"),
        ({"alergenos": ["lacteos"], "vegano": True, "vegetariano": True}, "origen animal"),
        ({"alergenos": ["polen"]}, "no reconocidos"),
        ({"precio": 0}, "precio"),
        ({"picante": 7}, "picante"),
    ],
)
def test_el_validador_detecta_datos_incoherentes(carta, cambio, fragmento_del_error):
    plato = {**copy.deepcopy(carta["platos"][0]), **cambio}
    assert any(fragmento_del_error in e for e in validar_plato(plato))
