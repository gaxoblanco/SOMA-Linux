"""
soma/undo.py — Revertir última acción.

Limitación actual: solo puede deshacer archivos CREADOS (los borra).
No puede restaurar archivos borrados ni revertir modificaciones.
"""

import os
import logging

logger = logging.getLogger(__name__)


def undo_last(historial: list, backups: dict) -> str:
    """
    Revierte el último comando del historial.

    Args:
        historial: lista de entries del historial (se modifica in-place)
        backups: dict de backups indexados por posición

    Returns:
        Mensaje con el resultado del undo.
    """
    if not historial:
        return "❌ No hay comandos para deshacer"

    last_idx = len(historial)
    if last_idx not in backups:
        return "❌ No hay información para deshacer este comando"

    last_cmd = historial[-1]

    # Restaurar archivos eliminados (limitado: no tiene copia del contenido)
    for file in last_cmd.get("files_deleted", []):
        if not os.path.exists(file):
            logger.warning(f"⚠️  No se puede restaurar {file} (sin backup del contenido)")

    # Eliminar archivos creados
    for file in last_cmd.get("files_created", []):
        try:
            if os.path.isfile(file):
                os.remove(file)
                logger.info(f"  Eliminado: {file}")
        except Exception:
            pass

    historial.pop()
    return "✅ Comando revertido (se eliminaron archivos creados)"
