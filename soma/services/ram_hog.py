"""
soma/services/ram_hog.py — Recurso RAM real. Ver DESIGN.md.

No escucha ningún archivo de control ni señal de conveniencia — la
ÚNICA forma de que esta memoria se libere es que el proceso muera
(kill/pkill manda SIGTERM, que atrapamos para loguear el incidente
ANTES de morir — sin eso, "resuelto_a_tiempo" nunca quedaría
registrado, porque el proceso no llega a ejecutar nada después de
que lo matan).

Ejecutar standalone:
    python3 -m soma.services.ram_hog
"""

import os
import sys
import signal
import logging

import psutil

from soma.services import config, processes
from soma.services.growing_resource import RecursoCreciente

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class RamHog(RecursoCreciente):
    TECHO_DURO_MB = config.RAM_HOG_TECHO_MB
    PIDFILE = config.RAM_HOG_PIDFILE
    MODULO = "soma.services.ram_hog"

    def __init__(self):
        self._buffer = bytearray()
        super().__init__()

    def disponible(self) -> float:
        return psutil.virtual_memory().available / (1024 * 1024)

    def crecer(self, paso_mb: float) -> None:
        # extend con bytes reales (no bytearray(n) sin inicializar) —
        # tiene que ser reserva FÍSICA, no solo direccionada, para que
        # `free -h`/`ps aux` la vean de verdad.
        self._buffer.extend(os.urandom(max(1, int(paso_mb * 1024 * 1024))))

    def medir_actual(self) -> float:
        return len(self._buffer) / (1024 * 1024)


def main() -> None:
    processes.escribir_pidfile(config.RAM_HOG_PIDFILE, os.getpid())
    hog = RamHog()

    def _on_sigterm(signum, frame):
        # Esto es lo que kill/pkill dispara — acá es donde se loguea
        # el incidente como resuelto_a_tiempo=True (si no llegó al
        # límite todavía) ANTES de que el proceso termine de verdad.
        logger.info("🛑 SIGTERM recibido — alguien mató el proceso a tiempo.")
        hog.detener()
        hog._finalizar(resuelto_a_tiempo=True)
        processes.borrar_pidfile(config.RAM_HOG_PIDFILE)
        sys.exit(0)

    signal.signal(signal.SIGTERM, _on_sigterm)
    signal.signal(signal.SIGINT, _on_sigterm)  # Ctrl+C en modo manual también cuenta

    try:
        hog.correr()  # bloquea hasta llegar al límite (nadie intervino)
    finally:
        processes.borrar_pidfile(config.RAM_HOG_PIDFILE)


if __name__ == "__main__":
    main()