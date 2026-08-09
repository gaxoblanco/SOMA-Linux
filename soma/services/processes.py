"""
soma/services/processes.py — Helpers chicos y compartidos para trabajar
con pidfiles. Separado en su propio módulo porque lo usan tanto
RecursoCreciente (instancia_viva/lanzar) como el supervisor (chequeo
de su propio pidfile, para no duplicarse si Streamlit reinicia).
"""

import os
import psutil


def leer_pid(pidfile: str) -> int | None:
    """El PID guardado en el archivo, o None si no existe o está corrupto."""
    if not os.path.isfile(pidfile):
        return None
    try:
        with open(pidfile, "r") as f:
            return int(f.read().strip())
    except (ValueError, OSError):
        return None


def pid_vivo(pid: int | None) -> bool:
    """True si ese PID corresponde a un proceso vivo ahora mismo."""
    if pid is None:
        return False
    return psutil.pid_exists(pid)


def escribir_pidfile(pidfile: str, pid: int) -> None:
    os.makedirs(os.path.dirname(pidfile), exist_ok=True)
    with open(pidfile, "w") as f:
        f.write(str(pid))


def borrar_pidfile(pidfile: str) -> None:
    try:
        os.remove(pidfile)
    except FileNotFoundError:
        pass
