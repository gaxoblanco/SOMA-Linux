"""
soma/undo.py — Revertir última acción, usando content.py como fuente de verdad.

MIGRADO: antes este módulo copiaba TODO el workspace a
.soma_backups/{N}/ antes de cada comando (save_backup), sin importar
si el comando iba a tocar 1 archivo o ninguno — un backup preventivo
caro y, si nunca se llamaba a undo, un directorio que crecía sin
límite (leak nunca cerrado).

Ahora no hace falta backup preventivo: content.py (soma/memory/)
graba cada versión de cada archivo en el momento en que ocurre (Capa
1, vía agent.py), así que la versión anterior a cualquier comando ya
está guardada para cuando llega el momento de deshacer — undo solo
consulta la cadena, no gestiona copias propias.

Ver soma/memory/DESIGN.md, sección "Almacén de contenido".
"""

import os
import shutil
import logging

from soma.memory import content as memory_content

logger = logging.getLogger(__name__)


def undo_last(historial: list) -> str:
    """
    Revierte el último comando: restaura archivos borrados/modificados
    a su versión anterior (vía content.py) y borra archivos/carpetas
    creados en ese comando.

    Args:
        historial: lista de entries del historial (se modifica in-place)

    Returns:
        Mensaje con el resultado del undo.
    """
    if not historial:
        return "❌ No hay comandos para deshacer"

    last_cmd = historial[-1]
    cmd_timestamp = last_cmd.get("timestamp")

    restored = []
    removed = []
    sin_version_previa = []

    # 1. Restaurar archivos borrados o modificados — se REVIERTE
    #    (pop_last) el evento exacto que este comando generó en la
    #    cadena de content.py, no se agrega uno nuevo encima. Agregar
    #    en vez de revertir rompería un segundo undo encadenado: la
    #    cadena quedaría con un evento de más y "la versión anterior"
    #    dejaría de apuntar a donde corresponde.
    touched = last_cmd.get("files_deleted", []) + last_cmd.get("files_modified", [])
    for path in touched:
        popped = memory_content.pop_last(path, expected_timestamp=cmd_timestamp)

        if popped is None:
            # O nunca se trackeó contenido (probable carpeta — content.py
            # no trackea directorios), o este comando no generó un
            # evento nuevo para este path (ej. no-op filtrado, ver
            # content.record_event). Si no existe en disco, se intenta
            # recrear como carpeta vacía por las dudas.
            if not os.path.exists(path):
                try:
                    os.makedirs(path, exist_ok=True)
                    restored.append(f"{os.path.basename(path)}/")
                except Exception as e:
                    logger.warning(f"  No se pudo recrear carpeta {path}: {e}")
                    sin_version_previa.append(os.path.basename(path))
            continue

        current_hash = memory_content.get_current_hash(path)

        if current_hash is None:
            # Después de revertir el evento de este comando, el path
            # no tiene contenido vivo — no debería existir en disco
            # tampoco (ej. se deshace la primera modificación de un
            # archivo que antes de eso no existía).
            if os.path.isfile(path):
                try:
                    os.remove(path)
                except Exception as e:
                    logger.warning(f"  No se pudo limpiar {path}: {e}")
            continue

        blob = memory_content.load_blob(current_hash)
        if blob is None:
            # El blob ya fue recolectado (Capa 3 — GC, ventana de
            # gracia vencida). No se puede recuperar el contenido.
            sin_version_previa.append(os.path.basename(path))
            continue

        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(blob)
            restored.append(os.path.basename(path))
            logger.info(f"  ↩️ Restaurado desde content.py: {path}")
        except Exception as e:
            logger.warning(f"  No se pudo restaurar {path}: {e}")
            sin_version_previa.append(os.path.basename(path))

    # 2. Deshacer archivos/carpetas creados en este comando — también
    #    se revierte (pop_last) el evento "created" de content.py,
    #    para que la cadena quede exactamente como si el comando
    #    deshecho nunca hubiera pasado.
    for path in last_cmd.get("files_created", []):
        memory_content.pop_last(path, expected_timestamp=cmd_timestamp)
        try:
            if os.path.isfile(path):
                os.remove(path)
                removed.append(os.path.basename(path))
                logger.info(f"  🗑️ Eliminado (creado): {path}")
            elif os.path.isdir(path):
                shutil.rmtree(path)
                # Los directorios no se trackean en content.py, nada
                # más que cerrar ahí.
                removed.append(os.path.basename(path))
                logger.info(f"  🗑️ Eliminado carpeta (creada): {path}")
        except Exception as e:
            logger.warning(f"  No se pudo eliminar {path}: {e}")

    historial.pop()

    parts = []
    if restored:
        parts.append(f"restaurados: {', '.join(restored)}")
    if removed:
        parts.append(f"eliminados: {', '.join(removed)}")
    if sin_version_previa:
        parts.append(f"sin versión previa disponible: {', '.join(sin_version_previa)}")

    if parts:
        return f"✅ Deshecho — {'; '.join(parts)}"
    return "✅ Comando revertido"