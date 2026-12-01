"""
limites.py
Protecciones contra el abuso, todas en memoria (como las sesiones):

  - LimitePorVentana: máximo de peticiones por clave (la IP del cliente) en un periodo.
  - CupoDiario:       máximo de llamadas al modelo en todo el día, entre todos los clientes.
                      Protege la cuota gratuita de Gemini (~20 al día) y evita sorpresas
                      de coste con cualquier proveedor de pago.

Un máximo de 0 (o negativo) desactiva el límite: es lo que se usa en local.
Si hubiera varios procesos del servidor, cada uno llevaría su propia cuenta; para eso
haría falta Redis (ver «Limitaciones» del README).
"""
import datetime
import threading
import time
from collections import deque


class CupoAgotado(Exception):
    """Se llegó al máximo de llamadas al modelo de hoy."""


class LimitePorVentana:
    """Ventana deslizante: como mucho `maximo` peticiones por clave en los últimos `segundos`."""

    def __init__(self, maximo: int, segundos: float, reloj=time.monotonic, max_claves: int = 10_000):
        self._maximo = maximo
        self._segundos = segundos
        self._reloj = reloj  # se sustituye en los tests para simular el paso del tiempo
        self._max_claves = max_claves
        self._registro: dict[str, deque] = {}
        self._bloqueo = threading.Lock()

    def comprobar(self, clave: str) -> float:
        """Registra la petición y devuelve 0 si puede pasar; si no, los segundos que faltan
        para que se libere un hueco (la petición rechazada NO se registra)."""
        if self._maximo <= 0:
            return 0.0
        with self._bloqueo:
            ahora = self._reloj()
            marcas = self._registro.setdefault(clave, deque())
            while marcas and ahora - marcas[0] >= self._segundos:
                marcas.popleft()
            if len(marcas) >= self._maximo:
                return max(self._segundos - (ahora - marcas[0]), 0.001)
            marcas.append(ahora)
            self._limpiar(ahora)
            return 0.0

    def _limpiar(self, ahora: float) -> None:
        """Acota la memoria: olvida las claves sin actividad reciente y, si aun así hay
        demasiadas, las más antiguas. Se llama con el bloqueo ya tomado."""
        if len(self._registro) <= self._max_claves:
            return
        for clave in [c for c, m in self._registro.items() if not m or ahora - m[-1] >= self._segundos]:
            del self._registro[clave]
        sobran = len(self._registro) - self._max_claves
        if sobran > 0:
            for clave in sorted(self._registro, key=lambda c: self._registro[c][-1])[:sobran]:
                del self._registro[clave]


class CupoDiario:
    """Cuenta las llamadas al modelo de hoy; al día siguiente vuelve a empezar de cero."""

    def __init__(self, maximo: int, hoy=datetime.date.today):
        self._maximo = maximo
        self._hoy = hoy  # se sustituye en los tests para simular el cambio de día
        self._dia = None
        self._usadas = 0
        self._bloqueo = threading.Lock()

    def consumir(self) -> None:
        """Gasta una llamada. Lanza CupoAgotado si ya no quedan hoy."""
        if self._maximo <= 0:
            return
        with self._bloqueo:
            dia = self._hoy()
            if dia != self._dia:
                self._dia, self._usadas = dia, 0
            if self._usadas >= self._maximo:
                raise CupoAgotado()
            self._usadas += 1
