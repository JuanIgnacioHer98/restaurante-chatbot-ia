"""Prueba de humo de la consola: el flujo completo con entradas simuladas."""
import recomendar


def test_flujo_de_la_consola(monkeypatch, capsys, modelo):
    entradas = iter([
        "gluten", "", "",                 # restricciones iniciales
        "que pastas tienen?",             # excluidas por el gluten
        "/restricciones", "", "", "",     # se quitan las restricciones
        "que pastas tienen?",             # ahora aparecen
        "salir",
    ])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(entradas))

    recomendar.main()

    salida = capsys.readouterr().out
    assert "Las pastas no son compatibles con tus restricciones (contienen gluten)" in salida
    assert "Restricciones activas: ninguna." in salida
    assert "Ñoquis de patata con salsa de tomate" in salida
    assert modelo.llamadas == []          # todo se resolvió sin llamar al modelo
