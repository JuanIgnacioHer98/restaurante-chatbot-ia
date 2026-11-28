"""Tests de CORS: qué webs pueden llamar a la API desde el navegador."""
import pytest

from config import CORS_ORIGINS

PERMITIDO = CORS_ORIGINS[0]
AJENO = "https://web-desconocida.example"


def preflight(cliente, origen, metodo="POST"):
    """La petición previa que hace el navegador antes de un POST/PUT con JSON."""
    return cliente.options(
        "/chat",
        headers={
            "Origin": origen,
            "Access-Control-Request-Method": metodo,
            "Access-Control-Request-Headers": "content-type",
        },
    )


@pytest.mark.parametrize("metodo", ["GET", "POST", "PUT"])
def test_un_origen_autorizado_puede_hacer_la_peticion_previa(cliente, metodo):
    r = preflight(cliente, PERMITIDO, metodo)
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == PERMITIDO


def test_un_origen_desconocido_es_rechazado(cliente):
    r = preflight(cliente, AJENO)
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers


def test_un_metodo_no_permitido_es_rechazado(cliente):
    assert preflight(cliente, PERMITIDO, "DELETE").status_code == 400


def test_las_respuestas_normales_llevan_la_cabecera_solo_para_origenes_autorizados(cliente):
    ok = cliente.get("/salud", headers={"Origin": PERMITIDO})
    assert ok.headers["access-control-allow-origin"] == PERMITIDO
    ajeno = cliente.get("/salud", headers={"Origin": AJENO})
    assert "access-control-allow-origin" not in ajeno.headers


def test_nunca_se_autoriza_cualquier_origen():
    assert "*" not in CORS_ORIGINS
