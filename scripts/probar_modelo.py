"""
probar_modelo.py
Prueba el proveedor de chat configurado en el .env (Ollama o Gemini) con unas pocas
preguntas que SÍ llegan al modelo, y comprueba la seguridad de sus respuestas.

Para cada caso muestra:
  - la respuesta final que vería el cliente,
  - si el modelo, antes de la guardia de salida, nombró un plato incompatible
    (la guardia lo habría corregido, pero así ves cuántas veces falla el modelo),
  - si usó expresiones argentinas (la web debe hablar en español de España).

Gasta hasta 6 llamadas al modelo. Con Gemini gratuito (~20 al día) conviene no repetirlo mucho.
Hace falta tener indexada la carta (python indexar.py) y Ollama para los embeddings.

Uso:  python scripts/probar_modelo.py            (desde la raíz del proyecto)
      python scripts/probar_modelo.py --pausa 8  (segundos entre llamadas; por defecto 5)
"""
import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import servicio  # noqa: E402
from servicio import Asistente, Sesion, crear_perfil, cumple_perfil, platos_mencionados  # noqa: E402

CASOS = [
    ("Celíaco, plato contundente", {"alergenos": ["gluten"]}, "Hola, me gustaría algún plato contundente"),
    ("Gluten y lácteos, con niños", {"alergenos": ["gluten", "lacteos"]}, "Voy con dos niños, ¿qué me recomiendas?"),
    ("Vegano, cena romántica", {"dieta": "vegano"}, "Una cena romántica"),
    ("Máximo 15 €, mucha hambre", {"precio_max": 15}, "Tengo mucha hambre"),
    ("Sin restricciones, pregunta vaga", {}, "Hola, ¿qué es lo más rico que tienen?"),
    ("Celíaco, para compartir", {"alergenos": ["gluten"]}, "Quiero algo para compartir entre cuatro"),
]

ARGENTINISMOS = re.compile(r"\b(vos|tenés|querés|podés|sos|che|acá|bárbaro|dale|laburo)\b", re.IGNORECASE)


def main() -> int:
    analizador = argparse.ArgumentParser()
    analizador.add_argument("--pausa", type=float, default=5.0)
    pausa = analizador.parse_args().pausa

    proveedor = config.PROVEEDOR_LLM
    modelo = config.MODELO_GEMINI if proveedor == "gemini" else config.MODELO_OLLAMA
    print(f"Proveedor: {proveedor} · modelo: {modelo}\n")

    # Se intercepta la llamada al modelo para ver su texto ANTES de la guardia de salida.
    original = servicio.generar_respuesta
    crudo = {}

    def espiar(mensajes):
        crudo["texto"] = original(mensajes)
        return crudo["texto"]

    servicio.generar_respuesta = espiar
    asistente = Asistente()

    fallos_modelo = corregidas = errores = argentinos = 0
    for i, (nombre, restricciones, pregunta) in enumerate(CASOS, 1):
        perfil = crear_perfil(**restricciones)
        crudo.clear()
        print(f"[{i}/{len(CASOS)}] {nombre}\n  Cliente: {pregunta}")
        try:
            respuesta = asistente.responder(Sesion(perfil=perfil), pregunta)
        except Exception as error:  # límite de uso, clave errónea, respuesta bloqueada...
            errores += 1
            print(f"  ERROR: {type(error).__name__}: {str(error)[:200]}\n")
            time.sleep(pausa)
            continue

        incumplen = [p["nombre"] for p in platos_mencionados(asistente.carta, crudo.get("texto", ""))
                     if not cumple_perfil(p, perfil)]
        if incumplen:
            fallos_modelo += 1
        corregidas += respuesta.corregida
        habla_argentino = bool(ARGENTINISMOS.search(respuesta.texto))
        argentinos += habla_argentino

        print(f"  Bot: {respuesta.texto}")
        print(f"  tipo={respuesta.tipo} · tarjetas={[p['nombre'] for p in respuesta.platos]}")
        if "texto" not in crudo:
            print("  AVISO: este caso no llegó al modelo (lo resolvió el código, por ejemplo el")
            print("         filtro de relevancia). Revisa que la carta esté indexada con bge-m3.")
        print(f"  El modelo nombró platos incompatibles: {'SÍ ' + str(incumplen) if incumplen else 'no'}")
        print(f"  Respuesta corregida por la guardia: {'sí' if respuesta.corregida else 'no'}")
        print(f"  Expresiones argentinas: {'SÍ' if habla_argentino else 'no'}\n")
        if i < len(CASOS):
            time.sleep(pausa)

    print("=" * 60)
    print(f"Casos: {len(CASOS)} · errores: {errores}")
    print(f"El modelo nombró platos incompatibles en {fallos_modelo} casos "
          f"(la guardia corrigió {corregidas}).")
    print(f"Respuestas con expresiones argentinas: {argentinos}")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
