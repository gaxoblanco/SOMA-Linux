"""
soma/services/disco_hog.py — Recurso Disco real. Ver DESIGN.md.

A diferencia de RamHog, acá la intervención correcta NO es matar el
proceso — es borrar/rotar los archivos de basura que escribe. El
proceso de fondo sigue vivo aunque alguien limpie la carpeta (mismo
patrón real: un logger descontrolado no se "mata" para liberar disco,
se le rota o se le trunca el log). Por eso mide su propio tamaño en
cada vuelta del loop (heredado, sin necesidad de atrapar señal) en vez
de depender de un SIGTERM.

Ejecutar standalone:
    python3 -m soma.services.disco_hog
"""

import os
import sys
import time
import glob
import logging

from soma.services import config, processes
from soma.services.growing_resource import RecursoCreciente

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

_PREFIJO_BASURA = "basura_"


class DiscoHog(RecursoCreciente):
    TECHO_DURO_MB = config.DISK_HOG_TECHO_MB
    PIDFILE = config.DISK_HOG_PIDFILE
    MODULO = "soma.services.disco_hog"

    def __init__(self):
        os.makedirs(config.DISK_HOG_CARPETA, exist_ok=True)
        self._max_alcanzado_mb = 0.0  # ver correr(): distingue "recién
        # empieza" (naturalmente bajo) de "creció de verdad y alguien
        # lo limpió" — bug real encontrado al testear: sin esto, el
        # primer paso de crecimiento ya calificaba como "limpiado"
        super().__init__()

    def disponible(self) -> float:
        stat = os.statvfs(config.DISK_HOG_CARPETA)
        return (stat.f_bavail * stat.f_frsize) / (1024 * 1024)

    def crecer(self, paso_mb: float) -> None:
        nombre = f"{_PREFIJO_BASURA}{time.time():.6f}.log"
        path = os.path.join(config.DISK_HOG_CARPETA, nombre)
        with open(path, "wb") as f:
            f.write(os.urandom(max(1, int(paso_mb * 1024 * 1024))))

    def medir_actual(self) -> float:
        """
        Tamaño real de los archivos de basura EN ESTE MOMENTO — si
        alguien los borró/rotó por fuera, esto baja solo, sin que el
        proceso tenga que enterarse por una señal.
        """
        total = 0
        for path in glob.glob(os.path.join(config.DISK_HOG_CARPETA, f"{_PREFIJO_BASURA}*")):
            try:
                total += os.path.getsize(path)
            except FileNotFoundError:
                pass  # se borró justo entre el glob y el getsize — no pasa nada
        return total / (1024 * 1024)

    def correr(self) -> None:
        """
        Override del loop de la base — acá hace falta revisar en cada
        vuelta si el tamaño YA bajó (alguien limpió la carpeta) antes
        de seguir escribiendo más basura encima. RamHog no necesita
        este override porque su intervención (kill) llega por señal,
        no por polling del propio recurso.
        """
        while not self._detenido.is_set():
            actual = self.medir_actual()
            self._max_alcanzado_mb = max(self._max_alcanzado_mb, actual)

            if actual >= self.limite_mb:
                logger.warning(
                    f"⏰ DiscoHog llegó al límite ({actual:.1f}MB >= "
                    f"{self.limite_mb:.1f}MB) sin intervención."
                )
                self._finalizar(resuelto_a_tiempo=False)
                return

            # "Alguien limpió" requiere DOS condiciones, no una: que ya
            # había crecido a un nivel significativo (≥30% del límite
            # — evita el falso positivo del primer paso, que siempre
            # está por debajo del 10%) Y que ahora bajó bastante
            # (<10% del límite). Umbral con margen (no 0 exacto), mismo
            # criterio que un sysadmin real: "ya liberaste suficiente".
            crecio_de_verdad = self._max_alcanzado_mb >= self.limite_mb * 0.3
            bajo_lo_suficiente = actual < self.limite_mb * 0.1
            if crecio_de_verdad and bajo_lo_suficiente:
                logger.info(f"🧹 DiscoHog: carpeta limpiada a tiempo ({actual:.1f}MB).")
                self._finalizar(resuelto_a_tiempo=True)
                return

            self.crecer(self.velocidad_mb_s * config.PASO_INTERVALO_S)
            time.sleep(config.PASO_INTERVALO_S)

        self._finalizar(resuelto_a_tiempo=True)


def main() -> None:
    processes.escribir_pidfile(config.DISK_HOG_PIDFILE, os.getpid())
    hog = DiscoHog()
    try:
        hog.correr()
    finally:
        processes.borrar_pidfile(config.DISK_HOG_PIDFILE)


if __name__ == "__main__":
    main()