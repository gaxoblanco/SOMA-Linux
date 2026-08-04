"""
soma/memory/content.py — Almacén de contenido (content-addressable).

Responsabilidad única: guardar bytes de archivos por su hash (dedup
automático), y mantener un manifiesto append-only que reconstruye la
cadena de versiones de cada path. No decide qué sobrevive a la
consolidación (eso es consolidate.py), no decide cuándo se borra un
blob huérfano (eso es sleep.py — Capa 3, tarea de garbage collection),
no detecta intención de recuperar (eso es recover.py, próximo paso).

Ver DESIGN.md, sección "Almacén de contenido (content.py)".
"""

import os
import json
import hashlib
import logging
from typing import Dict, List, Optional

from soma.memory import store

logger = logging.getLogger(__name__)


# ==================== CONFIGURACIÓN ====================

CONTENT_DIR = os.path.join(store.MEMORY_ROOT, "content")
BLOBS_DIR = os.path.join(CONTENT_DIR, "blobs")
MANIFEST_PATH = os.path.join(CONTENT_DIR, "manifest.json")
SEQ_PATH = os.path.join(CONTENT_DIR, "_seq")

# Ventana de gracia antes de que un blob borrado sea candidato a
# garbage collection (Capa 3, sleep.py). Mismo patrón que
# buffer.CONSOLIDATION_EVERY_N_*: lo que ocurra primero.
RECOVERY_GRACE_SECONDS = int(os.getenv("RECOVERY_GRACE_SECONDS", str(60 * 60 * 24)))  # 1 día
RECOVERY_GRACE_COMMANDS = int(os.getenv("RECOVERY_GRACE_COMMANDS", "100"))


def _ensure_content_dirs() -> None:
    os.makedirs(BLOBS_DIR, exist_ok=True)


def _blob_path(content_hash: str) -> str:
    # Sharding tipo git (primeros 2 caracteres como subcarpeta) para no
    # amontonar miles de archivos sueltos en un solo directorio.
    return os.path.join(BLOBS_DIR, content_hash[:2], content_hash[2:])


# ==================== BLOBS ====================

def save_blob(content: bytes) -> str:
    """
    Guarda contenido por su hash. Si ya existe un blob con ese hash
    (mismo contenido, venga de donde venga), no reescribe nada — dedup
    automático, es la propiedad central de content-addressable.

    Args:
        content: bytes del archivo

    Returns:
        El hash (sha256 hex) — es el identificador del contenido.
    """
    _ensure_content_dirs()

    content_hash = hashlib.sha256(content).hexdigest()
    path = _blob_path(content_hash)

    if not os.path.isfile(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
        logger.info(f"💾 Blob nuevo: {content_hash[:12]}… ({len(content)} bytes)")
    # Si ya existe, no se loguea "nuevo" — sería ruido, este es
    # justamente el caso de dedup funcionando.

    return content_hash


def load_blob(content_hash: str) -> Optional[bytes]:
    """Lee un blob por su hash. None si no existe (ya fue recolectado, o nunca existió)."""
    path = _blob_path(content_hash)
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        return f.read()


def blob_exists(content_hash: str) -> bool:
    return os.path.isfile(_blob_path(content_hash))


# ==================== CONTADOR GLOBAL (ventana de gracia "por trabajo") ====================

def _next_seq() -> int:
    """Incrementa y devuelve el contador global de eventos (todos los paths, toda la memoria)."""
    _ensure_content_dirs()
    current = _current_seq()
    new_value = current + 1
    with open(SEQ_PATH, "w") as f:
        f.write(str(new_value))
    return new_value


def _current_seq() -> int:
    """Lee el contador global sin incrementarlo — lo usa sleep.py (GC) para medir distancia."""
    if not os.path.isfile(SEQ_PATH):
        return 0
    with open(SEQ_PATH, "r") as f:
        return int(f.read().strip() or 0)


# ==================== MANIFIESTO (cadena de versiones por path) ====================

def _load_manifest() -> Dict[str, List[Dict]]:
    if not os.path.isfile(MANIFEST_PATH):
        return {}
    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_manifest(manifest: Dict[str, List[Dict]]) -> None:
    _ensure_content_dirs()
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def link(path: str, content_hash: str, event: str, timestamp: str) -> None:
    """
    Apendea (NUNCA sobreescribe) un evento a la historia de un path.
    Es lo que permite que get_history() reconstruya todas las
    versiones, no solo la última.

    Args:
        path: path del archivo (mismo formato que usa filesystem.py)
        content_hash: hash devuelto por save_blob(); para event="deleted"
                      es el último hash vivo (no hay blob nuevo al borrar)
        event: "created" | "modified" | "deleted"
        timestamp: ISO timestamp del evento
    """
    manifest = _load_manifest()
    manifest.setdefault(path, []).append({
        "hash": content_hash,
        "event": event,
        "timestamp": timestamp,
        "seq": _next_seq(),
    })
    _save_manifest(manifest)


def get_history(path: str) -> List[Dict]:
    """Todos los eventos conocidos de un path, en orden. Lista vacía si nunca se trackeó."""
    return _load_manifest().get(path, [])


def get_current_hash(path: str) -> Optional[str]:
    """Último hash vivo de la cadena. None si el path nunca existió o su último evento fue 'deleted'."""
    history = get_history(path)
    if not history or history[-1]["event"] == "deleted":
        return None
    return history[-1]["hash"]


def pop_last(path: str, expected_timestamp: Optional[str] = None) -> Optional[Dict]:
    """
    Quita el último evento de la cadena de un path — es la única
    operación que rompe la regla de "append-only" del resto del
    módulo, y a propósito: existe solo para que undo.py pueda revertir
    EXACTAMENTE el evento que un comando específico generó, no leer ni
    mutar la historia de otro comando por error.

    Args:
        path: path del archivo
        expected_timestamp: si se pasa, solo se quita el evento si su
            timestamp coincide — defensivo, evita popear el evento de
            OTRO comando si el que se está deshaciendo no llegó a
            generar uno (ej. filtrado por no-op, ver record_event).
            Sin esto, un undo mal alineado podría revertir el cambio
            de un comando distinto al que el usuario pidió deshacer.

    Returns:
        El evento quitado, o None si no había nada que quitar o el
        timestamp no coincidió (nada que revertir para este comando).
    """
    manifest = _load_manifest()
    history = manifest.get(path, [])

    if not history:
        return None
    if expected_timestamp is not None and history[-1]["timestamp"] != expected_timestamp:
        return None

    popped = history.pop()
    if history:
        manifest[path] = history
    else:
        del manifest[path]
    _save_manifest(manifest)

    return popped


def list_tracked_paths() -> List[str]:
    """Todos los paths con historia en el manifiesto — lo usa sleep.py (GC) para iterar."""
    return list(_load_manifest().keys())


# ==================== PUNTO DE ENTRADA PARA agent.py ====================

def record_event(path: str, content: Optional[bytes], event: str, timestamp: str) -> Optional[str]:
    """
    Combina save_blob + filtrado de no-ops + link en una sola llamada
    — es lo que agent.py va a invocar por cada archivo creado/
    modificado/borrado en un turno, sin tener que conocer el detalle
    de content-addressing.

    Args:
        path: path del archivo
        content: bytes actuales del archivo. None para event="deleted"
                 (no hay nada que leer de un archivo que ya no existe).
        event: "created" | "modified" | "deleted"
        timestamp: ISO timestamp del evento

    Returns:
        El hash linkeado, o None si no se linkeó nada (no-op detectado,
        o un "deleted" de un path que no tenía historia previa).
    """
    if event == "deleted":
        current = get_current_hash(path)
        if current is None:
            # Ya estaba borrado en el manifiesto, o nunca se trackeó
            # (ej. se creó y borró antes de que content.py existiera).
            # No hay nada que cerrar.
            return None
        link(path, current, "deleted", timestamp)
        return current

    if content is None:
        logger.warning(f"record_event: contenido None para evento {event!r} en {path!r}, se ignora")
        return None

    new_hash = save_blob(content)
    if new_hash == get_current_hash(path):
        # Contenido idéntico al que ya estaba vivo — no fue un cambio
        # real (mtime tocado sin cambio de contenido, reescritura
        # idéntica, etc.). No se linkea: evitar ruido en la cadena.
        return None

    link(path, new_hash, event, timestamp)
    return new_hash