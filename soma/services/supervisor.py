"""
soma/services/supervisor.py — Relanza RamHog/DiscoHog cuando no hay
instancia viva. Ver DESIGN.md, "El supervisor — quién relanza, y
cuándo".

Intervalo FIJO, sin random — el random ya vive en la velocidad de
crecimiento de cada recurso (ver growing_resource.py); agregar una
segunda fuente acá volvería todo más difícil de leer sin ganar nada.

Ejecutar standalone:
    python3 -m soma.services.supervisor

O, más común, lanzado desde app.py vía ensure_supervisor_running().
"""

import os
import sys
import time
import logging
import subprocess

from soma.services import config, processes
from soma.services.ram_hog import RamHog
from soma.services.disco_hog import DiscoHog

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Cualquier subclase de RecursoCreciente que el supervisor deba
# vigilar — agregar acá cuando exista un tercer recurso, sin tocar
# el loop de abajo.
RECURSOS_VIGILADOS = [RamHog, DiscoHog]


def _recolectar_zombies() -> None:
    """
    El supervisor lanza hijos con subprocess.Popen() y nunca los
    espera explícitamente — cuando un hijo termina (killeado, o llega
    a su techo solo), queda zombie hasta que alguien lo recoja. Como
    el supervisor corre indefinidamente, sin esto se acumularían.
    waitpid(-1, WNOHANG) recoge cualquier hijo ya terminado, sin
    bloquear si no hay ninguno.
    """
    try:
        while True:
            pid, _ = os.waitpid(-1, os.WNOHANG)
            if pid == 0:
                break  # no hay más hijos terminados por recoger
    except ChildProcessError:
        pass  # no hay hijos en absoluto — nada que recoger


def _ciclo() -> None:
    _recolectar_zombies()
    for recurso_cls in RECURSOS_VIGILADOS:
        if not recurso_cls.instancia_viva():
            recurso_cls.lanzar()


def correr_supervisor() -> None:
    """Loop principal — bloqueante, para correr como proceso standalone."""
    logger.info(
        f"👁️  Supervisor iniciado — vigilando {[c.__name__ for c in RECURSOS_VIGILADOS]}, "
        f"cada {config.SUPERVISOR_INTERVALO_S}s"
    )
    while True:
        _ciclo()
        time.sleep(config.SUPERVISOR_INTERVALO_S)


# ==================== LANZADOR PARA app.py ====================

def ensure_supervisor_running() -> None:
    """
    Lanza el supervisor como proceso aparte, con guarda de PID contra
    doble lanzamiento — Streamlit re-ejecuta el script en cada rerun,
    así que sin esta guarda tendríamos un supervisor nuevo por cada
    interacción del usuario.

    Pensado para llamarse desde app.py al arrancar, sin argumentos:

        from soma.services.supervisor import ensure_supervisor_running
        ensure_supervisor_running()
    """
    if processes.pid_vivo(processes.leer_pid(config.SUPERVISOR_PIDFILE)):
        return  # ya hay uno corriendo, no relanzar

    raiz_repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.makedirs(config.SERVICES_DATA_DIR, exist_ok=True)
    log_path = os.path.join(config.SERVICES_DATA_DIR, "supervisor_lanzamiento.log")

    with open(log_path, "a") as log_f:
        proc = subprocess.Popen(
            [sys.executable, "-m", "soma.services.supervisor"],
            cwd=raiz_repo,
            stdout=log_f,
            stderr=log_f,
        )
    processes.escribir_pidfile(config.SUPERVISOR_PIDFILE, proc.pid)
    logger.info(f"👁️  Supervisor lanzado (PID {proc.pid})")


if __name__ == "__main__":
    # Cuando corre standalone (no vía ensure_supervisor_running), este
    # PID es el propio proceso — se escribe acá para que
    # instancia_viva() funcione igual en los dos modos de arranque.
    processes.escribir_pidfile(config.SUPERVISOR_PIDFILE, os.getpid())
    try:
        correr_supervisor()
    finally:
        processes.borrar_pidfile(config.SUPERVISOR_PIDFILE)