"""
indexar.py
Lee la carta, convierte cada plato en un vector con bge-m3 y lo guarda en
Chroma junto con su texto y sus metadatos.

Hay que ejecutarlo la primera vez y cada vez que cambies carta.json.

Uso:  python indexar.py
"""
import json

import chromadb

from config import NOMBRE_COLECCION, RUTA_CARTA, RUTA_CHROMA
from llm import obtener_embeddings


def cargar_carta() -> dict:
    with open(RUTA_CARTA, encoding="utf-8") as f:
        return json.load(f)


def texto_para_indexar(plato: dict) -> str:
    """
    Texto que se convierte en vector. Aquí está la clave de la calidad de la
    búsqueda: incluimos todo lo que un cliente podría mencionar al preguntar
    (ingredientes, tamaño, para qué ocasión sirve el plato...).
    """
    return (
        f"{plato['nombre']}. {plato['descripcion']} "
        f"Categoría: {plato['categoria']}. "
        f"Ingredientes: {', '.join(plato['ingredientes'])}. "
        f"Porción {plato['porcion']} para {plato['personas']} persona(s). "
        f"Ideal para: {', '.join(plato['ideal_para'])}."
    )


def metadatos(plato: dict) -> dict:
    """
    Datos que Chroma usará para FILTRAR (precio, dieta...).
    Chroma solo admite valores simples (texto, número, booleano), no listas;
    por eso los alérgenos se guardan como un texto separado por comas.
    """
    return {
        "nombre": plato["nombre"],
        "categoria": plato["categoria"],
        "precio": float(plato["precio"]),
        "vegetariano": plato["vegetariano"],
        "vegano": plato["vegano"],
        "sin_gluten": plato["sin_gluten"],
        "picante": plato["picante"],
        "alergenos": ",".join(plato["alergenos"]),
    }


def main() -> None:
    platos = cargar_carta()["platos"]
    textos = [texto_para_indexar(p) for p in platos]

    print(f"Generando vectores para {len(platos)} platos...")
    vectores = obtener_embeddings(textos)

    cliente = chromadb.PersistentClient(path=str(RUTA_CHROMA))

    # Borramos la colección anterior para que no queden platos viejos.
    try:
        cliente.delete_collection(NOMBRE_COLECCION)
    except Exception:
        pass  # la primera vez no existe: no pasa nada

    # "cosine" mide la similitud por el ángulo entre vectores: lo habitual en texto.
    coleccion = cliente.create_collection(
        name=NOMBRE_COLECCION,
        metadata={"hnsw:space": "cosine"},
    )
    coleccion.add(
        ids=[p["id"] for p in platos],
        embeddings=vectores,
        documents=textos,
        metadatas=[metadatos(p) for p in platos],
    )
    print(f"Listo: {coleccion.count()} platos indexados en '{RUTA_CHROMA}'.")


if __name__ == "__main__":
    main()
