"""Tests de los límites de uso (limites.py) y de cómo los aplica la API."""
import datetime

import pytest

import api as modulo_api
import llm
from limites import CupoAgotado, CupoDiario, LimitePorVentana


class Reloj:
    """Reloj que se mueve a mano, para probar ventanas de tiempo sin esperar."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


# ---------------------------------------------------------------------------
# LimitePorVentana
# ---------------------------------------------------------------------------
def test_deja_pasar_hasta_el_maximo_y_luego_dice_cuanto_esperar():
    reloj = Reloj()
    limite = LimitePorVentana(3, 60, reloj)
    assert [limite.comprobar("a") for _ in range(3)] == [0, 0, 0]
    reloj.t += 20
    assert limite.comprobar("a") == pytest.approx(40)   # la primera libera su hueco a los 60 s


def test_al_pasar_la_ventana_se_puede_volver_a_enviar():
    reloj = Reloj()
    limite = LimitePorVentana(2, 60, reloj)
    limite.comprobar("a"), limite.comprobar("a")
    assert limite.comprobar("a") > 0
    reloj.t += 60
    assert limite.comprobar("a") == 0


def test_cada_ip_tiene_su_propia_cuenta():
    limite = LimitePorVentana(1, 60, Reloj())
    assert limite.comprobar("a") == 0
    assert limite.comprobar("a") > 0
    assert limite.comprobar("b") == 0


def test_una_peticion_rechazada_no_alarga_la_espera():
    reloj = Reloj()
    limite = LimitePorVentana(1, 60, reloj)
    limite.comprobar("a")
    for _ in range(50):
        reloj.t += 1
        limite.comprobar("a")                    # intentos rechazados
    reloj.t += 10                                # 60 s desde la ÚNICA petición aceptada
    assert limite.comprobar("a") == 0


@pytest.mark.parametrize("maximo", [0, -1])
def test_un_maximo_de_cero_desactiva_el_limite(maximo):
    limite = LimitePorVentana(maximo, 60, Reloj())
    assert all(limite.comprobar("a") == 0 for _ in range(1000))


def test_la_memoria_esta_acotada():
    reloj = Reloj()
    limite = LimitePorVentana(5, 60, reloj, max_claves=100)
    for i in range(1000):
        reloj.t += 0.01
        limite.comprobar(f"ip{i}")
    assert len(limite._registro) <= 100


# ---------------------------------------------------------------------------
# CupoDiario
# ---------------------------------------------------------------------------
def test_el_cupo_se_agota_y_se_renueva_al_dia_siguiente():
    dia = [datetime.date(2026, 12, 1)]
    cupo = CupoDiario(2, hoy=lambda: dia[0])
    cupo.consumir(), cupo.consumir()
    with pytest.raises(CupoAgotado):
        cupo.consumir()
    dia[0] += datetime.timedelta(days=1)
    cupo.consumir()                              # nuevo día: vuelve a haber cupo


def test_un_cupo_de_cero_no_limita():
    cupo = CupoDiario(0)
    for _ in range(1000):
        cupo.consumir()


def test_llm_gasta_una_llamada_del_cupo_antes_de_llamar_al_modelo(monkeypatch):
    llamadas = []
    monkeypatch.setattr(llm, "cupo", CupoDiario(1))
    monkeypatch.setattr(llm, "PROVEEDOR_LLM", "ollama")
    monkeypatch.setattr(llm.ollama, "chat", lambda **kw: llamadas.append(1) or {"message": {"content": "hola"}})
    assert llm.generar_respuesta([{"role": "user", "content": "x"}]) == "hola"
    with pytest.raises(CupoAgotado):
        llm.generar_respuesta([{"role": "user", "content": "x"}])
    assert len(llamadas) == 1                    # la segunda NO llegó a Ollama


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def crear_sesion(cliente, **restricciones):
    r = cliente.post("/sesiones", json=restricciones)
    assert r.status_code == 201, r.text
    return r.json()["sesion_id"]


def chat(cliente, sesion_id, mensaje="que me recomiendas de postre?"):
    return cliente.post("/chat", json={"sesion_id": sesion_id, "mensaje": mensaje})


def test_el_chat_devuelve_429_con_retry_after_al_pasarse_del_limite(cliente, modelo):
    cliente.app.state.limite_chat = LimitePorVentana(2, 60)
    sid = crear_sesion(cliente)
    assert chat(cliente, sid).status_code == 200
    assert chat(cliente, sid).status_code == 200
    r = chat(cliente, sid)
    assert r.status_code == 429
    assert "demasiado rápido" in r.json()["detail"]
    assert 1 <= int(r.headers["retry-after"]) <= 60
    assert len(modelo.llamadas) == 2             # el rechazado NO llegó al modelo


def test_el_limite_del_chat_tambien_frena_sesiones_inventadas(cliente):
    cliente.app.state.limite_chat = LimitePorVentana(1, 60)
    assert chat(cliente, "no-existe").status_code == 404
    assert chat(cliente, "no-existe").status_code == 429


def test_limite_de_conversaciones_nuevas(cliente):
    cliente.app.state.limite_sesiones = LimitePorVentana(2, 3600)
    crear_sesion(cliente), crear_sesion(cliente)
    r = cliente.post("/sesiones", json={})
    assert r.status_code == 429 and "demasiadas conversaciones" in r.json()["detail"]


def test_leer_la_carta_y_el_horario_no_tienen_limite(cliente):
    cliente.app.state.limite_chat = LimitePorVentana(1, 60)
    cliente.app.state.limite_sesiones = LimitePorVentana(1, 3600)
    for _ in range(20):
        assert cliente.get("/carta").status_code == 200
        assert cliente.get("/horario").status_code == 200


def test_maximo_de_mensajes_por_conversacion(cliente, monkeypatch):
    monkeypatch.setattr(modulo_api, "MENSAJES_POR_SESION", 2)
    sid, otra = crear_sesion(cliente), crear_sesion(cliente)
    assert chat(cliente, sid).status_code == 200
    assert chat(cliente, sid).status_code == 200
    r = chat(cliente, sid)
    assert r.status_code == 429 and "máximo de mensajes" in r.json()["detail"]
    assert chat(cliente, otra).status_code == 200  # otra conversación no se ve afectada


def test_un_mensaje_que_falla_no_gasta_mensajes_de_la_conversacion(cliente, modelo, monkeypatch):
    monkeypatch.setattr(modulo_api, "MENSAJES_POR_SESION", 1)
    sid = crear_sesion(cliente)
    modelo.error = ConnectionError("Ollama apagado")
    assert chat(cliente, sid).status_code == 503
    modelo.error = None
    assert chat(cliente, sid).status_code == 200  # sigue teniendo su mensaje


def test_cupo_diario_agotado_da_un_503_claro_y_la_carta_sigue_funcionando(cliente, modelo):
    modelo.error = CupoAgotado()                 # lo que lanza llm.generar_respuesta al agotarse
    sid = crear_sesion(cliente)
    r = chat(cliente, sid)
    assert r.status_code == 503
    assert "límite de uso de hoy" in r.json()["detail"]
    assert cliente.get("/carta").status_code == 200


# --- IP del cliente ---------------------------------------------------------
def test_sin_proxy_se_ignora_x_forwarded_for(cliente, monkeypatch):
    """Si no hay proxy de confianza, X-Forwarded-For lo escribe el cliente: no se puede creer."""
    monkeypatch.setattr(modulo_api, "CONFIAR_EN_PROXY", False)
    cliente.app.state.limite_chat = LimitePorVentana(1, 60)
    for i in range(2):
        r = cliente.post("/chat", json={"sesion_id": "x", "mensaje": "hola"},
                         headers={"X-Forwarded-For": f"10.0.0.{i}"})
    assert r.status_code == 429                   # cambiar la cabecera NO sirve para saltarse el límite


def test_con_proxy_de_confianza_se_cuenta_la_ip_que_anadio_el_proxy(cliente, monkeypatch):
    monkeypatch.setattr(modulo_api, "CONFIAR_EN_PROXY", True)
    cliente.app.state.limite_chat = LimitePorVentana(1, 60)

    def pedir(cabecera):
        return cliente.post("/chat", json={"sesion_id": "x", "mensaje": "hola"},
                            headers={"X-Forwarded-For": cabecera}).status_code

    assert pedir("falsa-1, 203.0.113.7") == 404   # la IP real es la última: 203.0.113.7
    assert pedir("falsa-2, 203.0.113.7") == 429   # mismo cliente aunque cambie lo que escribe antes
    assert pedir("falsa-2, 198.51.100.9") == 404  # otro cliente
