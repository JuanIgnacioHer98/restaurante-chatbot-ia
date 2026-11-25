"""
validar_carta.py
Comprueba que la carta tiene todos los campos y que los datos son coherentes
(por ejemplo: un plato "sin gluten" no puede tener gluten entre sus alérgenos).
Ejecútalo SIEMPRE antes de indexar: si la carta tiene un error, el bot
recomendará mal, y en el caso de los alérgenos puede ser peligroso.

Uso:  python validar_carta.py
"""
import json
import sys

from config import ALERGENOS_VALIDOS, RUTA_CARTA

# Campo -> tipo esperado
CAMPOS = {
    "id": str,
    "nombre": str,
    "categoria": str,
    "descripcion": str,
    "ingredientes": list,
    "precio": (int, float),
    "alergenos": list,
    "vegetariano": bool,
    "vegano": bool,
    "sin_gluten": bool,
    "picante": int,
    "tiempo_preparacion_min": int,
    "porcion": str,
    "personas": int,
    "ideal_para": list,
}

# Alérgenos de origen animal: un plato que los lleve no puede ser vegano.
ORIGEN_ANIMAL = {"lacteos", "huevos", "pescado", "crustaceos", "moluscos"}
# Alérgenos que implican carne o pescado: no puede ser vegetariano.
CARNE_O_PESCADO = {"pescado", "crustaceos", "moluscos"}


def validar_plato(plato: dict) -> list[str]:
    """Devuelve la lista de errores de un plato (vacía si todo está bien)."""
    errores = []
    pid = plato.get("id", "¿sin id?")

    # 1. Campos obligatorios y tipos
    for campo, tipo in CAMPOS.items():
        if campo not in plato:
            errores.append(f"{pid}: falta el campo '{campo}'")
        elif not isinstance(plato[campo], tipo):
            errores.append(f"{pid}: '{campo}' tiene un tipo incorrecto")
    if errores:
        return errores  # sin los campos básicos no tiene sentido seguir

    # 2. Alérgenos: solo valores reconocidos
    desconocidos = set(plato["alergenos"]) - ALERGENOS_VALIDOS
    if desconocidos:
        errores.append(f"{pid}: alérgenos no reconocidos {sorted(desconocidos)}")

    # 3. Coherencia entre campos
    alergenos = set(plato["alergenos"])
    if plato["sin_gluten"] == ("gluten" in alergenos):
        errores.append(f"{pid}: 'sin_gluten' contradice la lista de alérgenos")
    if plato["vegano"] and not plato["vegetariano"]:
        errores.append(f"{pid}: es vegano pero no vegetariano")
    if plato["vegano"] and alergenos & ORIGEN_ANIMAL:
        errores.append(f"{pid}: es vegano pero tiene alérgenos de origen animal")
    if plato["vegetariano"] and alergenos & CARNE_O_PESCADO:
        errores.append(f"{pid}: es vegetariano pero contiene pescado o marisco")

    # 4. Rangos razonables
    if plato["precio"] <= 0:
        errores.append(f"{pid}: el precio debe ser mayor que 0")
    if plato["picante"] not in (0, 1, 2, 3):
        errores.append(f"{pid}: 'picante' debe estar entre 0 y 3")
    if plato["tiempo_preparacion_min"] <= 0:
        errores.append(f"{pid}: el tiempo de preparación debe ser mayor que 0")
    return errores


def main() -> int:
    with open(RUTA_CARTA, encoding="utf-8") as f:
        carta = json.load(f)

    platos = carta["platos"]
    errores = []

    # IDs únicos
    ids = [p.get("id") for p in platos]
    repetidos = {i for i in ids if ids.count(i) > 1}
    if repetidos:
        errores.append(f"IDs repetidos: {sorted(repetidos)}")

    for plato in platos:
        errores.extend(validar_plato(plato))

    if errores:
        print(f"Se encontraron {len(errores)} problemas:")
        for e in errores:
            print(f"  - {e}")
        return 1

    print(f"Carta correcta: {len(platos)} platos validados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
