"""
api.py
API HTTP del asistente. Fase 2, paso 2: endpoints de solo lectura
(/salud, /horario, /carta). El chat llegará en el paso 3.

La API no contiene lógica propia: valida datos, llama a servicio.py y devuelve
la respuesta. Así la consola y la API siempre se comportan igual.

Uso:   uvicorn api:app --reload
Docs:  http://127.0.0.1:8000/docs   (página interactiva para probar los endpoints)
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from config import ETIQUETAS_ALERGENOS, PROVEEDOR_LLM
from servicio import Asistente, crear_perfil, resumen_perfil


# ---------------------------------------------------------------------------
# Arranque: el Asistente se crea UNA vez y se comparte entre todas las peticiones
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Si falta la base vectorial, el servidor no arranca y muestra el motivo
    # ("Ejecuta primero: python indexar.py").
    app.state.asistente = Asistente()
    yield


app = FastAPI(
    title="Brasas del Plata · Asistente",
    description="API del asistente de IA que recomienda platos de un restaurante "
    "respetando alergias, dieta y presupuesto.",
    version="0.1.0",
    lifespan=lifespan,
)


def obtener_asistente(request: Request) -> Asistente:
    return request.app.state.asistente


# ---------------------------------------------------------------------------
# Esquemas de respuesta (aparecen documentados en /docs)
# ---------------------------------------------------------------------------
class Plato(BaseModel):
    id: str
    nombre: str
    categoria: str
    descripcion: str
    ingredientes: list[str]
    precio: float
    alergenos: list[str]
    alergenos_texto: list[str] = []  # los mismos alérgenos, con tildes, para mostrarlos
    vegetariano: bool
    vegano: bool
    sin_gluten: bool
    picante: int
    tiempo_preparacion_min: int
    porcion: str
    personas: int
    ideal_para: list[str]


class RespuestaCarta(BaseModel):
    restricciones: str
    total: int
    platos: list[Plato]


class RespuestaHorario(BaseModel):
    horario: str


class RespuestaSalud(BaseModel):
    estado: str
    restaurante: str
    platos: int
    proveedor_llm: str


def a_plato(datos: dict) -> Plato:
    """Convierte un plato de la carta en el esquema de la API."""
    etiquetas = [ETIQUETAS_ALERGENOS[a] for a in datos["alergenos"]]
    return Plato(**datos, alergenos_texto=etiquetas)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def inicio():
    return RedirectResponse(url="/docs")


@app.get("/salud", response_model=RespuestaSalud, summary="Comprobar que la API funciona")
def salud(asistente: Asistente = Depends(obtener_asistente)):
    return RespuestaSalud(
        estado="ok",
        restaurante=asistente.carta["restaurante"]["nombre"],
        platos=len(asistente.carta["platos"]),
        proveedor_llm=PROVEEDOR_LLM,
    )


@app.get("/horario", response_model=RespuestaHorario, summary="Horario del restaurante")
def horario(asistente: Asistente = Depends(obtener_asistente)):
    return RespuestaHorario(horario=asistente.carta["restaurante"]["horario"])


@app.get("/carta", response_model=RespuestaCarta, summary="Carta filtrada por restricciones")
def carta(
    alergenos: list[str] | None = Query(
        None, description="Alérgenos a evitar. Se puede repetir o separar por comas: gluten,lacteos"
    ),
    dieta: str | None = Query(None, description="'vegetariano' o 'vegano'"),
    precio_max: float | None = Query(None, gt=0, description="Precio máximo por plato en €"),
    asistente: Asistente = Depends(obtener_asistente),
):
    # Acepta ?alergenos=gluten&alergenos=huevos y también ?alergenos=gluten,huevos
    lista = [a for item in (alergenos or []) for a in item.split(",")]
    try:
        perfil = crear_perfil(lista, dieta or "", precio_max)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))

    platos = asistente.carta_compatible(perfil)
    return RespuestaCarta(
        restricciones=resumen_perfil(perfil),
        total=len(platos),
        platos=[a_plato(p) for p in platos],
    )
