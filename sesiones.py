"""
sesiones.py
Gestor de sesiones EN MEMORIA: una por usuario, con sus restricciones y su historial.

- Caducan tras un rato sin actividad y hay un máximo, para no llenar la memoria.
- Cada sesión tiene su propio bloqueo: dos mensajes simultáneos de la misma
  sesión no se mezclan en el historial.
- Limitación conocida: al vivir en memoria, las sesiones se pierden al reiniciar
  el servidor y no se comparten entre varios procesos. Para producción se
  guardarían en Redis o en una base de datos.
"""
import threading
import time
import uuid
from dataclasses import dataclass, field

from servicio import Sesion


class SesionesLlenas(Exception):
    """Se alcanzó el máximo de sesiones activas."""


@dataclass
class EntradaSesion:
    sesion: Sesion
    bloqueo: threading.Lock = field(default_factory=threading.Lock)
    ultimo_uso: float = 0.0
    mensajes: int = 0  # mensajes ya respondidos en esta conversación


class GestorSesiones:
    def __init__(self, ttl_segundos: float, maximo: int, reloj=time.monotonic) -> None:
        self._ttl = ttl_segundos
        self._maximo = maximo
        self._reloj = reloj  # se puede sustituir en los tests para simular el paso del tiempo
        self._sesiones: dict[str, EntradaSesion] = {}
        self._bloqueo = threading.Lock()

    def crear(self, perfil: dict) -> tuple[str, EntradaSesion]:
        with self._bloqueo:
            self._purgar()
            if len(self._sesiones) >= self._maximo:
                raise SesionesLlenas()
            sesion_id = uuid.uuid4().hex
            entrada = EntradaSesion(Sesion(perfil=perfil), ultimo_uso=self._reloj())
            self._sesiones[sesion_id] = entrada
            return sesion_id, entrada

    def obtener(self, sesion_id: str) -> EntradaSesion | None:
        """Devuelve la sesión (y renueva su caducidad), o None si no existe o caducó."""
        with self._bloqueo:
            self._purgar()
            entrada = self._sesiones.get(sesion_id)
            if entrada is not None:
                entrada.ultimo_uso = self._reloj()
            return entrada

    def _purgar(self) -> None:
        """Elimina las sesiones caducadas. Se llama con el bloqueo ya tomado."""
        ahora = self._reloj()
        caducadas = [i for i, e in self._sesiones.items() if ahora - e.ultimo_uso > self._ttl]
        for sesion_id in caducadas:
            del self._sesiones[sesion_id]

    def __len__(self) -> int:
        with self._bloqueo:
            return len(self._sesiones)
