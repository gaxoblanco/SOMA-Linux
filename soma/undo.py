"""
soma/undo.py — Revertir última acción (con backup real de contenido).

FIX: antes solo podía deshacer creaciones (borraba los archivos creados).
Ahora guarda una copia del contenido de los archivos ANTES de ejecutar,
así puede restaurar archivos borrados o modificados.
"""

import os
import shutil
import logging
from typing import Dict

from soma import config

logger = logging.getLogger(__name__)

BACKUP_DIR = os.path.join(config.WORKSPACE, ".soma_backups")


def save_backup(backup_id: int, before_state: Dict):
    """
    Guarda una copia real de los archivos del workspace ANTES de
    ejecutar un comando. Se llama desde agent.execute_command().

    Args:
        backup_id: número secuencial del comando (len(historial))
        before_state: dict de get_filesystem_state() con las rutas
    """
    backup_path = os.path.join(BACKUP_DIR, str(backup_id))
    os.makedirs(backup_path, exist_ok=True)

    count = 0
    for path, info in before_state.items():
        if info.get("type") != "file":
            continue
        if not os.path.isfile(path):
            continue
        try:
            # Guardar con la misma estructura de subdirectorios
            rel = os.path.relpath(path, config.WORKSPACE)
            dest = os.path.join(backup_path, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(path, dest)
            count += 1
        except Exception as e:
            logger.warning(f"No se pudo respaldar {path}: {e}")

    logger.info(f"💾 Backup #{backup_id}: {count} archivos respaldados")


def undo_last(historial: list, backups: dict) -> str:
    """
    Revierte el último comando: restaura archivos borrados/modificados
    y borra archivos creados.

    Args:
        historial: lista de entries del historial (se modifica in-place)
        backups: dict de backups indexados por posición

    Returns:
        Mensaje con el resultado del undo.
    """
    if not historial:
        return "❌ No hay comandos para deshacer"

    last_idx = len(historial)
    last_cmd = historial[-1]
    backup_path = os.path.join(BACKUP_DIR, str(last_idx))

    restored = []
    removed = []

    # 1. Restaurar archivos borrados (desde el backup)
    for path in last_cmd.get("files_deleted", []):
        if os.path.exists(path):
            continue  # Ya existe, no hace falta restaurar
        rel = os.path.relpath(path, config.WORKSPACE)
        backup_file = os.path.join(backup_path, rel)
        if os.path.isfile(backup_file):
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                shutil.copy2(backup_file, path)
                restored.append(os.path.basename(path))
                logger.info(f"  ↩️ Restaurado: {path}")
            except Exception as e:
                logger.warning(f"  No se pudo restaurar {path}: {e}")
        else:
            logger.warning(f"  Sin backup para {path}")

    # 2. Restaurar archivos modificados (desde el backup)
    for path in last_cmd.get("files_modified", []):
        rel = os.path.relpath(path, config.WORKSPACE)
        backup_file = os.path.join(backup_path, rel)
        if os.path.isfile(backup_file):
            try:
                shutil.copy2(backup_file, path)
                restored.append(os.path.basename(path))
                logger.info(f"  ↩️ Restaurado (modificado): {path}")
            except Exception as e:
                logger.warning(f"  No se pudo restaurar {path}: {e}")

    # 3. Borrar archivos creados
    for path in last_cmd.get("files_created", []):
        try:
            if os.path.isfile(path):
                os.remove(path)
                removed.append(os.path.basename(path))
                logger.info(f"  🗑️ Eliminado (creado): {path}")
            elif os.path.isdir(path):
                shutil.rmtree(path)
                removed.append(os.path.basename(path))
                logger.info(f"  🗑️ Eliminado carpeta (creada): {path}")
        except Exception:
            pass

    # 4. Limpiar backup usado
    if os.path.isdir(backup_path):
        shutil.rmtree(backup_path, ignore_errors=True)

    historial.pop()

    # Armar mensaje
    parts = []
    if restored:
        parts.append(f"restaurados: {', '.join(restored)}")
    if removed:
        parts.append(f"eliminados: {', '.join(removed)}")

    if parts:
        return f"✅ Deshecho — {'; '.join(parts)}"
    else:
        return "✅ Comando revertido"