"""Tests de la API HTTP (api.py)."""
import threading

import pytest

from servicio import cumple_perfil, crear_perfil
from sesiones import GestorSesiones


def crear_sesion(cliente, **restricciones):
    r = cliente.post("/sesiones", json=restricciones)
    assert r.status_code == 201
    return r.json()["sesion_id"]


def chat(cliente, sesion_id, mensaje):
    return cliente.post("/chat", json={"sesion_id": sesion_id, "mensaje": mensaje})


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def test_salud(cliente, carta):
    d = cliente.get("/salud").json()
    assert d["estado"] == "ok" and d["platos"] == len(carta["platos"])


def test_horario(cliente, carta):
    assert cliente.get("/horario").json()["horario"] == carta["restaurante"]["horario"]


def test_la_raiz_redirige_a_la_documentacion(cliente):
    r = cliente.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs"


def test_carta_sin_filtros(cliente, carta):
    d = cliente.get("/carta").json()
    assert d["total"] == len(carta["platos"]) == len(d["platos"])


def test_carta_filtrada_por_alergeno(cliente, carta):
    d = cliente.get("/carta?alergenos=gluten").json()
    esperados = [p for p in carta["platos"] if "gluten" not in p["alergenos"]]
    assert d["total"] == len(esperados)
    assert all(p["sin_gluten"] and "gluten" not in p["alergenos"] for p in d["platos"])


def test_los_alergenos_se_pueden_repetir_o_separar_por_comas(cliente):
    repetidos = cliente.get("/carta?alergenos=gluten&alergenos=lacteos").json()
    con_comas = cliente.get("/carta?alergenos=gluten,lacteos").json()
    assert repetidos["total"] == con_comas["total"]
    assert all(not {"gluten", "lacteos"} & set(p["alergenos"]) for p in repetidos["platos"])


def test_carta_filtrada_por_dieta_y_precio(cliente):
    d = cliente.get("/carta?dieta=vegano").json()
    assert d["total"] > 0 and all(p["vegano"] for p in d["platos"])
    d = cliente.get("/carta?precio_max=5&alergenos=lacteos&dieta=vegetariano").json()
    assert all(p["precio"] <= 5 and "lacteos" not in p["alergenos"] and p["vegetariano"]
               for p in d["platos"])


def test_los_alergenos_tambien_llegan_con_tilde(cliente):
    platos = {p["id"]: p for p in cliente.get("/carta").json()["platos"]}
    assert platos["ent-04"]["alergenos_texto"] == ["lácteos"]


@pytest.mark.parametrize(
    "url",
    ["/carta?alergenos=polen", "/carta?dieta=vegan", "/carta?precio_max=0", "/carta?precio_max=abc"],
)
def test_carta_con_filtros_invalidos_devuelve_422(cliente, url):
    assert cliente.get(url).status_code == 422


# ---------------------------------------------------------------------------
# Sesiones
# ---------------------------------------------------------------------------
def test_crear_sesion_sin_cuerpo(cliente):
    r = cliente.post("/sesiones")
    assert r.status_code == 201 and len(r.json()["sesion_id"]) == 32
    assert "ninguna" in r.json()["restricciones"]


def test_crear_sesion_con_restricciones(cliente):
    r = cliente.post("/sesiones", json={"alergenos": ["gluten"], "precio_max": 15})
    assert "sin gluten" in r.json()["restricciones"] and "15.00" in r.json()["restricciones"]


@pytest.mark.parametrize(
    "cuerpo", [{"alergenos": ["polen"]}, {"dieta": "vegan"}, {"precio_max": 0}]
)
def test_crear_sesion_con_restricciones_invalidas_devuelve_422(cliente, cuerpo):
    assert cliente.post("/sesiones", json=cuerpo).status_code == 422


def test_una_sesion_desconocida_devuelve_404_y_no_se_crea_ninguna(cliente):
    antes = len(cliente.app.state.gestor)
    r = chat(cliente, "inventada", "hola")
    assert r.status_code == 404 and "POST /sesiones" in r.json()["detail"]
    assert cliente.put("/sesiones/inventada/restricciones", json={}).status_code == 404
    assert len(cliente.app.state.gestor) == antes


def test_el_maximo_de_sesiones_devuelve_503_y_las_caducadas_liberan_sitio(cliente):
    t = [0.0]
    cliente.app.state.gestor = GestorSesiones(ttl_segundos=60, maximo=2, reloj=lambda: t[0])
    a = crear_sesion(cliente)
    crear_sesion(cliente)
    assert cliente.post("/sesiones").status_code == 503
    t[0] = 100
    assert chat(cliente, a, "que horarios tienen?").status_code == 404   # caducó
    assert cliente.post("/sesiones").status_code == 201


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------
def test_chat_horario_sin_modelo(cliente, modelo):
    r = chat(cliente, crear_sesion(cliente), "que horarios tienen?").json()
    assert r["tipo"] == "horario" and r["aviso"] is None and modelo.llamadas == []


def test_chat_detalle_con_aviso_de_alergenos(cliente, modelo):
    sid = crear_sesion(cliente, alergenos=["gluten"])
    r = chat(cliente, sid, "que incluye la parrillada para dos personas?").json()
    assert r["tipo"] == "detalle_plato" and r["platos"][0]["id"] == "par-06"
    assert r["aviso_alergenos"] and r["aviso"].startswith("Confirma siempre")
    assert modelo.llamadas == []


def test_chat_categoria_excluida(cliente, modelo):
    sid = crear_sesion(cliente, alergenos=["gluten"])
    r = chat(cliente, sid, "que pastas tienen?").json()
    assert r["tipo"] == "categoria_excluida" and r["categorias_excluidas"] == ["pasta"]
    assert "sin gluten" in r["restricciones"] and modelo.llamadas == []


def test_chat_recomendacion_devuelve_solo_los_platos_mencionados(cliente, modelo):
    modelo.texto = "Te recomiendo la provoleta a la parrilla y el flan casero."
    r = chat(cliente, crear_sesion(cliente), "que me recomiendas de postre?").json()
    assert r["tipo"] == "recomendacion"
    assert [p["id"] for p in r["platos"]] == ["ent-04", "pos-01"]
    assert r["platos"][0]["alergenos_texto"] == ["lácteos"]


def test_chat_nunca_ofrece_un_plato_incompatible_aunque_el_modelo_se_equivoque(cliente, modelo, carta):
    modelo.texto = "Te recomiendo la milanesa napolitana con patatas fritas."
    sid = crear_sesion(cliente, alergenos=["gluten"])
    r = chat(cliente, sid, "que me recomiendas de carne con hambre?").json()
    perfil = crear_perfil(["gluten"])
    por_id = {p["id"]: p for p in carta["platos"]}
    assert r["platos"] and all(cumple_perfil(por_id[p["id"]], perfil) for p in r["platos"])
    assert "milanesa" not in r["texto"].lower()


def test_las_sesiones_son_independientes(cliente):
    con_gluten = crear_sesion(cliente, alergenos=["gluten"])
    sin_restricciones = crear_sesion(cliente)
    assert chat(cliente, con_gluten, "que pastas tienen?").json()["tipo"] == "categoria_excluida"
    r = chat(cliente, sin_restricciones, "que pastas tienen?").json()
    assert r["tipo"] == "listado_categoria" and len(r["platos"]) == 3


def test_cambiar_las_restricciones_actualiza_el_filtro_y_reinicia_el_historial(cliente, modelo):
    sid = crear_sesion(cliente, alergenos=["gluten"])
    chat(cliente, sid, "que me recomiendas de postre?")
    chat(cliente, sid, "que me recomiendas de carne?")
    assert len(modelo.llamadas[-1]) > 2

    r = cliente.put(f"/sesiones/{sid}/restricciones", json={})
    assert r.status_code == 200 and "ninguna" in r.json()["restricciones"]
    assert chat(cliente, sid, "que pastas tienen?").json()["tipo"] == "listado_categoria"
    chat(cliente, sid, "que me recomiendas de postre?")
    assert [m["role"] for m in modelo.llamadas[-1]] == ["system", "user"]


@pytest.mark.parametrize("mensaje", ["", "   ", "x" * 501])
def test_mensajes_vacios_o_demasiado_largos_devuelven_422(cliente, mensaje):
    assert chat(cliente, crear_sesion(cliente), mensaje).status_code == 422


def test_los_espacios_alrededor_del_mensaje_se_ignoran(cliente):
    assert chat(cliente, crear_sesion(cliente), "  que horarios tienen?  ").status_code == 200


def test_si_el_modelo_falla_devuelve_503_sin_detalles_internos_y_la_sesion_se_recupera(cliente, modelo):
    sid = crear_sesion(cliente)
    modelo.error = ConnectionError("Ollama apagado")
    r = chat(cliente, sid, "que me recomiendas de postre?")
    assert r.status_code == 503
    assert "Ollama" not in r.text and "ConnectionError" not in r.text
    modelo.error = None
    assert chat(cliente, sid, "que me recomiendas de postre?").status_code == 200


def test_mensajes_simultaneos_en_una_sesion_no_mezclan_el_historial(cliente, modelo):
    sid = crear_sesion(cliente)
    codigos = []
    hilos = [
        threading.Thread(
            target=lambda: codigos.append(chat(cliente, sid, "que me recomiendas de postre?").status_code)
        )
        for _ in range(8)
    ]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    historial = cliente.app.state.gestor.obtener(sid).sesion.historial
    assert codigos.count(200) == 8
    assert [m["role"] for m in historial] == ["user", "assistant"] * 8


def test_las_rutas_esperadas_estan_documentadas(cliente):
    rutas = set(cliente.get("/openapi.json").json()["paths"])
    assert {"/salud", "/horario", "/carta", "/sesiones", "/chat",
            "/sesiones/{sesion_id}/restricciones"} <= rutas
