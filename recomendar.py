"""
recomendar.py
Cliente de consola del asistente. Solo se ocupa de leer y mostrar texto;
toda la lógica está en servicio.py (la misma que usará la API).

Uso:  python recomendar.py   (antes hay que ejecutar indexar.py)
"""
from config import ALERGENOS_VALIDOS, ETIQUETAS_ALERGENOS
from servicio import Asistente, Sesion, crear_perfil, resumen_perfil


def pedir_perfil() -> dict:
    """Pregunta las restricciones. Enter en cualquier pregunta = sin restricción."""
    print("Cuéntame tus restricciones (Enter para omitir).")
    print(f"Alérgenos disponibles: {', '.join(sorted(ALERGENOS_VALIDOS))}")

    entrada = input("Alergias o intolerancias (separadas por comas): ")
    alergenos = {a.strip().lower() for a in entrada.split(",") if a.strip()}
    desconocidos = alergenos - ALERGENOS_VALIDOS
    if desconocidos:
        print(f"  (Ignoro estos valores, no los reconozco: {sorted(desconocidos)})")
        alergenos -= desconocidos

    dieta = input("Dieta (vegetariano / vegano / Enter para ninguna): ").strip().lower()
    if dieta not in ("", "vegetariano", "vegano"):
        print("  (Dieta no reconocida, no aplico ninguna)")
        dieta = ""

    texto_precio = input("Precio máximo por plato en € (Enter = sin límite): ").strip()
    try:
        precio_max = float(texto_precio.replace(",", ".")) if texto_precio else None
        if precio_max is not None and precio_max <= 0:
            raise ValueError
    except ValueError:
        print("  (Precio no válido, no aplico límite)")
        precio_max = None

    return crear_perfil(alergenos, dieta, precio_max)


def main() -> None:
    try:
        asistente = Asistente()
    except RuntimeError as error:
        print(error)
        return

    nombre = asistente.carta["restaurante"]["nombre"]
    sesion = Sesion(perfil=pedir_perfil())

    print(f"\nBienvenido a {nombre}.\n"
          "Escribe '/carta' para ver todos los platos compatibles o 'salir' para terminar.\n")
    print(resumen_perfil(sesion.perfil) + " Escribe /restricciones para cambiarlas.\n")

    while True:
        pregunta = input("Tú: ").strip()
        if not pregunta:
            continue
        if pregunta.lower() in {"salir", "exit", "quit"}:
            break

        # Comandos de la consola (no usan el modelo)
        if pregunta.lower() == "/restricciones":
            sesion.cambiar_perfil(pedir_perfil())  # también reinicia el historial
            print(f"Bot: Hecho. {resumen_perfil(sesion.perfil)}\n")
            continue

        if pregunta.lower() == "/carta":
            for p in asistente.carta_compatible(sesion.perfil):
                alergenos = ", ".join(ETIQUETAS_ALERGENOS[a] for a in p["alergenos"]) or "ninguno"
                print(f"  - {p['nombre']}: {p['precio']:.2f} € (alérgenos: {alergenos})")
            print()
            continue

        # Todo lo demás lo resuelve el servicio
        respuesta = asistente.responder(sesion, pregunta)
        print(f"Bot: {respuesta.texto}")
        if respuesta.aviso_alergenos:
            print("(Aviso: confirma siempre los alérgenos con el personal del restaurante.)")
        if respuesta.categorias_excluidas or respuesta.tipo in ("fuera_de_tema", "categoria_excluida"):
            print(f"({resumen_perfil(sesion.perfil)} Puedes cambiarlas con /restricciones.)")
        print()


if __name__ == "__main__":
    main()
