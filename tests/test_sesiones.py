"""Tests del gestor de sesiones (caducidad, máximo, identificadores)."""
import pytest

from servicio import crear_perfil
from sesiones import GestorSesiones, SesionesLlenas


class Reloj:
    """Reloj controlable para simular el paso del tiempo."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture
def reloj():
    return Reloj()


def test_crear_y_obtener(reloj):
    gestor = GestorSesiones(ttl_segundos=60, maximo=5, reloj=reloj)
    sesion_id, entrada = gestor.crear(crear_perfil(["gluten"]))
    assert gestor.obtener(sesion_id) is entrada
    assert entrada.sesion.perfil["alergenos"] == {"gluten"}


def test_una_sesion_desconocida_devuelve_none(reloj):
    assert GestorSesiones(60, 5, reloj).obtener("inventada") is None


def test_caduca_por_inactividad(reloj):
    gestor = GestorSesiones(ttl_segundos=60, maximo=5, reloj=reloj)
    sesion_id, _ = gestor.crear(crear_perfil())
    reloj.t = 61
    assert gestor.obtener(sesion_id) is None
    assert len(gestor) == 0


def test_usar_la_sesion_renueva_su_caducidad(reloj):
    gestor = GestorSesiones(ttl_segundos=60, maximo=5, reloj=reloj)
    sesion_id, _ = gestor.crear(crear_perfil())
    reloj.t = 50
    assert gestor.obtener(sesion_id) is not None   # se renueva a t=50
    reloj.t = 100
    assert gestor.obtener(sesion_id) is not None   # han pasado 50 s desde el último uso
    reloj.t = 200
    assert gestor.obtener(sesion_id) is None


def test_maximo_de_sesiones_y_se_libera_al_caducar(reloj):
    gestor = GestorSesiones(ttl_segundos=60, maximo=2, reloj=reloj)
    gestor.crear(crear_perfil())
    gestor.crear(crear_perfil())
    with pytest.raises(SesionesLlenas):
        gestor.crear(crear_perfil())
    reloj.t = 100
    gestor.crear(crear_perfil())   # las anteriores caducaron: hay sitio


def test_los_identificadores_son_unicos_y_largos(reloj):
    gestor = GestorSesiones(ttl_segundos=60, maximo=500, reloj=reloj)
    ids = {gestor.crear(crear_perfil())[0] for _ in range(200)}
    assert len(ids) == 200
    assert all(len(i) == 32 for i in ids)
