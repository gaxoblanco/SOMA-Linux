"""
soma/memory/consolidate.py — Capa 2: consolidación del buffer.

Responsabilidad única: leer lo que buffer.py acumuló, aplicar la regla
de ciclo de vida de archivos (¿qué es ruido efímero, qué vale la pena
persistir?), y escribir el resultado filtrado como episodio real vía
store.py. Vacía el buffer al terminar.

No llama al LLM, no decide nada semántico — eso es la Capa 3 (sleep.py).

Ver DESIGN.md, sección "Capa 2 — consolidación".
"""

import logging
from typing import Dict, List, Optional

from soma.memory import store
from soma.memory import buffer

logger = logging.getLogger(__name__)


# ==================== REGLA DE CICLO DE VIDA ====================

def _build_file_timeline(entries: List[Dict]) -> Dict[str, List[str]]:
    """
    Para cada path que aparece en el buffer, arma la lista de eventos
    que le ocurrieron dentro de la ventana (en orden de aparición).

    Returns:
        {path: ["created", "deleted", ...]}
    """
    timeline: Dict[str, List[str]] = {}

    for entry in entries:
        for path in entry.get("files_created", []):
            timeline.setdefault(path, []).append("created")
        for path in entry.get("files_modified", []):
            timeline.setdefault(path, []).append("modified")
        for path in entry.get("files_deleted", []):
            timeline.setdefault(path, []).append("deleted")

    return timeline


def _survives(events: List[str]) -> bool:
    """
    Regla de ciclo de vida (ver DESIGN.md):
      - creado Y borrado dentro de la misma ventana → efímero, se descarta
      - cualquier otro caso (creado y sigue vivo, editado, borrado sin
        haber sido creado en esta ventana — es decir ya existía) → persiste

    Simplificación conocida: no mira el ORDEN fino de creado/borrado/
    recreado varias veces, solo si ambos eventos aparecen en la ventana.
    Documentado a propósito para no tratarlo como bug más adelante.
    """
    return not ("created" in events and "deleted" in events)


# ==================== CONSOLIDACIÓN ====================

def consolidate_session(session_id: str) -> Optional[str]:
    """
    Procesa el buffer completo de una sesión: filtra archivos efímeros
    y turnos sin cambios sobrevivientes, guarda el resultado como
    episodio, y vacía el buffer.

    Se puede llamar manualmente o vía maybe_consolidate() (que primero
    chequea el trigger de buffer.should_consolidate).

    Returns:
        Path del episodio guardado, o None si no hubo nada digno de
        persistir (buffer vacío, o todo era efímero/consultas).
    """
    entries = buffer.read_buffer(session_id)
    if not entries:
        return None

    timeline = _build_file_timeline(entries)
    surviving_paths = {path for path, events in timeline.items() if _survives(events)}

    consolidated_turns = []
    for entry in entries:
        filtered = dict(entry)
        filtered["files_created"] = [
            p for p in entry.get("files_created", []) if p in surviving_paths
        ]
        filtered["files_modified"] = [
            p for p in entry.get("files_modified", []) if p in surviving_paths
        ]
        filtered["files_deleted"] = [
            p for p in entry.get("files_deleted", []) if p in surviving_paths
        ]

        touched_survived = (
            filtered["files_created"]
            or filtered["files_modified"]
            or filtered["files_deleted"]
        )
        es_conversacion = entry.get("kind") == "conversacion"

        if not touched_survived and not es_conversacion:
            # Sin cambios de archivo sobrevivientes Y no es un turno
            # conversacional: consulta pura (ls, cat, etc.) o comando
            # cuyo único efecto fue efímero. Se descarta del episodio
            # — no significa que se pierda del todo: si generó una
            # skill, esa se guarda aparte (regla independiente,
            # evaluada por turno en el hook de agent.py).
            #
            # Los turnos conversacionales (kind="conversacion" —
            # típicamente CANNOT_DO_THIS, o cualquier respuesta sin
            # comando bash) SÍ sobreviven aunque no toquen archivos:
            # son la memoria que la ventana deslizante de contexto
            # (ver DESIGN.md, "Memoria conversacional") necesita para
            # tener algo real que mostrarle al LLM.
            continue

        consolidated_turns.append(filtered)

    buffer.clear_buffer(session_id)

    if not consolidated_turns:
        logger.info(
            f"🌙 Consolidación de {session_id}: nada digno de persistir "
            f"({len(entries)} comandos descartados — efímeros o consultas)"
        )
        return None

    path = store.save_episode(
        session_id=session_id,
        turns=consolidated_turns,
        started_at=entries[0].get("timestamp", ""),
    )
    logger.info(
        f"🌙 Consolidación de {session_id}: "
        f"{len(consolidated_turns)}/{len(entries)} turnos persistidos"
    )
    return path


def maybe_consolidate(session_id: str) -> Optional[str]:
    """
    Punto de entrada para el hook de agent.py: chequea el trigger y
    consolida solo si corresponde. Llamar al final de cada
    execute_command, después de buffer.append_entry.

    Returns:
        Path del episodio si se consolidó, None si no tocaba todavía
        o si no había nada digno de persistir.
    """
    if not buffer.should_consolidate(session_id):
        return None
    return consolidate_session(session_id)