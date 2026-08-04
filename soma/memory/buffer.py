"""
soma/memory/buffer.py — Capa 1: buffer crudo por sesión.

Responsabilidad única: apendear cada comando ejecutado a un archivo
.jsonl barato de escribir, y decirle a consolidate.py cuándo toca
procesar ese buffer. NO es memoria consultable — recall.py nunca lee
acá directamente; lee lo que consolidate.py ya filtró y guardó en
store.py.

Ver DESIGN.md, sección "Tres capas, no dos".
"""

import os
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional

from soma.memory import store

logger = logging.getLogger(__name__)


# ==================== CONFIGURACIÓN ====================

BUFFER_DIR = os.path.join(store.MEMORY_ROOT, "_buffer")

# Trigger de consolidación: lo que ocurra primero.
CONSOLIDATION_EVERY_N_COMMANDS = int(os.getenv("CONSOLIDATION_EVERY_N_COMMANDS", "10"))
CONSOLIDATION_EVERY_N_SECONDS = int(os.getenv("CONSOLIDATION_EVERY_N_SECONDS", "600"))


def _buffer_path(session_id: str) -> str:
    return os.path.join(BUFFER_DIR, f"{session_id}.jsonl")


def _ensure_buffer_dir() -> None:
    os.makedirs(BUFFER_DIR, exist_ok=True)


# ==================== ESCRITURA ====================

def append_entry(session_id: str, entry: Dict) -> None:
    """
    Apendea una entry al buffer de la sesión. Escritura barata: una
    línea nueva, no se reescribe el archivo entero (a diferencia de
    store.save_episode, que sí reescribe — por eso ese no se llama
    por turno).

    Args:
        session_id: sesión activa, ej. "session_001"
        entry: misma entry que agent.py ya arma por comando (formato
               de self.historial), sin transformar
    """
    _ensure_buffer_dir()
    path = _buffer_path(session_id)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ==================== LECTURA ====================

def read_buffer(session_id: str) -> List[Dict]:
    """Lee todas las entries pendientes de consolidar de una sesión."""
    path = _buffer_path(session_id)
    if not os.path.isfile(path):
        return []

    entries = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def clear_buffer(session_id: str) -> None:
    """Vacía el buffer de una sesión (se llama después de consolidar)."""
    path = _buffer_path(session_id)
    if os.path.isfile(path):
        os.remove(path)


# ==================== UNDO ====================

def invalidate_last(session_id: str) -> Optional[Dict]:
    """
    Quita la última entry del buffer — se llama desde el flujo de undo
    (agent.py → undo_module.undo_last) para que un comando deshecho no
    deje rastro en memoria. Es la misma regla de "efímero → se
    descarta" de la Capa 2, aplicada de inmediato en vez de esperar la
    ventana de consolidación.

    Limitación conocida (ver DESIGN.md): si el comando ya fue
    consolidado (ventana ya cerrada), esta función no alcanza — el
    buffer ya está vacío para esa entry. Ese caso queda pendiente de
    resolver en el hook de agent.py.

    Returns:
        La entry removida, o None si el buffer estaba vacío.
    """
    entries = read_buffer(session_id)
    if not entries:
        return None

    removed = entries.pop()

    path = _buffer_path(session_id)
    with open(path, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    logger.info(f"↩️ Buffer invalidado (undo): {removed.get('command', '?')!r}")
    return removed


# ==================== TRIGGER DE CONSOLIDACIÓN ====================

def should_consolidate(session_id: str) -> bool:
    """
    True si el buffer de esta sesión ya cumplió el umbral de comandos
    o de tiempo (lo que ocurra primero). No consolida por sí misma —
    solo responde la pregunta; consolidate.py decide qué hacer con eso.
    """
    entries = read_buffer(session_id)
    if not entries:
        return False

    if len(entries) >= CONSOLIDATION_EVERY_N_COMMANDS:
        return True

    oldest_ts = entries[0].get("timestamp")
    if oldest_ts:
        try:
            elapsed = (datetime.now() - datetime.fromisoformat(oldest_ts)).total_seconds()
            if elapsed >= CONSOLIDATION_EVERY_N_SECONDS:
                return True
        except ValueError:
            logger.warning(f"Timestamp inválido en buffer: {oldest_ts!r}")

    return False