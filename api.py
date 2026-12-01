"""
api.py
API HTTP del asistente.
  Paso 2: /salud, /horario, /carta (solo lectura).
  Paso 3: sesiones y /chat.

Flujo de un cliente (por ejemplo, la web):
  1. POST /sesiones                      -> crea una conversación, con restricciones opcionales
  2. POST /chat {sesion_id, mensaje}     -> el asistente responde
  3. PUT  /sesiones/{id}/restricciones   -> cambia las restricciones (y reinicia el historial)

La API no contiene lógica propia: valida datos, llama a servicio.py y devuelve
la respuesta. Así la consola y la API siempre se comportan igual.

Uso:   uvicorn api:app --reload
Docs:  http://127.0.0.1:8000/docs
"""
import logging
import math
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from config import (
    CONFIAR_EN_PROXY,
    CORS_ORIGINS,
    ETIQUETAS_ALERGENOS,
    LIMITE_CHAT_POR_MIN,
    LIMITE_SESIONES_POR_HORA,
    MENSAJES_POR_SESION,
    PROVEEDOR_LLM,
    SESION_TTL_MIN,
    SESIONES_MAX,
)
from limites import CupoAgotado, LimitePorVentana
from servicio import Asistente, crear_perfil, resumen_perfil
from sesiones import GestorSesiones, SesionesLlenas

logger = logging.getLogger("api")

AVISO_ALERGENOS = "Confirma siempre los alérgenos con el personal del restaurante."


# ---------------------------------------------------------------------------
# Arranque: el Asistente y el gestor de sesiones se crean UNA vez
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Si falta la base vectorial, el servidor no arranca y muestra el motivo
    # ("Ejecuta primero: python indexar.py").
    app.state.asistente = Asistente()
    app.state.gestor = GestorSesiones(ttl_segundos=SESION_TTL_MIN * 60, maximo=SESIONES_MAX)
    app.state.limite_chat = LimitePorVentana(LIMITE_CHAT_POR_MIN, 60)
    app.state.limite_sesiones = LimitePorVentana(LIMITE_SESIONES_POR_HORA, 3600)
    yield


app = FastAPI(
    title="Brasas del Plata · Asistente",
    description="API del asistente de IA que recomienda platos de un restaurante "
    "respetando alergias, dieta y presupuesto.",
    version="0.2.0",
    lifespan=lifespan,
)


# CORS: el navegador solo deja que una web llame a esta API si el origen de la web
# está autorizado. Se listan los orígenes concretos (nunca "*") y no se usan cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


def obtener_asistente(request: Request) -> Asistente:
    return request.app.state.asistente


def ip_del_cliente(request: Request) -> str:
    """IP con la que se cuentan los límites. Detrás de un proxy de confianza, la IP real
    viene en X-Forwarded-For: se usa la ÚLTIMA entrada, que es la que añadió el proxy
    (las anteriores las escribe el cliente y se pueden falsificar)."""
    if CONFIAR_EN_PROXY:
        reenviada = request.headers.get("x-forwarded-for", "")
        if reenviada.strip():
            return reenviada.split(",")[-1].strip()
    return request.client.host if request.client else "desconocida"


def limitar(limite: LimitePorVentana, request: Request, mensaje: str) -> None:
    """Responde 429 (con Retry-After) si esta IP ha superado el límite."""
    espera = limite.comprobar(ip_del_cliente(request))
    if espera:
        raise HTTPException(status_code=429, detail=mensaje,
                            headers={"Retry-After": str(math.ceil(espera))})


def obtener_gestor(request: Request) -> GestorSesiones:
    return request.app.state.gestor


# ---------------------------------------------------------------------------
# Esquemas (aparecen documentados en /docs)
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


class Restricciones(BaseModel):
    alergenos: list[str] = Field(
        default_factory=list, description="Alérgenos a evitar, por ejemplo ['gluten', 'lacteos']"
    )
    dieta: str | None = Field("", description="'vegetariano', 'vegano' o vacío")
    precio_max: float | None = Field(None, gt=0, description="Precio máximo por plato en €")


class RespuestaSesion(BaseModel):
    sesion_id: str
    restricciones: str


class PeticionChat(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sesion_id: str
    mensaje: str = Field(min_length=1, max_length=500)


class RespuestaChat(BaseModel):
    tipo: str = Field(
        description="recomendacion | detalle_plato | listado_categoria | aclaracion | "
        "horario | categoria_excluida | fuera_de_tema"
    )
    texto: str
    platos: list[Plato] = Field(
        description="Platos a los que se refiere el texto, en orden de aparición "
        "(para mostrarlos como tarjetas)"
    )
    categorias_excluidas: list[str]
    aviso_alergenos: bool
    aviso: str | None = None
    restricciones: str


def a_plato(datos: dict) -> Plato:
    """Convierte un plato de la carta en el esquema de la API."""
    etiquetas = [ETIQUETAS_ALERGENOS[a] for a in datos["alergenos"]]
    return Plato(**datos, alergenos_texto=etiquetas)


def perfil_o_422(alergenos: list[str], dieta: str | None, precio_max: float | None) -> dict:
    """Valida las restricciones. Acepta ['gluten', 'huevos'] y también ['gluten,huevos']."""
    lista = [a for item in alergenos for a in item.split(",")]
    try:
        return crear_perfil(lista, dieta or "", precio_max)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


def sesion_o_404(gestor: GestorSesiones, sesion_id: str):
    entrada = gestor.obtener(sesion_id)
    if entrada is None:
        # IMPORTANTE: nunca se crea una sesión nueva en silencio. Si caducó, el cliente
        # debe volver a indicar sus restricciones: una sesión nueva sin ellas
        # podría ofrecerle platos con sus alérgenos.
        raise HTTPException(
            status_code=404,
            detail="Sesión no encontrada o caducada. Crea una nueva con POST /sesiones "
            "y vuelve a indicar tus restricciones.",
        )
    return entrada


# ---------------------------------------------------------------------------
# Endpoints de lectura (paso 2)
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
    perfil = perfil_o_422(alergenos or [], dieta, precio_max)
    platos = asistente.carta_compatible(perfil)
    return RespuestaCarta(
        restricciones=resumen_perfil(perfil),
        total=len(platos),
        platos=[a_plato(p) for p in platos],
    )


# ---------------------------------------------------------------------------
# Sesiones y chat (paso 3)
# ---------------------------------------------------------------------------
@app.post("/sesiones", response_model=RespuestaSesion, status_code=201,
          summary="Crear una conversación")
def crear_sesion(
    request: Request,
    restricciones: Restricciones | None = None,
    gestor: GestorSesiones = Depends(obtener_gestor),
):
    limitar(request.app.state.limite_sesiones, request,
            "Has iniciado demasiadas conversaciones seguidas. Espera un poco e inténtalo de nuevo.")
    r = restricciones or Restricciones()
    perfil = perfil_o_422(r.alergenos, r.dieta, r.precio_max)
    try:
        sesion_id, _ = gestor.crear(perfil)
    except SesionesLlenas:
        raise HTTPException(status_code=503, detail="Hay demasiadas conversaciones activas. "
                            "Inténtalo de nuevo en unos minutos.")
    return RespuestaSesion(sesion_id=sesion_id, restricciones=resumen_perfil(perfil))


@app.put("/sesiones/{sesion_id}/restricciones", response_model=RespuestaSesion,
         summary="Cambiar las restricciones de una conversación (reinicia el historial)")
def cambiar_restricciones(
    sesion_id: str,
    restricciones: Restricciones,
    gestor: GestorSesiones = Depends(obtener_gestor),
):
    entrada = sesion_o_404(gestor, sesion_id)
    perfil = perfil_o_422(restricciones.alergenos, restricciones.dieta, restricciones.precio_max)
    with entrada.bloqueo:
        entrada.sesion.cambiar_perfil(perfil)  # también vacía el historial
    return RespuestaSesion(sesion_id=sesion_id, restricciones=resumen_perfil(perfil))


@app.post("/chat", response_model=RespuestaChat, summary="Enviar un mensaje al asistente")
def chat(
    request: Request,
    peticion: PeticionChat,
    asistente: Asistente = Depends(obtener_asistente),
    gestor: GestorSesiones = Depends(obtener_gestor),
):
    # Primero el límite por IP: así también se frenan las peticiones con sesiones inventadas.
    limitar(request.app.state.limite_chat, request,
            "Estás enviando mensajes demasiado rápido. Espera unos segundos e inténtalo de nuevo.")
    entrada = sesion_o_404(gestor, peticion.sesion_id)
    try:
        with entrada.bloqueo:  # un mensaje a la vez por sesión
            if 0 < MENSAJES_POR_SESION <= entrada.mensajes:
                raise HTTPException(
                    status_code=429,
                    detail="Esta conversación ha llegado al máximo de mensajes. "
                           "Cambia tus restricciones o recarga la página para empezar otra.",
                )
            respuesta = asistente.responder(entrada.sesion, peticion.mensaje)
            entrada.mensajes += 1
    except HTTPException:
        raise
    except CupoAgotado:
        logger.warning("Cupo diario del modelo agotado")
        raise HTTPException(
            status_code=503,
            detail="El asistente ha llegado a su límite de uso de hoy. "
                   "Puedes seguir consultando la carta; vuelve a probarlo mañana.",
        )
    except Exception:
        # El detalle va al log del servidor; al cliente no se le muestran errores internos.
        logger.exception("Error al generar la respuesta")
        raise HTTPException(
            status_code=503,
            detail="El asistente no está disponible ahora mismo. Inténtalo de nuevo en unos segundos.",
        )
    return RespuestaChat(
        tipo=respuesta.tipo,
        texto=respuesta.texto,
        platos=[a_plato(p) for p in respuesta.platos],
        categorias_excluidas=respuesta.categorias_excluidas,
        aviso_alergenos=respuesta.aviso_alergenos,
        aviso=AVISO_ALERGENOS if respuesta.aviso_alergenos else None,
        restricciones=resumen_perfil(entrada.sesion.perfil),
    )
